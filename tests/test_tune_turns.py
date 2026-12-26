"""What's learned is one file for every game (tune.json), read, changed and written whole. Two processes of the plugin that learn at once, or one that learns as the other hands a shortcut's data to another game, take turns: nobody's is lost,
nor left as another's. Real processes over made-up games, stopped between what's read and what's written.  Usage: python3 tests/test_tune_turns.py"""
import ast
import asyncio
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_tune_hands as H  # noqa: E402  (first: it takes the plugin as it's then)
from test_two_backends import ALIVE, Backend, Gate, says_if_it_waits  # noqa: E402
from origin_bench import m  # noqa: E402
from test_origin_real import GOAL, SPARE, eq, game, go  # noqa: E402
from test_outward import Out  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def learns(a, watts, inside=lambda: None, owner=None):
    """main.py's own way of writing it: 16 W for one, 25 W for the other"""
    def fn(g):
        inside()
        g["watts"] = watts
        return True
    return m._update_tune(a, GOAL, fn, owner=m._standing(a) if owner is None else owner)


def watts(a):
    """What's learned of the game that's there, as a plugin that has just started reads it"""
    said = []

    def reads():
        said.extend(e.get("watts") for e in (m._load_tune().get(str(a)) or {}).values())
    reads()
    return said


def two():
    """A shortcut with 16 W learned of A, the one there, and 25 W of B"""
    t = H.Two()
    t.to("B")
    assert learns(t.a, 25)
    t.to("A")
    assert learns(t.a, 16)
    eq(watts(t.a), [16])
    return t


class Learning:
    """Another process that has read tune.json and is about to write it"""

    def __init__(self, a, w):
        self.at, self.on = Gate(), Gate()
        self.it = Backend(lambda says: says("wrote", learns(a, w, lambda: (self.at.open(), self.on.wait()))))
        self.at.wait()

    def ends(self) -> list:
        self.on.open()
        return self.it.end()

    def killed(self):
        self.it.kill()
        self.it.end()


def each_its_own(t, a=16, b=25, msg=""):
    t.look()  # (what couldn't be done as the other one was at it)
    now = {t.now: watts(t.a)}
    other = "A" if t.now == "B" else "B"
    t.to(other)
    now[other] = watts(t.a)
    t.to("A" if other == "B" else "B")
    eq([now, watts(t.a)], [{"A": [a], "B": [b]}, [a if t.now == "A" else b]], msg)


@test
def handed_over_as_the_other_one_learns():
    """It has looked whose they are and hasn't written yet; this one is to give the data to B, and can't till it's done. Killed there, the same"""
    for ends in (True, False):
        t = two()
        other = Learning(t.a, 17)
        t.opens("B")
        t.look()
        eq(m._other_program(t.a), True, "not yet")
        if ends:
            eq(other.ends(), [["wrote", True]])
        else:
            other.killed()
        each_its_own(t, 17 if ends else 16, 25, ends)


@test
def decided_before_and_written_after():
    """The other process gets its turn once they're B's: it isn't written, it doesn't say it was, and B's 25 W are B's"""
    t = two()
    whose = m._standing(t.a)
    t.to("B")
    asked = []
    eq([Backend(lambda says: says("wrote", learns(t.a, 16, lambda: says("asked"), whose))).end(), learns(t.a, 16, lambda: asked.append(1), whose), asked], [[["wrote", None]], None, []])
    each_its_own(t)


@test
def two_games_at_once():
    """Two processes, a game each: the second waits, reads what the first has written, and both stay"""
    for ends in (True, False):
        a, b, there = game(), game(), Gate()
        assert learns(a, 14) and learns(b, 15)
        one = Learning(a, 16)
        two_ = Backend(lambda says: (says_if_it_waits(there), says("wrote", learns(b, 25))))
        there.wait()
        eq([watts(a), watts(b)], [[14], [15]])
        if ends:
            eq(one.ends(), [["wrote", True]])
        else:
            one.killed()
        eq([two_.end(), watts(a), watts(b)], [[["wrote", True]], [16 if ends else 14], [25]], ends)


@test
def two_threads_at_once():
    """In one process it's the same: many at once, a game each, and none lost"""
    games = [game() for _ in range(6)]
    ts = [threading.Thread(target=learns, args=(a, 10 + i)) for i, a in enumerate(games)]
    for x in ts:
        x.start()
    for x in ts:
        x.join(30)
    eq([watts(a) for a in games], [[10 + i] for i in range(6)])


@test
def the_change_was_cut_short():
    """There's no room to end a change of hands, at either half: nothing's learned of the shortcut, and it isn't said it was; another game's is, and stays. Then it's ended, and each has its own"""
    for step in ("put_away", "bring_back"):
        for by_another in (False, True):
            t, g = two(), game()
            whose, real = m._standing(t.a), getattr(m.custody, step)

            def no_room(*x):
                raise OSError(28, "No space left on device")
            t.opens("B")
            setattr(m.custody, step, no_room)
            try:
                Backend(lambda says: H.B.run(m.Plugin().get_game(t.a))).end() if by_another else H.B.run(m.Plugin().get_game(t.a))
                eq(m._other_program(t.a), True, "still to be ended")
                eq([learns(t.a, 20, owner=whose), learns(g, 21)], [None, True], step)
            finally:
                setattr(m.custody, step, real)
            each_its_own(t, msg=(step, by_another))
            eq(watts(g), [21])


@test
def one_that_never_ends():
    """It isn't waited for ever, nothing's written, and nobody's told that something was learned; whoever runs the plugin's loop goes on meanwhile"""
    t = H.Two()
    go(t.a, SPARE)
    had, g = m.TUNE_FILE.read_text(), game()
    other, wait, real, gaps = Learning(g, 16), m.TUNE_WAIT, m.Plugin._on_exit, []

    async def closes(p, a, *x, **k):
        async def ticks():
            last = time.monotonic()
            while True:
                await asyncio.sleep(0.01)
                gaps.append(time.monotonic() - last)
                last = time.monotonic()
        tick = asyncio.create_task(ticks())
        try:
            return await real(p, a, *x, **k)
        finally:
            tick.cancel()
    m.TUNE_WAIT, m.Plugin._on_exit = 1.5, closes
    try:
        with Out() as o:
            start = time.monotonic()
            go(t.a, SPARE)  # (the second one: it'd be offered less power)
            took = time.monotonic() - start
        eq([m.TUNE_FILE.read_text() == had, [x for x in o.events if x[1] in ("notice", "learned") and "improve" in str(x)]], [True, []])
        assert any("nothing written" in x for x in o.lines), o.lines
        assert took > 1.5 and max(gaps) < 1, (took, max(gaps))
    finally:
        m.TUNE_WAIT, m.Plugin._on_exit = wait, real
        eq(other.ends(), [["wrote", True]])
    eq(watts(g), [16])
    go(t.a, SPARE)
    assert any(e.get("votes") or e.get("watts") for e in t.file().values()), "and it goes on learning"


@test
def the_disk_says_no():
    """It isn't said it was written: it's raised, the file's what it was, and the next one has its turn"""
    a, b = game(), game()
    assert learns(a, 14)
    had, real = m.TUNE_FILE.read_bytes(), m._write_atomic

    def no(p, text):
        if p == m.TUNE_FILE:
            raise OSError(28, "No space left on device")
        return real(p, text)
    m._write_atomic = no
    try:
        learns(a, 16)
        raise AssertionError("it was hushed")
    except OSError:
        pass
    finally:
        m._write_atomic = real
    eq(m.TUNE_FILE.read_bytes(), had)
    eq([Backend(lambda says: says("wrote", learns(b, 25))).end(), watts(a), watts(b)], [[["wrote", True]], [14], [25]])


@test
def never_on_the_event_loop():
    """It may wait: every call of it is handed to a thread, or is in something that is"""
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    direct = [f.name for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) for x in ast.walk(f) if isinstance(x, ast.Call) and ast.unparse(x.func) == "_update_tune"]
    eq(direct, ["_reconsider"])
    uses = [ast.unparse(x) for x in ast.walk(tree) if isinstance(x, ast.Call) and "_reconsider" in ast.unparse(x)]
    assert uses and all("asyncio.to_thread(self._reconsider" in x for x in uses), uses


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
        finally:
            for x in list(ALIVE):  # nobody's left behind, whatever went wrong
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
