"""What's kept of each game (applied/<app id>.last.json) read, changed and written again by two processes of the plugin at once: nothing either of them writes is lost, whatever the other one does meanwhile, nor anything neither knows.
Real processes over made-up files, stopped at a given step (test_two_backends.py's bench): nothing goes by how long anything takes.
Plain script:  python3 tests/test_last_record.py"""
import asyncio
import contextlib
import errno
import json
import os
import sys
import threading
import time
from pathlib import Path

import test_two_backends as T
from test_two_backends import FS, GOAL, Backend, Gate, eq, m, queued, run, says_if_it_waits, shortcut, stops_at, tells

TESTS = []
ALIEN = {"of a newer version": {"x": [1, None, "é"]}}


def test(f):
    TESTS.append(f)
    return f


def last(a) -> dict:
    return m._get_last(a) or {}


def record(a, **kw):
    """The game's record, with something in it that nobody here knows"""
    m._last_file(a).write_text(json.dumps({**last(a), **ALIEN, **kw}))
    return a


def strays() -> list:
    return sorted(p.name for p in m.APPLIED_DIR.iterdir() if "tmp" in p.name)


def said(says, name, do):
    try:
        says(name, do())
    except Exception as e:  # noqa: BLE001
        says(name, type(e).__name__)


def at_once(one, two, stop=None, waits=True) -> list:
    """`one` stops at `stop` (as it's to write the record, once it's read), and `two` does its own: it has to wait for it (waits) or it ends. → what each answered"""
    at, on, there = (Gate() for _ in range(3))
    A = Backend(lambda says: (stops_at(*(stop or (m, "_write_own")), at, on), said(says, "one", one)))
    B = None
    try:
        at.wait()
        B = Backend(lambda says: (says_if_it_waits(there), said(says, "two", two), there.open()))
        if waits:
            there.wait()
        else:
            out = B.end()
        on.open()
        return A.end() + (B.end() if waits else out)
    finally:
        for x in (A, B):
            if x:
                x.kill()
        for g in (at, on, there):
            g.close()


def limits():
    """Steam's profile has the limits, on every backend"""
    m._panel_active = lambda: False
    m.Plugin._power_backend = lambda self: "steamos-manager"
    return m.Plugin()


# ---------------------------------------------------------------- what's written at once

@test
def neither_ones_is_lost():
    """Each read it before the other one wrote: both are there, in either order, with what neither knows and no temporary file. The bench does stop between one's reading and its writing: without the turn, the other's would be written over"""
    for one, two in (({"fps_target": 40}, {"fps_cap": 30}), ({"fps_cap": 30}, {"fps_target": 40})):
        a = record(queued()[0], goal_key="calidad")
        eq(at_once(lambda: m._set_last(a, **one), lambda: m._set_last(a, **two)), [["one", None], ["two", None]])  # noqa: B023
        eq([last(a), strays()], [{"gfx_pending": GOAL, "goal_key": "calidad", **ALIEN, **one, **two}, []])


@test
def nor_what_each_adds_to_the_same_field():
    """Notes that are added to what's there: each goes by what there is as its turn comes, not as it was asked for"""
    dev = m.device.detect()["id"]
    a = record(queued()[0], preset=GOAL, goal_key=GOAL, confirmed=["/x/0"], situ={"tv": "bateria"}, obs_epoch=4, auto_fps={"bateria": {"fps": 1, "device": dev}})
    m.APPLIED_DIR.joinpath(f"{a}.op.json").unlink(missing_ok=True)
    at_once(lambda: m._mark_confirmed(a, ["/x/1"]), lambda: m._mark_confirmed(a, ["/x/2"]))
    eq(last(a)["confirmed"], ["/x/0", "/x/1", "/x/2"])
    at_once(lambda: m._obs_stale(a), lambda: m._obs_stale(a))
    eq(last(a)["obs_epoch"], 6)
    at_once(lambda: m._mark_watts(a, 11), lambda: m._mark_watts(a, 17))
    eq(sorted(last(a)["watts_for"]), ["11", "17"])
    at_once(lambda: m._hold_auto(a, "calidad"), lambda: m._hold_auto(a, "equilibrado"))
    eq(sorted(last(a)["auto_fps"]), ["bateria", "calidad", "equilibrado"])

    def here(where):
        m._situation = lambda: where
        return run(m.Plugin().keep_for_situation(a))
    eq(at_once(lambda: here("bateria"), lambda: here("enchufado")), [["one", True], ["two", True]])
    eq(last(a)["situ"], {"tv": "bateria", "bateria": GOAL, "enchufado": GOAL})
    eq({k: last(a)[k] for k in ALIEN}, ALIEN)


@test
def limits_and_steams_answers():
    """A limit accepted as Steam's answer to another one gets here, and each limit's own note: none takes the other's away"""
    a = record(queued()[0], goal_key=GOAL, fps_target=40)
    at_once(lambda: limits()._accept_limit(a, "fps", 40, None), lambda: limits()._accept_limit(a, "watts", 12, None))
    eq(sorted(last(a)["limits_for"]), ["fps", "watts"])
    a = record(queued()[0], goal_key=GOAL, fps_cap=40, steam={"watts": 9}, steam_pending={"fps": 40, "req": 7}, steam_req=7, limits_for={"fps": {"was": None}, "watts": {"was": 9}})
    m.NATIVE_TDP.write_text(json.dumps({str(a): 12}))
    answer = {"fps": 40, "req": 7}
    for first in (True, False):
        record(a, steam={"watts": 9}, steam_pending={"fps": 40, "req": 7}, steam_req=7)
        both = [lambda: run(limits().steam_written(a, answer)), lambda: limits()._steam_want(a, watts=12)]
        at_once(*(both if first else both[::-1]))
        now = last(a)
        # the answer first: only the watts are left to ask for. After: it's to an older request, and both still are
        eq([now["steam"], now["steam_pending"], now["steam_req"]],
           [{"watts": 9, "fps": 40}, {"watts": 12, "req": 8}, 8] if first else [{"watts": 9}, {"fps": 40, "watts": 12, "req": 8}, 8], first)
    eq({k: last(a)[k] for k in ALIEN}, ALIEN)
    m.NATIVE_TDP.unlink()


@test
def an_older_version_doesnt_take_turns():
    """Nor does it wait. What it writes as this one is to write its own is lost, as ever, but neither trips over the other's temporary file: the record is whole, and this one's"""
    a = record(queued()[0])

    def old():
        m._write_atomic(m._last_file(a), json.dumps({**last(a), "fps_cap": 30}))
    eq(at_once(lambda: m._set_last(a, fps_target=40), old, stop=(os, "replace"), waits=False), [["one", None], ["two", None]])
    eq([last(a), strays()], [{"gfx_pending": GOAL, **ALIEN, "fps_target": 40}, []])


# ---------------------------------------------------------------- what's queued

@test
def one_queued_as_another_ends():
    """What's asked for as the one before is taken off the queue stays queued, whichever goes first; and one that isn't there any more isn't said to be"""
    for first in (True, False):
        a = record(queued()[0], gfx_req="old")
        both = [lambda: m._queue_end(a, "old"), lambda: m._set_last(a, gfx_pending="bateria", gfx_req="new")]  # noqa: B023
        out = dict(at_once(*(both if first else both[::-1])))
        eq([last(a)["gfx_pending"], last(a)["gfx_req"], out["one" if first else "two"]], ["bateria", "new", first])


@test
def chosen_as_its_written():
    """The files and the copy are done and the records are to be written: what the other one writes then (the player's target, another Optimize queued) is there after, next to what this one leaves. It isn't kept waiting for the journal, that's
    noted with nothing held; and what's noted is worked out again from what's there"""
    for name, kw, pending in (("a target", {"fps_target": 45}, None), ("another queued", {"gfx_pending": "bateria", "gfx_req": "new"}, "bateria")):
        a, f = queued()
        record(a)
        at, on = Gate(), Gate()
        A = Backend(lambda says: (tells(says), stops_at(FS, "recorded", at, on), run(m.Plugin()._write_queued(a, GOAL))))  # noqa: B023
        try:
            at.wait()
            eq(Backend(lambda says: said(says, "two", lambda: m._set_last(a, **kw))).end(), [["two", None]], name)  # noqa: B023
            on.open()
            eq(A.end(), [["did", "ok"], ["told", "gfx_applied"]], name)
        finally:
            A.kill()
            at.close(), on.close()
        now = last(a)
        eq([now["preset"], now.get("gfx_pending"), {k: now[k] for k in ALIEN}], [GOAL, pending, ALIEN], name)
        eq({k: now[k] for k in kw}, kw, name)
        assert f.read_text() != T.INI


@test
def somebody_writes_all_the_time():
    """The records are others each time they're to be written: it's done all the same, and nothing's lost"""
    a, _ = queued()
    real, n = FS.recorded, []

    def recorded(*x, **k):
        real(*x, **k)
        n.append(m._LAST_HELD[0])
        if not n[-1]:
            Backend(lambda says: m._set_last(a, fps_target=30 + len(n))).end()
    FS.recorded = recorded
    try:
        r = run(m.Plugin().apply_graphics(a, GOAL))
    finally:
        FS.recorded = real
    eq([r["ok"], n, last(a)["preset"], last(a)["fps_target"]], [True, [0] * m.RECORD_TRIES + [1], GOAL, 30 + m.RECORD_TRIES])


# ---------------------------------------------------------------- put back

def optimized():
    a, f = queued()
    assert run(m.Plugin().apply_graphics(a, GOAL))["ok"]
    return record(a, fps_cap=40), f


@test
def chosen_as_its_restored():
    """Restore takes away what Optimize did, and nothing that's chosen meanwhile"""
    a, f = optimized()
    at, on = Gate(), Gate()
    A = Backend(lambda says: (stops_at(FS, "recorded", at, on), said(says, "one", lambda: run(m.Plugin().restore_last(a))["ok"])))
    try:
        at.wait()
        Backend(lambda says: m._set_last(a, fps_target=45, goal_key="bateria")).end()
        on.open()
        eq(A.end(), [["one", True]])
    finally:
        A.kill()
        at.close(), on.close()
    now = last(a)
    eq([f.read_text() == T.INI, now.get("preset"), now.get("fps_cap"), now["fps_target"], now["goal_key"], {k: now[k] for k in ALIEN}], [True, None, None, 45, "bateria", ALIEN])


@test
def chosen_before_its_undone():
    """An Optimize that can't be ended goes back, records and all: to what they were as it was to write them, with what was chosen since its copy was made; and also with something chosen between its records and its going back"""
    for when in ("before its records", "after them"):
        a, f = queued()
        record(a)
        at, on = Gate(), Gate()

        def one(says):
            FS.done = lambda *x: False
            stops_at(*((FS, "commit") if when == "before its records" else (FS, "recover")), at, on)  # noqa: B023
            if when != "before its records":
                m._recover = lambda *x: None  # (the look for one cut short, before)
            said(says, "one", lambda: run(m.Plugin().apply_graphics(a, GOAL)).get("code"))  # noqa: B023
        A = Backend(one)
        try:
            at.wait()
            Backend(lambda says: m._set_last(a, fps_target=45)).end()  # noqa: B023
            on.open()
            code = A.end()[0][1]
        finally:
            A.kill()
            at.close(), on.close()
        now = last(a)
        eq([f.read_text() == T.INI, now.get("preset"), now["gfx_pending"], now["fps_target"], m._get_applied(a), {k: now[k] for k in ALIEN}], [True, None, GOAL, 45, None, ALIEN], (when, code))
        eq(code, "write_failed", when)


@test
def the_records_wait_for_their_turn_to_go_back():
    """One cut short is undone by the next: its records go back in their turn, and what another one is writing then stays"""
    a, f = queued()
    record(a)
    at, on = Gate(), Gate()
    A = Backend(lambda says: (stops_at(FS, "done", at, on), run(m.Plugin().apply_graphics(a, GOAL))))
    at.wait()
    A.kill(), A.end()
    at.close(), on.close()
    eq(last(a)["preset"], GOAL)
    at_once(lambda: m._set_last(a, fps_target=45), lambda: m._recover(a) and None)
    now = last(a)
    eq([f.read_text() == T.INI, now.get("preset"), now["gfx_pending"], now["fps_target"], m._journal(a).exists()], [True, None, GOAL, 45, False])


@test
def undone_as_another_writes():
    """An Optimize that can't be ended, with its records written: another one has read them and is to write as they go back. It waits for that one, and what it wrote is there"""
    a, f = queued()
    record(a)
    at, on, reads, writes, there = (Gate() for _ in range(5))

    def one(says):
        FS.done = lambda *x: False
        m._recover = lambda *x: None  # (the look for one cut short, before)
        stops_at(FS, "recover", at, on), says_if_it_waits(there)
        said(says, "one", lambda: run(m.Plugin().apply_graphics(a, GOAL)).get("code"))
        there.open()
    A, B = Backend(one), None
    try:
        at.wait()
        B = Backend(lambda says: (stops_at(m, "_write_own", reads, writes), m._set_last(a, fps_target=45)))
        reads.wait()
        on.open()
        there.wait()
        writes.open()
        B.end(), A.end()
    finally:
        for x in (A, B):
            if x:
                x.kill()
        for g in (at, on, reads, writes, there):
            g.close()
    now = last(a)
    eq([f.read_text() == T.INI, now.get("preset"), now["gfx_pending"], now["fps_target"], m._get_applied(a)], [True, None, GOAL, 45, None])


# ---------------------------------------------------------------- whose it is

@test
def the_shortcut_is_anothers_as_its_written():
    """What one writes of the first game goes with it, if it was in time; if its data are already being put away, it's written nowhere: the second game's record has none of it, nor does the first one's box get half of it"""
    for in_time in (True, False):
        a, opens, _ = shortcut()
        m._set_last(a, gfx_pending=None, fps_target=41)
        opens(1), T.look(a)
        m._set_last(a, fps_target=52)
        opens(0), T.look(a)
        opens(1)
        both = [lambda: m._set_last(a, fps_cap=33), lambda: T.look(a) and None]  # noqa: B023
        if in_time:
            out = at_once(*both)
        else:
            out = at_once(*both[::-1], stop=(m.custody, "put_away"))
        eq(out, [["one", None], ["two", None]], in_time)
        T.look(a)
        eq([last(a).get("fps_target"), last(a).get("fps_cap")], [52, None], ("the second one's", in_time))
        opens(0), T.look(a)
        eq([last(a).get("fps_target"), last(a).get("fps_cap")], [41, 33 if in_time else None], ("the first one's", in_time))
        eq(strays(), [])


@test
def an_order_for_the_one_before():
    """What the player asked for on the first game's view waits as it changes hands: it's said that it wasn't done"""
    a, opens, _ = shortcut()
    m._set_last(a, gfx_pending=None, fps_target=41)
    whose = m._whose(a)
    opens(1)

    def order():
        p = m.Plugin()
        p._settle_install = lambda *x: None
        r = run(p.order(a, whose, "set_fps_target", [35]))
        return [r["done"], r.get("why")]
    # (it had looked whose it was before the other one saw the change)
    m_not = m._not_its_own, m._not_its_turn
    m._not_its_own = m._not_its_turn = lambda *x: False
    try:
        out = dict(at_once(lambda: (setattr(m, "_not_its_own", m_not[0]), setattr(m, "_not_its_turn", m_not[1]), T.look(a)) and None, order, stop=(m.custody, "put_away")))
    finally:
        m._not_its_own, m._not_its_turn = m_not
    eq([out["two"][0], last(a).get("fps_target")], [False, None])
    opens(0), T.look(a)
    eq(last(a)["fps_target"], 41)


def cant(*paths):
    """These can't be read now; anything else can. → put back"""
    real = Path.read_text, os.listdir

    def text(self, *x, **k):
        if self in paths:
            raise OSError(errno.EIO, "made up")
        return real[0](self, *x, **k)

    def names(p="."):
        if Path(p) in paths:
            raise OSError(errno.EIO, "made up")
        return real[1](p)
    Path.read_text, os.listdir = text, names

    def back():
        Path.read_text, os.listdir = real
    return back


def hands(a, opens, which):
    """The shortcut opens that game, and it's seen: by another thread, for there may be a loop on this one"""
    bad = []

    def work():
        try:
            opens(which), T.look(a)
        except BaseException as e:  # noqa: BLE001
            bad.append(e)
    x = threading.Thread(target=work)
    x.start(), x.join(T.WAIT)
    assert not bad and not x.is_alive(), bad


def as_it_waits(meanwhile, do):
    """`do`, and `meanwhile` (in the real turn) right before it gets the records' turn. → what it answers, or the error's name"""
    real, done = m._last_turn, []

    def turn(*x):
        if not done:
            done.append(1)
            meanwhile()
        return real(*x)
    m._last_turn = turn
    try:
        return do()
    except (OSError, m._AnothersGame) as e:
        return type(e).__name__
    finally:
        m._last_turn = real
        assert done, "it never asked for the turn"


@test
def whose_it_is_cant_be_read():
    """The shortcut is another game's by the time of its turn, and what says so can't be read: nothing's written on that one's record. Nor if it can't be read before. With nothing wrong it's only refused; and with no change, it's written"""
    for changes in (True, False):
        for fails in (True, False):
            a, opens, _ = shortcut()
            m._set_last(a, marker="0")
            backs = []

            def meanwhile():
                if changes:  # noqa: B023
                    hands(a, opens, 1)  # noqa: B023
                    m._set_last(a, marker="B")  # noqa: B023
                if fails:  # noqa: B023
                    backs.append(cant(m.INSTALLS))  # noqa: B023
            try:
                out = as_it_waits(meanwhile, lambda: m._set_last(a, marker="A"))  # noqa: B023
            finally:
                for x in backs:
                    x()
            eq([out, last(a)["marker"]], ["NotKnown" if fails else None, "B" if changes else "0" if fails else "A"], (changes, fails))
    whole, back = m._last_file(a).read_bytes(), cant(m.INSTALLS)
    try:
        m._set_last(a, marker="C")
        raise AssertionError("it was hushed")
    except m.NotKnown:
        pass
    finally:
        back()
    eq([m._last_file(a).read_bytes() == whole, m._LAST_HELD, m._LAST_FOR, strays()], [True, [0], {}, []])


@test
def nobodys_and_then_somebodys():
    """Nobody's as it's asked for, and a game's by its turn: refused. Nobody's all along is written: nothing noted of it, no list at all, or no copies"""
    note = {"program": "/x/y", "real": "/x/y", "picks": "", "unsure": ""}
    for listed in (True, False):
        a = shortcut()[0] + 5_000_000
        had = m.INSTALLS.read_bytes()
        try:
            if not listed:
                m.INSTALLS.unlink()
            eq([m._whose_record(a), m._set_last(a, marker="0"), last(a)], ["", None, {"marker": "0"}], listed)
            eq([as_it_waits(lambda: m._install_note(a, **note), lambda: m._set_last(a, marker="A")), last(a)], [None, {"marker": "0"}], listed)  # noqa: B023
            m._set_last(a, marker="1")
            eq(last(a), {"marker": "1"}, listed)
        finally:
            m.INSTALLS.write_bytes(had)


@test
def what_isnt_understood_isnt_nobodys():
    """The list, or the shortcut's own entry in it, isn't as it's written; or its note is lost and the copies that say whose it is can't be read: it's an error, and nothing's written"""
    a, _, _ = shortcut()
    assert run(m.Plugin().apply_graphics(a, GOAL))["ok"]
    m._set_last(a, marker="0")
    had, whose = m.INSTALLS.read_bytes(), m._whose_record(a)
    copies = m.BACKUP_DIR / str(a)
    said = copies / m._stamps(a)[-1] / "manifest.json"
    its, lost = said.read_bytes(), {k: v for k, v in json.loads(had).items() if k != str(a)}
    assert whose
    m.INSTALLS.write_text(json.dumps(lost))
    eq(m._whose_record(a), whose, "a copy says it")
    for name, installs, manifest, fails in (("cut short", had[:-9], its, ()), ("a list", b"[]", its, ()), ("its own", json.dumps({**lost, str(a): 3}).encode(), its, ()),
                                            ("the copy", json.dumps(lost).encode(), its, (said,)), ("the copies", json.dumps(lost).encode(), its, (copies,)), ("a copy cut short", json.dumps(lost).encode(), its[:-9], ())):
        m.INSTALLS.write_bytes(installs), said.write_bytes(manifest)
        back = cant(*fails)
        try:
            m._set_last(a, marker="A")
            raise AssertionError(f"{name}: it was hushed")
        except m.NotKnown:
            pass
        finally:
            back()
            m.INSTALLS.write_bytes(had), said.write_bytes(its)
        eq(last(a)["marker"], "0", name)
    m._set_last(a, marker="A")
    eq(last(a)["marker"], "A")


@test
def halfway_from_one_to_another():
    """The second game's data are away and the first one's aren't back: what's written then is neither's once it ends (custody puts it aside)"""
    a, opens, _ = shortcut()
    m._set_last(a, gfx_pending=None, fps_target=41)
    opens(1), T.look(a)
    m._set_last(a, fps_target=52)
    opens(0)
    real = m.custody.bring_back

    def full(*x):
        raise OSError(28, "made up")
    m.custody.bring_back = full
    try:
        try:
            m._change_hands(a)
            raise AssertionError("it changed hands")
        except OSError as e:
            eq(e.errno, 28)
        m._set_last(a, fps_cap=30)
    finally:
        m.custody.bring_back = real
    for which, fps in ((0, 41), (1, 52), (0, 41)):
        opens(which), T.look(a)
        eq([last(a)["fps_target"], last(a).get("fps_cap")], [fps, None])


@test
def an_order_when_it_cant_be_told():
    """An order whose game can't be told as it's to be written, or that's another's: "not done", and neither record has it. With nothing wrong, it's done"""
    for how in ("fails", "changes", "both", "neither"):
        a, opens, _ = shortcut()
        m._set_last(a, gfx_pending=None, fps_target=41)
        p, whose, backs = m.Plugin(), m._whose(a), []

        def meanwhile():
            if how in ("changes", "both"):  # noqa: B023
                hands(a, opens, 1)  # noqa: B023
            if how in ("fails", "both"):  # noqa: B023
                backs.append(cant(m.INSTALLS))  # noqa: B023
        try:
            r = as_it_waits(meanwhile, lambda: run(p.order(a, whose, "set_fps_target", [35])))  # noqa: B023
        finally:
            for x in backs:
                x()
        changed = how in ("changes", "both")
        eq([r["done"], last(a).get("fps_target")], [how == "neither", None if changed else 35 if how == "neither" else 41], how)
        if changed:
            opens(0), T.look(a)
            eq(last(a)["fps_target"], 41, how)


@test
def queued_when_it_cant_be_told():
    """What's queued on a shortcut is to be written, and whose it is can't be read from then on: nothing failed, so it goes on queued, nobody's told, and it's written once it can"""
    a, opens, (one, _) = shortcut()
    was, real, backs, told = one.read_bytes(), m._hold_auto, [], []

    class P(m.Plugin):
        async def _notice(self, appid, d):
            told.append(d["kind"])

    def hold(*x):
        if not backs:
            backs.append(cant(m.INSTALLS))
        return real(*x)
    m._hold_auto = hold
    try:
        run(P()._write_queued(a, GOAL))
    finally:
        m._hold_auto = real
        for x in backs:
            x()
    eq([len(backs), one.read_bytes() == was, last(a)["gfx_pending"], m._get_applied(a), m._op_get(a), told], [1, True, GOAL, None, {}, []])
    run(P()._write_queued(a, GOAL))
    eq([one.read_bytes() == was, last(a)["gfx_pending"], last(a)["preset"], told], [False, None, GOAL, ["gfx_applied"]])


@test
def a_steam_game_doesnt_go_by_that():
    """Whose it is isn't even looked at"""
    a = record(queued()[0])
    back = cant(m.INSTALLS, m.BACKUP_DIR / str(a))
    try:
        m._set_last(a, fps_target=45)
        limits_on = m._panel_active, m.Plugin._power_backend
        try:
            eq(run(limits().set_fps_cap(a, 40)), True)
        finally:
            m._panel_active, m.Plugin._power_backend = limits_on
    finally:
        back()
    eq([last(a)["fps_target"], last(a)["fps_cap"], {k: last(a)[k] for k in ALIEN}], [45, 40, ALIEN])


@test
def worked_out_from_the_one_before():
    """What was worked out from the first game's data, or seen of it, isn't noted on the second one's, whoever asks, with the shortcut changed right in between. And each of them does note it with nothing changed"""
    P = m.Plugin
    second = {"steam": {"fps": 60}, "fps_cap": 60, "auto_fps": {}, "watts_for": {}, "goal_key": "bateria", "panel": {"goal": GOAL, "todo": 0, "state": "improve"}, "gfx_from": {}, "confirmed": [],
              "limits_for": {"fps": {"goal": GOAL, "target": 40, "was": 30}}}

    def applies(a):
        assert run(P().apply_graphics(a, GOAL))["ok"]

    def watched(a):
        p = P()
        p._gfx_start(a)
        f = m._expand(m._get_applied(a)["changes"][0]["file"], a)
        os.utime(f, (1, 1))
        p._watch_graphics(a)

    def checked(a):
        p = P()
        p._surely_theirs(a)
        p._gfx = {a: {"t0": time.time() + 5, "first": {}, "times": m._write_times(a, m._get_applied(a))}}
        run(p._check_graphics(a))

    def queue(a):
        p = P()

        async def applied(*x):
            ends(), m._queue_end(a, "q")
            return {"ok": True}
        p.apply_graphics = applied
        run(p._write_queued(a, GOAL))

    def closed(a):
        p, real = P(), m.evidence.assess
        p._sessions = {a: {"who": "", "owner": m._standing(a), "start": None, "t0": time.time() - 999, "m0": time.monotonic() - 999, "boot0": time.clock_gettime(time.CLOCK_BOOTTIME) - 999, "preset": GOAL, "goal0": GOAL, "fps": [[40.0, 38.0, 100, 200 + 10 * i, "gamescope", 0] for i in range(40)], "apu_s": 0.0, "apu_n": 0,
                           "bat0": 50, "plug0": True, "situ": "tv", "build": "", "version": ""}}
        m.evidence.assess = lambda *x: (ends(), real(*x))[1]
        try:
            p._close_session(a)
        finally:
            m.evidence.assess = real

    def helper(a):
        p = limits()
        P._power_backend, p._native_ok, p._power_read, p._note_base = lambda self: "helper", lambda: True, dict, lambda *x: None
        p._sessions = {a: {"owner": m._standing(a), "power_w": 13}}
        assert p._put_limit(a, p._sessions[a], 13)

    def drops(a):
        p = limits()
        p._limit_waits = lambda x, part: part == "fps"
        p._drop_limits(a)
    # name: (what's asked, what the shortcut changes right after, and what shows that it's noted with no change)
    ways = {"auto": (lambda a: m._hold_auto(a, GOAL), (m, "_auto_fps"), lambda x: GOAL in x["auto_fps"]),
            "watts": (lambda a: m._mark_watts(a, 13), (m, "_power_part"), lambda x: "13" in x["watts_for"]),
            "graphics": (lambda a: m._hold_gfx(a, GOAL), (m, "_load_profile"), lambda x: x["gfx_from"]),
            "priority": (lambda a: m._choose_goal(a, "equilibrado"), (m, "_used_before"), lambda x: x["goal_key"] == "equilibrado"),
            "panel": (lambda a: run(P().set_panel_state(a, {"state": "optimized", "goal": "x", "whose": m._whose(a)})), (m, "_get_last"), lambda x: x["panel"]["goal"] == "x"),
            "steam": (lambda a: run(limits().steam_written(a, {"player": True, "own": True, "watts": 9, "fps": 30})), (P, "_som_mine"), lambda x: x["steam"]["fps"] == 30),
            "steam, off": (lambda a: run(limits().steam_written(a, {"player": True, "profile": True, "off": True, "own": False})), (P, "_som_mine"), lambda x: not x["steam"]),
            "the helper's": (helper, (m, "_helper"), lambda x: x.get("native_written") == 13),
            "an obsolete limit": (drops, (m, "_limit_obsolete"), lambda x: x["fps_cap"] == 30),
            "files": (watched, (m, "_changed_since"), lambda x: x["confirmed"]),
            "the check": (checked, (m, "_compare_applied"), lambda x: x.get("verified") is not None),
            "queued": (queue, None, lambda x: x["panel"]["state"] == "optimized"),
            "closed": (closed, None, lambda x: GOAL in x["auto_fps"])}
    keep = m._panel_active, P._power_backend
    for name, (do, where, noted) in ways.items():
        for changes in (True, False):
            a, opens, _ = shortcut()
            if name in ("files", "the check"):
                applies(a)
            m._set_last(a, **{**second, "gfx_pending": GOAL if name == "queued" else None, "gfx_req": "q", "steam": {"fps": 40}, "fps_cap": 40, "goal_key": GOAL})
            opens(1), T.look(a)
            m._set_last(a, **second)
            opens(0), T.look(a)
            took = []

            def ends():
                if not took:  # noqa: B023
                    took.append(1)  # noqa: B023
                    if changes:  # noqa: B023
                        hands(a, opens, 1)  # noqa: B023
            real = where and where[0].__dict__[where[1]]

            def hooked(*x, **k):
                if name == "panel":  # (it's what it looks at right before it's kept)  # noqa: B023
                    ends()  # noqa: B023
                out = {"ok": True, "pl1": 13} if name == "the helper's" else True if name in ("an obsolete limit", "priority") else real(*x, **k)  # noqa: B023
                ends()  # noqa: B023
                return out
            if where:
                setattr(*where, hooked)
            try:
                do(a)
            finally:
                if where:
                    setattr(*where, real)
                m._panel_active, P._power_backend = keep
            assert took, name
            x = last(a)
            if changes:
                eq([{k: x.get(k) for k in second}, x.get("steam_player"), x.get("native_written"), x.get("verified"), x.get("player_watts")], [second, None, None, None, None], name)
            else:
                assert noted(x), (name, x)


@test
def another_game_before_its_written():
    """The shortcut changes hands after an Optimize or a Restore has begun and before its turn of the files, with both games' settings in one place that suits both: nothing's written, nor left on the second one's record or copies. If it can't be told, neither, and it's tried again ("busy"). With no change, it's done"""
    real = m._target_ok
    for what in ("optimize", "restore", "its own priority"):
        for how in ("changes", "fails", "neither"):
            a, opens, (one, two) = shortcut()
            m._set_last(a, gfx_pending=None)
            if what == "restore":
                assert run(m.Plugin().apply_graphics(a, GOAL))["ok"]
            opens(1), T.look(a)
            m._set_last(a, marker="B", obs_epoch=70)
            opens(0), T.look(a)
            files, took, backs = [f.read_bytes() for f in (one, two)], [], []

            def now():
                if not took:  # noqa: B023
                    took.append(1)  # noqa: B023
                    if how == "changes":  # noqa: B023
                        hands(a, opens, 1)  # noqa: B023
                    elif how == "fails":  # noqa: B023
                        backs.append(cant(m.INSTALLS))  # noqa: B023
            where = (m, "_hold_auto") if what == "its own priority" else (FS, "landings")
            was = getattr(*where)

            def hooked(*x, **k):
                now()  # noqa: B023
                return was(*x, **k)  # noqa: B023
            setattr(*where, hooked)
            m._target_ok = lambda *x: True
            try:
                r = run(m.Plugin().restore_last(a) if what == "restore" else m.Plugin().apply_graphics(a, GOAL))
            finally:
                setattr(*where, was)
                m._target_ok = real
                for x in backs:
                    x()
            assert took, what
            at = (what, how, r)
            eq([r["ok"], r.get("code")], {"changes": [False, "outside"], "fails": [False, "busy"], "neither": [True, None]}[how], at)
            if how == "neither":
                continue
            eq([f.read_bytes() for f in (one, two)], files, at)
            if how == "changes":
                eq([{k: last(a).get(k) for k in ("marker", "preset", "auto_fps", "obs_epoch")}, m._get_applied(a), m._stamps(a)], [{"marker": "B", "preset": None, "auto_fps": None, "obs_epoch": 71}, None, []], at)
                opens(0), T.look(a)
            eq([bool(m._get_applied(a)), len(m._stamps(a)), m._journal(a).exists()], [what == "restore", int(what == "restore"), False], at)


@test
def a_session_whose_owner_couldnt_be_read():
    """It isn't nobody's: what's noted of it later isn't put on whoever is there, and the limit is set all the same. Nobody's as it began and somebody's later is another's too"""
    a, _, _ = shortcut()
    whose = m._whose_record(a)
    m.INSTALLS.write_text(json.dumps({k: v for k, v in json.loads(m.INSTALLS.read_text()).items() if k != str(a)}))
    eq([m._whose_record(a), m._session_owner(a), m._whose_record(a)], ["", whose, whose], "a new one is noted as it's first played")
    keep = m._panel_active, m.Plugin._power_backend
    try:
        for how in ("fails", "nobody's", "its own"):
            a, _, _ = shortcut()
            back = cant(m.INSTALLS) if how == "fails" else None
            owner = "" if how == "nobody's" else m._session_owner(a)
            if back:
                back()
            p, sent, real = limits(), [], m._helper
            m.Plugin._power_backend, p._native_ok, p._power_read, p._note_base = lambda self: "helper", lambda: True, dict, lambda *x: None
            p._sessions = {a: {"owner": owner, "power_w": 13}}
            m._helper = lambda c: (sent.append(c), {"ok": True, "pl1": 13})[1]
            try:
                eq([p._put_limit(a, p._sessions[a], 13), sent], [True, ["set 13"]], how)
            finally:
                m._helper = real
            eq(last(a).get("native_written"), 13 if how == "its own" else None, how)
    finally:
        m._panel_active, m.Plugin._power_backend = keep


@contextlib.contextmanager
def no_tries():
    """What waits isn't tried by the look at the game: only by who's told to"""
    async def none(self, *x):
        pass
    real, m.Plugin._apply_queued = m.Plugin._apply_queued, none
    try:
        yield
    finally:
        m.Plugin._apply_queued = real


def second_opens(a, opens) -> bytes:
    """The second game's opened and seen, with its queue not marked as waiting. → its record"""
    hands(a, opens, 1)
    m._set_last(a, gfx_waits=None)
    return m._last_file(a).read_bytes()


@test
@no_tries()
def both_games_queued_alike():
    """Two old queues, with no number of their own and the same priority: the first game's ends, is tried again or waits as the shortcut opens the second one, at the first try or at the second, and that one's record stays as it was, with what's noted as failed of it. The first one's goes on queued with its game, and nothing's told, done or not: it'd bear the second one's name. With no change it's
    taken off, or marked as waiting, and told, as ever; and if whose it is can't be read, it stays, and nothing's told"""
    ends_ = {"moved_on": {"code": "moved_on"}, "failed": {"ok": False, "code": "write_failed", "error": "x"}, "refused": {"ok": False, "code": "outside", "rolled_back": True}, "no copy, twice": {"ok": False, "code": "backup_failed"}, "ok": {"ok": True}}
    waits = {"context": {"code": "context_unknown"}, "unsettled": {"ok": False, "code": "unexpected", "unsettled": True}, "busy": {"ok": False, "code": "busy"}}
    for name, answer in {**ends_, **waits}.items():
        for how in ("changes", "fails", "neither", *(["held"] if name in ("moved_on", "failed", "ok") else [])):
            for number, at_try in ((None, 1), ("n", 1), (None, 2), ("n", 2)):  # (both the same: it goes by whose it is, and not by its number)
                a, opens, _ = shortcut()
                m._set_last(a, gfx_pending=GOAL, gfx_req=number, gfx_waits=True, marker="A")
                opens(1), T.look(a)
                m._set_last(a, gfx_pending=GOAL, gfx_req=number, marker="B")
                m._op_set(a, "graphics", answer.get("code") or "x")
                second = m._op_get(a)
                opens(0), T.look(a)
                told, tries, backs, wait = [], [], [], m.LAST_WAIT_LOOP

                class P(m.Plugin):
                    async def _notice(self, appid, d):
                        told.append(d["kind"])  # noqa: B023

                    async def apply_graphics(self, appid, *x):
                        tries.append(1)  # noqa: B023
                        if len(tries) < at_try:  # noqa: B023
                            return {"ok": False, "code": "file_changed"}
                        if len(tries) == at_try and how == "changes":  # noqa: B023
                            backs.append(lambda x=await asyncio.to_thread(second_opens, appid, opens): x)  # noqa: B023
                        elif len(tries) == at_try and how == "fails":  # noqa: B023
                            backs.append(cant(m.INSTALLS))  # noqa: B023
                        elif how == "held":  # (another process has the records)  # noqa: B023
                            m.LAST_WAIT_LOOP, x = 0.05, Holds().__enter__()
                            backs.append(x.__exit__)  # noqa: B023
                        return dict(answer)  # noqa: B023
                p = P()
                try:
                    again = run(p._write_queued(a, GOAL))
                finally:
                    m.LAST_WAIT_LOOP = wait
                    out = [x() for x in backs]
                at = (name, how, number, at_try)
                assert len(tries) >= at_try, at
                if how == "changes":
                    eq([m._last_file(a).read_bytes(), m._op_get(a), bool(again)], [out[0], second, False], at)
                    eq(len(tries), at_try, ("it isn't tried again with the other one there", at))
                    opens(0), T.look(a)
                x = last(a)
                gone = how == "neither" and name in ends_
                eq([x["marker"], x.get("gfx_pending")], ["A", None if gone else GOAL], at)
                if how == "neither" and name in waits:
                    eq([x["gfx_waits"], told], [True, []], at)
                if how in ("fails", "held"):
                    eq(a in p._queue_stuck, True, at)
                sure = how == "neither" or (how, name) == ("held", "ok")  # (what's been done has been done, noted or not)
                eq(told, [] if not sure or name in waits or name == "moved_on" else ["gfx_applied" if name == "ok" else "gfx_failed"], at)


@test
@no_tries()
def another_game_as_its_queue_is_read():
    """The shortcut opens the second game right before it's asked whose the queue is, between that and its reading, there and back between them, or as another process has the records (it goes on waiting), or as the screen and the charger are waited for: what's tried and ended is always one game's own, whole, and the first one's is never done for the second one"""
    for when in ("before", "between", "back", "there and back", "waiting", "held"):
        a, opens, _ = shortcut()
        m._set_last(a, gfx_pending=GOAL, gfx_req=None, gfx_want="A's")
        first = m._whose_record(a)
        opens(1), T.look(a)
        m._set_last(a, gfx_pending=GOAL, gfx_req=None, gfx_want="B's", marker="B")
        its = first, m._whose_record(a)
        opens(0), T.look(a)
        whose, known, read, wait, took, tried, held = m._whose_record, m._context_known, m._get_last, m.LAST_WAIT_LOOP, [], [], []

        def now():
            if not took:  # noqa: B023
                took.append(1)  # noqa: B023
                took.append(second_opens(a, opens))  # noqa: B023

        class P(m.Plugin):
            async def apply_graphics(self, appid, preset, want, accepted):
                tried.append((want, m._MEANT_FOR.get()))  # noqa: B023
                return {"code": "moved_on"}

        def asked(appid):
            mine = sys._getframe(1).f_code.co_name == "_write_queued"
            if mine and when == "before":  # noqa: B023
                now()  # noqa: B023
            out = whose(appid)  # noqa: B023
            if mine and when in ("between", "back", "there and back"):  # noqa: B023
                now()  # noqa: B023
            if mine and when == "there and back":  # noqa: B023
                hands(a, opens, 0)  # noqa: B023
            if mine and when == "held" and not took:  # noqa: B023
                took.extend([0, m._last_file(a).read_bytes()])  # noqa: B023
                held.append(Holds().__enter__())  # noqa: B023
            return out

        def then(appid):
            out = read(appid)  # noqa: B023
            if when == "back" and took and sys._getframe(1).f_code.co_name == "_write_queued":  # noqa: B023
                hands(a, opens, 0)  # noqa: B023
            return out

        def context():
            if when == "waiting":  # noqa: B023
                now()  # noqa: B023
            return True
        m._whose_record, m._context_known, m._get_last = asked, context, then
        m.LAST_WAIT_LOOP, p = 0.1 if when == "held" else wait, P()
        try:
            run(p._write_queued(a, GOAL))
        finally:
            m._whose_record, m._context_known, m._get_last, m.LAST_WAIT_LOOP = whose, known, read, wait
            for x in held:
                x.__exit__()
        assert took, when
        if when == "before":  # (the second one's, by its own word)
            eq([tried, last(a)["gfx_pending"], last(a)["marker"]], [[("B's", its[1])], None, "B"], when)
        elif when == "there and back":  # (the first one's own once more)
            eq([tried, last(a)["gfx_pending"], last(a).get("marker")], [[("A's", first)], None, None], when)
        else:
            eq(a in p.__dict__.get("_queue_stuck", ()), when == "held", when)
            eq([[x[1] for x in tried], m._last_file(a).read_bytes()], [[first] if when == "waiting" else [], took[1]], when)


@test
@no_tries()
def told_of_the_game_it_is():
    """What was queued is done, or fails, and right before it's told the shortcut opens another game: seen already, not looked at yet (its data are still the first one's), or it can't be told which. Nothing's told, and what was done stays done. With none of that, or if Steam was only saving its list, it's told once"""
    for ok in (True, False):
        for at_try in (1, 2):
            for how in ("seen", "not seen", "no list", "no owner", "Steam saves its list", "neither"):
                a, opens, _ = shortcut()
                m._set_last(a, gfx_pending=GOAL, gfx_req=None, marker="A", panel={"goal": GOAL, "todo": 0, "state": "pending"})
                told, tries, did, backs = [], [], [], []

                class P(m.Plugin):
                    async def _notice(self, appid, d):
                        told.append(d["kind"])  # noqa: B023

                    async def apply_graphics(self, *x):
                        tries.append(1)  # noqa: B023
                        if len(tries) < at_try:  # noqa: B023
                            return {"ok": False, "code": "file_changed"}
                        return {"ok": True} if ok else {"ok": False, "code": "write_failed", "error": "x"}  # noqa: B023

                def info(text, *x):  # (the last thing before it's told)
                    if text.startswith("Graphics queued for") and "{" in text and not did:  # noqa: B023
                        did.append(1)  # noqa: B023
                        if how == "seen":  # noqa: B023
                            hands(a, opens, 1)  # noqa: B023
                        elif how == "not seen":  # noqa: B023
                            opens(1)  # noqa: B023
                        elif how == "no list":  # noqa: B023
                            was = m.installs.shortcuts
                            m.installs.shortcuts = lambda *x: type(was(*x))()
                            backs.append(lambda: setattr(m.installs, "shortcuts", was))  # noqa: B023
                        elif how == "Steam saves its list":  # (whole at the third look)  # noqa: B023
                            was, looks = m.installs.shortcuts, []
                            m.installs.shortcuts = lambda *x: was(*x) if len(looks) > 2 or looks.append(1) or len(looks) > 2 else type(was(*x))()
                            backs.append(lambda: setattr(m.installs, "shortcuts", was))  # noqa: B023
                        elif how == "no owner":  # noqa: B023
                            backs.append(cant(m.INSTALLS))  # noqa: B023
                    return log(text, *x)  # noqa: B023
                async def nap(s):
                    pass
                log, m.decky.logger.info = m.decky.logger.info, info
                sleep, asyncio.sleep, given, m.SHORTCUTS_WAIT = asyncio.sleep, nap, m.SHORTCUTS_WAIT, 5
                try:
                    run(P()._write_queued(a, GOAL))
                finally:
                    m.decky.logger.info, asyncio.sleep, m.SHORTCUTS_WAIT = log, sleep, given
                    for x in backs:
                        x()
                at = (ok, at_try, how)
                eq([did, len(tries), told], [[1], at_try, [] if how not in ("neither", "Steam saves its list") else ["gfx_applied" if ok else "gfx_failed"]], at)
                opens(0), T.look(a)
                x = last(a)
                eq([x["marker"], x.get("gfx_pending"), x["panel"]["state"]], ["A", None, "optimized" if ok else "pending"], at)


@test
@no_tries()
def failed_for_the_game_it_was():
    """A write that fails, or breaks, as the shortcut opens the second game: nothing's noted as failed of that one. With no change it's noted, as ever, and a Steam game's too, with the records taken by another process"""
    for breaks in (False, True):
        for how in ("changes", "neither", "steam"):
            a, opens, _ = shortcut() if how != "steam" else (4242001, None, None)

            class P(m.Plugin):
                async def _apply_graphics(self, appid, *x):
                    if how == "changes":  # noqa: B023
                        await asyncio.to_thread(second_opens, appid, opens)  # noqa: B023
                    if breaks:  # noqa: B023
                        raise RuntimeError("made up")
                    return {"ok": False, "code": "partial", "rolled_back": False}
            with Holds() if how == "steam" else contextlib.nullcontext():
                r = run(P().apply_graphics(a, GOAL))
            eq([r["ok"], r.get("code") == "partial"], [False, not breaks])
            eq(m._op_get(a), {} if how == "changes" else {"graphics": "unexpected" if breaks else "partial"}, (breaks, how))


@test
@no_tries()
def done_for_the_game_it_was():
    """An Optimize or a Restore is written, and before that's noted the shortcut opens the second game: what that one has as failed stays, and it's said to be done all the same. With no change, the game's own goes; and with no turn to note it, or no room, it's done too"""
    for what, ordered in (("optimize", False), ("restore", False), ("optimize", True), ("restore", True)):  # (ordered: by the panel, for the game it shows)
        for how in ("changes", "held", "no room", "neither"):
            a, opens, _ = shortcut()
            if what == "restore":
                assert run(m.Plugin().apply_graphics(a, GOAL))["ok"] and m._get_applied(a), "(there's something to put back)"
            opens(1), T.look(a)
            m._op_set(a, "graphics", "partial")
            opens(0), T.look(a)
            m._op_set(a, "graphics", "write_failed")
            real, op, wait, held = m._commit, m._op_set, m.LAST_WAIT, []

            def commits(*x, **k):
                out = real(*x, **k)  # noqa: B023
                if how == "changes":  # noqa: B023
                    hands(a, opens, 1)  # noqa: B023
                elif how == "held":  # noqa: B023
                    m.LAST_WAIT = 0.1
                    held.append(Holds().__enter__())  # noqa: B023
                return out

            def full(*x):
                raise OSError(errno.ENOSPC, "made up")
            m._commit, m._op_set = commits, full if how == "no room" else op
            try:
                name, args = ("apply_graphics", [GOAL]) if what == "optimize" else ("restore_last", [])
                r = run(m.Plugin().order(a, m._whose(a), name, args) if ordered else getattr(m.Plugin(), name)(a, *args))
            finally:
                m._commit, m._op_set, m.LAST_WAIT = real, op, wait
                for x in held:
                    x.__exit__()
            at = (what, ordered, how, r)
            assert r["out"]["ok"] and r["done"] if ordered else r["ok"], at
            eq(m._op_get(a), {"changes": {"graphics": "partial"}, "neither": {}}.get(how, {"graphics": "write_failed"}), at)


@test
def nobody_forgets_whose():
    """Who changes the record says whose it has to be, from before working out what's written. These are the ones that don't: inside an order, that has it, or what's written comes from the record itself, the request's own number, or nothing of the game"""
    import ast
    fine = {"_set_last", "_obs_stale", "_hold_used", "_fps_user", "keep_for_situation", "set_goal", "set_fps_target", "queue_graphics", "panel_left", "_set_tdp_pending", "tdp_pending_done",
            "_drop_limits_of", "_steam_written", "_native_write", "_check_graphics"}  # (the last four, in the record's turn. set_goal: nobody calls it)
    tree, found = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text()), {}
    need = {"_change_last": 3, "_set_last": 99, "_hold_auto": 3, "_hold_gfx": 3, "_mark_confirmed": 3, "_mark_watts": 3, "_queue_end": 3}

    def look(node, name=""):
        for x in ast.iter_child_nodes(node):
            called, given = (ast.unparse(x.func), len(x.args)) if isinstance(x, ast.Call) else ("", 0)
            if called == "_if_it_can":  # (app id, which, ...)
                called, given = ast.unparse(x.args[1]), len(x.args) - 1
            if need.get(called, 0) > given:
                found.setdefault(name, []).append(x.lineno)
            look(x, x.name if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) else name)
    look(tree)
    eq({k: v for k, v in found.items() if k not in fine}, {})


@test
def its_lost_note_comes_back():
    """The shortcut's note is lost, its newest copy can't be understood and an older one says whose it was: it can't be told, till the shortcut's looked at, that notes it again. Also with its program out of reach (a card taken out)"""
    for there in (True, False):
        a, _, _ = shortcut()
        assert run(m.Plugin().apply_graphics(a, GOAL))["ok"] and run(m.Plugin().restore_last(a))["ok"] and run(m.Plugin().apply_graphics(a, GOAL))["ok"]
        whose, stamps, exe = m._whose_record(a), m._stamps(a), Path(m._who(a)["real"])
        assert len(stamps) > 1
        (m.BACKUP_DIR / str(a) / stamps[-1] / "manifest.json").write_text("{")
        m.INSTALLS.write_text(json.dumps({k: v for k, v in json.loads(m.INSTALLS.read_text()).items() if k != str(a)}))
        away = exe.with_name("away")
        if not there:
            exe.rename(away)
        try:
            try:
                m._set_last(a, marker="A")
                raise AssertionError("it was hushed")
            except m.NotKnown:
                pass
            T.look(a)
            eq(m._whose_record(a), whose, there)
            m._set_last(a, marker="A")
            eq(last(a)["marker"], "A", there)
        finally:
            if not there:
                away.rename(exe)


@test
def a_shortcut_that_cant_be_told_keeps_nobody_else():
    """Its limits aren't Steam's to write, so it doesn't fail for that; and the others' go on"""
    a, b = shortcut()[0], record(queued()[0], fps_cap=40, steam={}, steam_pending={"fps": 40, "req": 1})
    m._set_last(a, fps_cap=40)
    p, sent = limits(), []
    keep = m._panel_active, m.Plugin._power_backend
    p._sessions, p._steam_emit = {a: {}, b: {}}, lambda x, d: sent.append(x)
    back = cant(m.INSTALLS)
    try:
        p._steam_sync(a)
        eq([run(p.steam_perf_ready()), sent], [True, [b]])
    finally:
        back()
        m._panel_active, m.Plugin._power_backend = keep


# ---------------------------------------------------------------- what can't be read nor written

@test
def not_to_be_read_isnt_empty():
    """It can't be read now: nothing's written over it, by whoever's to change it, and an Optimize isn't recorded over it either: it goes back"""
    a, f = queued()
    record(a, fps_target=45)
    whole, path, real = m._last_file(a).read_bytes(), m._last_file(a), Path.read_text

    def no(self, *x, **k):
        if self == path:
            raise OSError(errno.EIO, "made up")
        return real(self, *x, **k)
    ways = {"set": lambda: m._set_last(a, fps_cap=30), "queue": lambda: m._queue_end(a, GOAL), "confirmed": lambda: m._mark_confirmed(a, ["/x/1"]), "stale": lambda: m._obs_stale(a), "steam": lambda: limits_here(a)}

    def limits_here(a):
        real = m._panel_active, m.Plugin._power_backend
        try:
            limits()._steam_want(a, fps=30)
        finally:
            m._panel_active, m.Plugin._power_backend = real
    for name, do in ways.items():
        Path.read_text = no
        try:
            do()
            raise AssertionError(f"{name}: it was hushed")
        except OSError as e:
            eq(e.errno, errno.EIO, name)
        finally:
            Path.read_text = real
        eq([path.read_bytes() == whole, strays(), m._LAST_HELD, m._LAST_LOCK._is_owned()], [True, [], [0], False], name)
    # as its records are written
    commit, had = FS.commit, []

    def then(*x, **k):
        commit(*x, **k)
        had.append(path.read_bytes())  # (its automatic target was noted before)
        Path.read_text = no
    FS.commit = then
    try:
        r = run(m.Plugin().apply_graphics(a, GOAL))
    finally:
        FS.commit, Path.read_text = commit, real
    eq([r["ok"], r["rolled_back"], path.read_bytes() == had[0], f.read_text() == T.INI], [False, True, True, True])


@test
def one_thats_damaged_is_kept():
    """Cut short, or not a game's record: whole, under another name, before it's written again"""
    for raw in (b'{"fps_target": 4', b"[1]", b"\xff\xfe"):
        a, _ = queued()
        m._last_file(a).write_bytes(raw)
        eq(m._get_last(a), None)
        m._set_last(a, fps_cap=30)
        eq([last(a), [p.read_bytes() for p in m.APPLIED_DIR.glob(f"{a}.last.json.damaged-*")]], [{"fps_cap": 30}, [raw]])


@test
def one_that_cant_be_written():
    """No room, at the temporary file or as it takes its place: the record is as it was, with no temporary file, and the next one has its turn"""
    a = record(queued()[0], fps_target=45)
    whole = m._last_file(a).read_bytes()

    def full(*x, **k):
        raise OSError(errno.ENOSPC, "made up")
    for where, what in ((Path, "write_text"), (os, "replace")):
        real = getattr(where, what)
        setattr(where, what, full)
        try:
            m._set_last(a, fps_cap=30)
            raise AssertionError("it was hushed")
        except OSError as e:
            eq(e.errno, errno.ENOSPC)
        finally:
            setattr(where, what, real)
        eq([m._last_file(a).read_bytes() == whole, strays(), m._LAST_HELD], [True, [], [0]], what)
    Backend(lambda says: m._set_last(a, fps_cap=30)).end()
    eq([last(a)["fps_cap"], last(a)["fps_target"]], [30, 45])


# ---------------------------------------------------------------- who waits

class Holds:
    """Another process has the records' turn, and doesn't let go till it's told"""

    def __enter__(self):
        self.at, self.on = Gate(), Gate()

        def work(says):
            with m._last_turn():
                self.at.open(), self.on.wait()
        self.it = Backend(work)
        self.at.wait()
        return self

    def __exit__(self, *x):
        self.it.kill(), self.it.end()  # (killed, it lets go)
        self.at.close(), self.on.close()


@test
def the_event_loop_isnt_held_up():
    """It gives up soon, with nothing written; and a thread, that waits longer, doesn't keep this process's records meanwhile"""
    a = record(queued()[0])
    whole = m._last_file(a).read_bytes()
    waits, tried = m.LAST_WAIT, []
    assert m.LAST_WAIT_LOOP <= 0.5 < waits
    turn, sleep, kept = FS.turn, time.sleep, []

    def sleeps(s):
        if sys._getframe(1).f_code.co_name == "_last_turn":
            kept.append(m._LAST_LOCK._is_owned())
        sleep(s)

    def counted(folder, *x, **k):
        if folder == m.APPLIED_DIR:
            tried.append(k["wait"])
        return turn(folder, *x, **k)

    async def on_the_loop():
        t = time.monotonic()
        try:
            await m.Plugin().set_fps_target(a, 45)
            return "it was written"
        except OSError as e:
            return e.errno, time.monotonic() - t < waits / 2
    FS.turn, time.sleep = counted, sleeps
    try:
        with Holds():
            eq(run(on_the_loop()), (errno.EBUSY, True))
            eq([m._last_file(a).read_bytes() == whole, strays()], [True, []])
            seen, x = len(tried), threading.Thread(target=lambda: m._set_last(a, fps_cap=30))
            x.start()
            while len(tried) < seen + 2:  # (it's waiting)
                time.sleep(0.01)
            assert m._LAST_LOCK.acquire(timeout=waits / 2), "whoever waits for another process keeps this one's"
            m._LAST_LOCK.release()
        x.join(T.WAIT)
    finally:
        FS.turn, time.sleep = turn, sleep
    eq([x.is_alive(), last(a)["fps_cap"], set(tried), set(kept)], [False, 30, {0}, {False}], "let go as that one was killed; and never waited for with the lock taken")


@test
def what_waits_isnt_lost_for_that():
    """The records are another process's as what's queued is to be written, or as it's to be recorded: nothing failed, so it goes on queued, nobody's told and nothing's left halfway. And it's written once they're free"""
    keep = m.LAST_WAIT, m.LAST_WAIT_LOOP, FS.commit, FS.recorded
    for when in ("before", "written", "journaled"):
        a, f = queued()
        record(a)
        held = []

        def hold(do, *x, **k):
            out = do(*x, **k)
            held.append(Holds().__enter__())
            return out

        def work(says):
            tells(says)
            m.LAST_WAIT = m.LAST_WAIT_LOOP = 0.1
            if when != "before":  # noqa: B023
                name = {"written": "commit", "journaled": "recorded"}[when]  # noqa: B023
                real = getattr(FS, name)
                setattr(FS, name, lambda *x, **k: hold(real, *x, **k) if not held else real(*x, **k))  # noqa: B023
            T.writes(a)  # noqa: B023
            for x in held:  # noqa: B023
                x.__exit__()
        if when == "before":
            with Holds():
                out = Backend(work).end()
        else:
            out = Backend(work).end()
        eq([{x[1] for x in out if x[0] == "did"}, [x for x in out if x[0] == "told"]], [{"busy"}, []], (when, out))
        now = T.story(a, f)
        eq([now["written"], now["recorded"], now["pending"], now["copies"], now["journal"], now["attention"], {k: last(a)[k] for k in ALIEN}], [False, False, GOAL, [], [], {}, ALIEN], when)
        T.writes(a)
        eq(T.story(a, f), T.WHOLE, when)
    eq((m.LAST_WAIT, m.LAST_WAIT_LOOP, FS.commit, FS.recorded), keep)


@test
def what_is_done_stays_done():
    """A Restore, or an Optimize that was queued, is over but for a last note, and the records are another's: it's said to be done all the same"""
    a, f = optimized()
    keep, wait, op = m._obs_stale, m.LAST_WAIT_LOOP, m._op_set
    m.LAST_WAIT_LOOP = 0.1

    def stale(*x):
        with Holds():
            return keep(*x)
    m._obs_stale = stale
    try:
        eq([run(m.Plugin().restore_last(a))["ok"], f.read_text() == T.INI], [True, True])
    finally:
        m._obs_stale = keep
    a, f = queued()
    record(a, panel={"goal": GOAL, "todo": 0})
    held, told = [], []

    def done(appid, part, *x):
        op(appid, part, *x)
        if part == "graphics" and not x[0]:
            held.append(Holds().__enter__())

    class P(m.Plugin):
        async def _notice(self, appid, d):
            told.append(d["kind"])
    m._op_set = done
    try:
        run(P()._write_queued(a, GOAL))
    finally:
        m._op_set, m.LAST_WAIT_LOOP = op, wait
        for x in held:
            x.__exit__()
    eq([len(held), told, last(a)["preset"], last(a)["gfx_pending"]], [1, ["gfx_applied"], GOAL, None])


@test
def a_limit_and_what_its_for():
    """All or nothing: with the records another's, an FPS limit leaves no note of one that isn't there, nor one that Steam isn't asked for"""
    a = record(queued()[0], goal_key=GOAL, fps_target=40)
    real, n = m._change_last, []

    def busy(appid, fn, *x):
        n.append(1)
        if len(n) == stop:
            raise OSError(errno.EBUSY, "made up")
        return real(appid, fn, *x)
    kept = m._panel_active, m.Plugin._power_backend
    try:
        for stop in range(1, 7):  # (each of its writes, and none)
            record(a, limits_for={}, fps_cap=None, steam_pending={}, auto_fps={})
            n.clear()
            m._change_last = busy
            try:
                run(limits().set_fps_cap(a, 40))
            except OSError:
                pass
            finally:
                m._change_last = real
            eq(len({bool(last(a)["limits_for"].get("fps")), bool(last(a)["fps_cap"]), last(a)["steam_pending"].get("fps") == 40}), 1, (stop, last(a)))
        assert len(n) < stop and last(a)["fps_cap"] == 40, "the last time nothing was in the way"
    finally:
        m._panel_active, m.Plugin._power_backend = kept


@test
def an_old_record_is_looked_at():
    """A target kept by priority, from before Dec 17, with the records another's: it's told all the same, and that it's to be written again is waited for once, not at each look. Written once they're free"""
    a = record(queued()[0], goal_key=GOAL, targets={GOAL: 50})
    turn, tried = FS.turn, []
    wait, m.LAST_WAIT = m.LAST_WAIT, 0.1
    FS.turn = lambda folder, *x, **k: (tried.append(1) if folder == m.APPLIED_DIR else None, turn(folder, *x, **k))[1]
    try:
        with Holds():
            assert m._fps_user(a) == 50 and tried
            tried.clear()
            eq([m._fps_user(a), m._game_fps(a, GOAL), tried, last(a)["targets"]], [50, 50, [], {GOAL: 50}])
        b = record(queued()[0], goal_key=GOAL, targets={GOAL: 50})
        m._TARGETS_AGAIN[b] = time.monotonic() + 1e6
        m._choose_goal(b, "bateria")
        eq([last(b)["goal_key"], last(b)["fps_target"], m._TARGETS_AGAIN.pop(b) > 0], ["bateria", 50, True], "not lost with another priority chosen before it's written")
        m._TARGETS_AGAIN[a] = 0
        eq([m._fps_user(a), last(a)["targets"], last(a)["fps_target"], m._TARGETS_AGAIN], [50, {}, 50, {}])
    finally:
        FS.turn, m.LAST_WAIT = turn, wait


@test
def another_priority_chosen_meanwhile():
    """The one that's left keeps the automatic target it was used at: the one there is as it's changed, not the one there was"""
    a = record(queued()[0], goal_key="bateria", preset="bateria")
    held, real = [], m._hold_auto

    def holds(appid, goal, *x):
        real(appid, goal, *x)
        held.append(goal)
        if len(held) == 1:
            Backend(lambda says: m._set_last(a, goal_key="calidad", preset="calidad")).end()
    m._hold_auto = holds
    try:
        m._choose_goal(a, "equilibrado")
    finally:
        m._hold_auto = real
    eq([held, last(a)["goal_key"], sorted(last(a)["auto_fps"])], [["bateria", "calidad"], "equilibrado", ["bateria", "calidad"]])


@test
def changing_hands_doesnt_wait_either():
    """Its data can't change hands now: nothing's touched, and the next look does it"""
    a, opens, _ = shortcut()
    m._set_last(a, gfx_pending=None, fps_target=41)
    opens(1)
    with Holds():
        t = time.monotonic()
        try:
            m._change_hands(a)
            raise AssertionError("it changed hands")
        except OSError as e:
            eq([e.errno, time.monotonic() - t < m.LAST_WAIT / 2], [errno.EBUSY, True])
        eq([last(a).get("fps_target"), m._owner(a).get("moving")], [41, None])
    T.look(a)
    eq(last(a).get("fps_target"), None)
    opens(0), T.look(a)
    eq(last(a).get("fps_target"), 41)


@test
def no_lock_out_of_turn():
    """With the records' turn, nobody asks for a lock that goes before it, nor awaits: whoever has one of those may be waiting for it"""
    bad, names = [], ("_POWER_LOG_LOCK", "_INSTALLS_LOCK", "_PROFILES_LOCK", "_TUNE_LOCK", "_PDC_LOCK", "_LIMIT_LOCK")
    real = {n: getattr(m, n) for n in names}

    class Looked:
        def __init__(self, name):
            self.name, self.lock = name, real[name]

        def acquire(self, *x, **k):
            owned = getattr(self.lock, "_is_owned", lambda: False)()
            if m._LAST_HELD[0] and m._LAST_LOCK._is_owned() and not owned:
                bad.append((self.name, sys._getframe(2).f_code.co_name))
            return self.lock.acquire(*x, **k)

        def release(self):
            self.lock.release()

        def __enter__(self):
            return self.acquire()

        def __exit__(self, *_):
            self.release()

        def __getattr__(self, name):
            return getattr(self.lock, name)
    kept = m._panel_active, m.Plugin._power_backend
    for n in names:
        setattr(m, n, Looked(n))
    try:
        p = limits()
        a, _ = queued()

        async def life(a, whose=""):
            for name, x in (("set_game_goal", ["bateria"]), ("set_fps_target", [40]), ("set_fps_cap", [40]), ("set_native_tdp", [12]), ("queue_graphics", [GOAL]), ("queue_graphics", [None]), ("set_game_goal", [GOAL]),
                            ("apply_graphics", [GOAL]), ("restore_last", [])):
                r = await p.order(a, whose, name, x)
                assert r["done"] and (name not in ("apply_graphics", "restore_last") or r["out"]["ok"]), (name, r)
            await p.steam_written(a, {"fps": 40, "req": (last(a).get("steam_req"))})
            await p.steam_written(a, {"player": True, "own": True, "watts": 9, "fps": 30})
            await p.steam_written(a, {"player": True, "profile": True, "off": True, "own": False})
            await p.keep_for_situation(a)
            await asyncio.to_thread(p._drop_obsolete, a)
            await asyncio.to_thread(m._hold_gfx, a, GOAL)
            await asyncio.to_thread(m._mark_confirmed, a, ["/x/1"])
        run(life(a))
        s, opens, _ = shortcut()
        run(life(s, m._whose(s)))
        opens(1), T.look(s), opens(0), T.look(s)
    finally:
        for n in names:
            setattr(m, n, real[n])
        m._panel_active, m.Plugin._power_backend = kept
        for n in names:
            setattr(m, n, Looked(n))
        found, bad = bad, []
        with m._last_turn(), m._INSTALLS_LOCK:
            pass
        for n in names:
            setattr(m, n, real[n])
    eq([found, [x[0] for x in bad]], [[], ["_INSTALLS_LOCK"]], "none; and one that is would be seen")


@test
def nobody_writes_it_any_other_way():
    """main.py writes the record in its turn, and only there"""
    import ast
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    where = set()

    def look(node, name=""):
        for x in ast.iter_child_nodes(node):
            if isinstance(x, ast.Call) and "_last_file" in ast.unparse(x) and (
                    ast.unparse(x.func) in ("_write_atomic", "_write_own", "os.replace") or ast.unparse(x.func).split(".")[-1] in ("write_text", "write_bytes", "unlink", "rename", "replace", "open")):
                where.add((name, ast.unparse(x.func)))
            look(x, x.name if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) else name)
    look(tree)
    eq(where, {("_change_last", "_write_own"), ("_hand_over", "_write_own")})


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
            for x in list(T.ALIVE):  # nobody's left behind, whatever went wrong
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
