"""SweetSpot's own power limit, with its helper: whatever's crossed, what the console is left with is the last thing that stands: the player's last word while the game's open, and what there was before when it isn't.
The helper, the sessions and the files are made up, in a folder of the run's own; barriers with their time bounded."""
import asyncio
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402,F401
from origin_bench import m  # noqa: E402
from test_origin_real import eq, game  # noqa: E402

class Watched:
    """A lock of main.py's, that says how it's taken: `ok` tells whether it's right"""

    def __init__(self, lock, ok, what):
        self.lock, self.ok, self.what = lock, ok, what

    def acquire(self, *x, **k):
        if not self.ok():
            BAD.append(self.what)
        return self.lock.acquire(*x, **k)

    def release(self):
        self.lock.release()

    def __enter__(self):
        self.acquire()

    def __exit__(self, *x):
        self.release()


BAD, MAIN = [], threading.main_thread()
TESTS, BASE, WAIT = [], 20, 10
LOCKS = ("_INSTALLS_LOCK", "_PROFILES_LOCK", "_LAST_LOCK", "_HISTORY_LOCK", "_PDC_LOCK")


def free_of(*names):
    return lambda: not any(getattr(m, x)._is_owned() for x in names)


POWER, LIMIT = getattr(m, "_POWER_LOCK", None), getattr(m, "_LIMIT_LOCK", None)
if POWER:
    m._POWER_LOCK = Watched(POWER, lambda: threading.current_thread() is not MAIN and (POWER._is_owned() or not LIMIT._is_owned() and free_of(*LOCKS)()), "the console's turn: on the event loop, or after another lock")
    m._LIMIT_LOCK = Watched(LIMIT, lambda: LIMIT._is_owned() or free_of(*LOCKS)(), "the limit's: after another lock")


def test(f):
    TESTS.append(f)
    return f


class Console:
    """The helper's side: what it's at and what it's been told. `at` {what's asked ("set 9", "ok", "read"): barrier}: the first that asks for it waits there, in its own thread, until it's let go."""

    def __init__(self, *held):
        self.now, self.told, self.held = BASE, [], {k: (threading.Event(), threading.Event()) for k in held}

    def stop(self, what):
        there, go = self.held.pop(what, (None, None))
        if there:
            assert threading.current_thread() is not self.main, f"{what}: on the event loop"
            self.gates[what][0].set()
            assert self.gates[what][1].wait(WAIT), f"{what}: nobody let it go"

    async def reached(self, what):
        assert await asyncio.to_thread(self.gates[what][0].wait, WAIT), f"{what}: never got there"

    def let(self, what):
        self.gates[what][1].set()

    def helper(self, cmd):
        assert not any(getattr(m, x)._is_owned() for x in LOCKS), f"{cmd}: with another lock taken"
        if cmd == "get":
            self.stop("get")
            return {"ok": True, "pl1": self.now, "min": 5, "max": 30}
        self.stop(cmd)
        self.now = int(cmd.split()[1])
        self.told.append(self.now)
        self.stop(f"after {cmd}")
        return {"ok": True, "pl1": self.now, "min": 5, "max": 30}

    def __enter__(self):
        self.main, self.gates = threading.current_thread(), dict(self.held)
        P = m.Plugin
        self.real = m._helper, m._panel_active, P._power_backend, P._native_ok
        m._helper, m._panel_active, P._power_backend = self.helper, lambda: False, lambda p: "helper"

        def ok(p):
            self.stop("ok")
            return True
        P._native_ok = ok
        m.POWER_BASE.unlink(missing_ok=True)
        self.p = B.plugin()
        self.p._sessions = {}
        return self

    def __exit__(self, *x):
        for a, b in self.gates.values():
            b.set()
        m._helper, m._panel_active, m.Plugin._power_backend, m.Plugin._native_ok = self.real


def run(coro):
    """The loop's never held up: something of it goes on every little while, whatever waits"""
    async def go():
        last, worst, loop = [asyncio.get_running_loop().time()], [0], asyncio.get_running_loop()

        async def ticks():
            while True:
                await asyncio.sleep(0.02)
                worst[0] = max(worst[0], loop.time() - last[0])
                last[0] = loop.time()
        t = asyncio.create_task(ticks())
        try:
            return await asyncio.wait_for(coro, 60)
        finally:
            t.cancel()
            assert worst[0] < 3, f"the loop stood still {worst[0]:.1f} s"
    return B.run(go())


def saved(a):
    return m._native_get().get(str(a))


OPEN = {}  # {game: its session just as it opened}


def opened(c, a, watts=None, again=False):
    """The game's open, with its session, at that limit"""
    if a in OPEN and again:
        c.p._sessions[a] = dict(OPEN[a])
    else:
        B.run(c.p._on_start(a))
        OPEN[a] = dict(c.p._sessions[a])
    if watts:
        m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(a): watts}))
        c.p._sessions[a]["power_w"] = watts


# ---------------------------------------------------------------- as it opens

@test
def chosen_as_it_opens():
    """The game opens with 9 W kept, and while it's looked at whether they can be written the player accepts 11, takes them away, or goes for another priority or FPS target: 9 isn't written, nor goes back to being the session's."""
    async def other(p, a):
        assert await p.set_native_tdp(a, 11)

    async def away(p, a):
        assert await p.set_native_tdp(a, None)

    async def goal(p, a):
        assert await p.set_game_goal(a, "bateria")

    async def nothing(p, a):
        pass
    for then, kept, now in ((nothing, 9, 9), (other, 11, 11), (away, None, BASE), (goal, None, BASE)):
        a = game()
        B.run(m.Plugin().set_game_goal(a, "calidad"))
        with Console() as c:
            assert B.run(c.p.set_native_tdp(a, 9, {"goal": "calidad", "target": m._game_fps(a, "calidad")}))
            c.held["ok"] = c.gates["ok"] = (threading.Event(), threading.Event())

            async def go():
                t = asyncio.create_task(c.p._on_start(a))
                await c.reached("ok")
                await then(c.p, a)
                c.let("ok")
                await t
            run(go())
            eq([saved(a), c.p._sessions[a].get("power_w"), c.now], [kept, kept, now], then.__name__)
            assert kept == 9 or 9 not in c.told, (then.__name__, c.told)


@test
def closed_before_its_limits_written_as_it_opens():
    """It's gone, or it's another session of it, by the time it's known that it can be written."""
    for again in (False, True):
        a = game()
        with Console() as c:
            opened(c, a)  # (only to know what a session of it is)
        with Console("ok") as c:
            m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(a): 9}))

            async def go():
                t = asyncio.create_task(c.p._on_start(a))
                await c.reached("ok")
                c.p._sessions.pop(a)
                if again:
                    opened(c, a, again=True)
                c.let("ok")
                try:
                    await t
                except KeyError:
                    pass  # (its session is gone: what comes after the limit has nothing to go by)
            run(go())
            eq([c.told, (c.p._sessions.get(a) or {}).get("power_w")], [[], None], f"again: {again}")


# ---------------------------------------------------------------- one after another

@test
def written_in_the_order_they_were_asked():
    """The helper's still at 9 when the player's last word comes: whether the one before is about to write, writing or has just written, the console's left with the last one, and it's what's noted as written."""
    for at in ("get", "set 9", "after set 9"):
        for last, left in ((11, 11), (None, BASE)):
            a = game()
            with Console(at) as c:
                opened(c, a, 15)
                c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

                async def go():
                    one = asyncio.create_task(c.p.set_native_tdp(a, 9))
                    await c.reached(at)
                    two = asyncio.create_task(c.p.set_native_tdp(a, last))
                    for _ in range(20):
                        await asyncio.sleep(0.01)
                    c.let(at)
                    return await asyncio.gather(one, two)
                r = run(go())
                eq([c.now, c.told[-1], saved(a), c.p._sessions[a]["power_w"], r[1]], [left, left, last, last, True], f"{at}, {last}: {c.told}")
                last and eq((m._get_last(a) or {}).get("native_asked"), last, at)


@test
def a_late_thread_doesnt_undo_it():
    """The thread of the first one doesn't get to start until the second one's done: it finds it's no longer wanted."""
    for last, left in ((11, 11), (None, BASE)):
        a = game()
        with Console() as c:
            opened(c, a, 15)
            c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15
            real, n = asyncio.to_thread, []

            async def go():
                started, done = asyncio.Event(), asyncio.Event()

                async def late(f, *x):
                    if 9 in x and not n:
                        n.append(1)
                        started.set()
                        await asyncio.wait_for(done.wait(), WAIT)
                    return await real(f, *x)
                asyncio.to_thread = late
                one = asyncio.create_task(c.p.set_native_tdp(a, 9))
                await asyncio.wait_for(started.wait(), WAIT)
                assert await c.p.set_native_tdp(a, last)
                done.set()
                return await one
            try:
                r = run(go())
            finally:
                asyncio.to_thread = real
            eq([r, c.now, c.p._sessions[a]["power_w"]], [False, left, last], str(c.told))


@test
def one_taken_away_late():
    """And the other way round: it's taken away, and by the time that's written there's a new one."""
    a = game()
    with Console("get") as c:
        opened(c, a, 15)
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

        async def go():
            one = asyncio.create_task(c.p.set_native_tdp(a, None))
            await c.reached("get")
            two = asyncio.create_task(c.p.set_native_tdp(a, 11))
            for _ in range(20):
                await asyncio.sleep(0.01)
            c.let("get")
            return await asyncio.gather(one, two)
        eq([run(go()), c.now, saved(a)], [[True, True], 11, 11], str(c.told))


# ---------------------------------------------------------------- what waited to know where it's played

@test
def handed_over_late():
    """9 W waited to know the screen or the charger, and as they're handed over (from the watcher's thread) the player accepts 11, or takes them away."""
    for at in ("_limit_waits", "_native_write"):
        for last, left in ((11, 11), (None, BASE), ("same", 9)):
            a = game()
            with Console() as c:
                opened(c, a)
                m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(a): 9}))
                there, go_on, real = threading.Event(), threading.Event(), getattr(m.Plugin, at)

                def late(p, *x):
                    out = real(p, *x) if at == "_limit_waits" else None
                    if threading.current_thread() is not c.main and not there.is_set() and (at != "_limit_waits" or x[1:] == ("watts",) and out):
                        there.set()
                        assert go_on.wait(WAIT)
                    return out if at == "_limit_waits" else real(p, *x)
                drop = m.Plugin._drop_obsolete
                m.Plugin._drop_obsolete = lambda p, x: None  # (nothing's out of date: straight to what's handed over)
                setattr(m.Plugin, at, late)

                async def go():
                    one = asyncio.create_task(asyncio.to_thread(c.p._hand_over, a))
                    assert await asyncio.to_thread(there.wait, WAIT), at
                    two = asyncio.create_task(c.p.set_native_tdp(a, last)) if last != "same" else None
                    for _ in range(20):
                        await asyncio.sleep(0.01)
                    go_on.set()
                    await one
                    return two and await two
                try:
                    run(go())
                finally:
                    go_on.set()
                    setattr(m.Plugin, at, real)
                    m.Plugin._drop_obsolete = drop
                want = 9 if last == "same" else last
                eq([c.now, saved(a), c.p._sessions[a].get("power_w")], [left, want, want], f"{at}, {last}: {c.told}")


# ---------------------------------------------------------------- the close, and other games

def closes(c, a):
    """The close's own way, as far as the power goes: with no session worth keeping"""
    return c.p._look_at_close(a)


@test
def closed_as_its_written():
    """The game closes while its limit's being written, for the first time (nothing was known yet of what there was before) or not: what there was before comes back. Asked for once it's closing, it's kept for the next time, and the console
    isn't touched."""
    for at in ("get", "set 9", "after set 9"):
        for first in (True, False):
            a = game()
            with Console(at) as c:
                opened(c, a, None if first else 15)
                if not first:
                    c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

                async def go():
                    one = asyncio.create_task(c.p.set_native_tdp(a, 9))
                    await c.reached(at)
                    two = asyncio.create_task(closes(c, a))
                    for _ in range(20):
                        await asyncio.sleep(0.01)
                    assert await asyncio.wait_for(c.p.set_native_tdp(a, 12), WAIT), "it doesn't wait for the console"
                    c.let(at)
                    await asyncio.gather(one, two)
                run(go())
                eq([c.now, saved(a), 12 in c.told], [BASE, 12, False], f"{at}, first: {first}: {c.told}")


@test
def closed_and_opened_again():
    """The write of a session that's gone doesn't get to the next one's, that has its own."""
    a = game()
    with Console("get") as c:
        opened(c, a, 15)
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

        async def go():
            one = asyncio.create_task(c.p.set_native_tdp(a, 9))
            await c.reached("get")
            opened(c, a, again=True)
            two = asyncio.create_task(c.p.set_native_tdp(a, 11))
            for _ in range(20):
                await asyncio.sleep(0.01)
            c.let("get")
            await asyncio.gather(one, two)
        run(go())
        eq([c.now, c.p._sessions[a]["power_w"]], [11, 11], str(c.told))


@test
def another_games_limit_when_one_closes():
    """Two open: as one closes the other's comes back, the one it has by then."""
    a, b = game(), game()
    with Console("get") as c:
        opened(c, a, 15)
        opened(c, b, 9)
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

        async def go():
            one = asyncio.create_task(closes(c, a))
            await c.reached("get")
            two = asyncio.create_task(c.p.set_native_tdp(b, 12))
            for _ in range(20):
                await asyncio.sleep(0.01)
            c.let("get")
            await asyncio.gather(one, two)
        run(go())
        eq([c.now, c.told[-1], saved(b)], [12, 12, 12], str(c.told))
        run(closes(c, b))
        eq(c.now, BASE)


# ---------------------------------------------------------------- who changed it, and the helper itself


class Looked(dict):
    """A session: the first thread that sees its limit waits right after, with what it saw"""

    def __init__(self, ses, watts):
        super().__init__(ses, power_w=watts)
        self.there, self.go, self.done = threading.Event(), threading.Event(), False

    def get(self, k, *x):
        v = super().get(k, *x)
        if k == "power_w" and not self.done and threading.current_thread() is not MAIN:
            self.done = True
            self.there.set()
            assert self.go.wait(WAIT), "nobody let it go"
        return v


@test
def taken_away_as_another_ones_close_sees_it():
    """Two open. One closes and sees the other's 9 W, and right then the player takes them away, or accepts 11: 9 isn't written, the close goes on to its end, and the console's left with what there was before, or 11. The new limit is accepted with the
    close waiting: nobody has the limits' lock meanwhile. The control: nothing's touched, and it's 9."""
    for then, now in ((None, BASE), (11, 11), ("nothing", 9)):
        a, b = game(), game()
        with Console() as c:
            opened(c, a, 14)
            B.run(asyncio.to_thread(c.p._put_limit, a, c.p._sessions[a], 14))
            opened(c, b, 9)
            eq([c.now, c.told], [14, [14]])
            ses = c.p._sessions[b] = Looked(c.p._sessions[b], 9)

            async def go():
                t = asyncio.create_task(closes(c, a))
                assert await asyncio.to_thread(ses.there.wait, WAIT), "never got there"
                more = []
                if then != "nothing":
                    more.append(asyncio.create_task(c.p.set_native_tdp(b, then)))
                    for _ in range(int(WAIT / 0.01)):
                        if dict.get(ses, "power_w") == then:
                            break
                        await asyncio.sleep(0.01)
                    eq([dict.get(ses, "power_w"), more[0].done()], [then, False], "accepted, and waiting for its turn")
                ses.go.set()
                return await asyncio.gather(t, *more)
            r = run(go())
            eq([c.now, c.told], [now, [14, now]], f"{then}: {r}")
            eq([a in c.p._sessions, saved(b), ses.get("power_w"), bool(ses.get("power_user"))], [False, *([then if then != "nothing" else 9] * 2), False], str(then))
            eq(c.p._tdp_base, None if then is None else BASE, f"{then}: what there was before")
            run(closes(c, b))
            eq([c.now, c.p._tdp_base, m.POWER_BASE.exists()], [BASE, None, False], f"{then}: and once that one closes too")


@test
def its_own_write_isnt_the_players():
    """The watcher looks just as the helper has set a limit and it isn't noted yet: it isn't taken for the player's. One that is, is."""
    a = game()
    with Console("after set 9") as c:
        opened(c, a, 15)
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15

        async def go():
            one = asyncio.create_task(c.p.set_native_tdp(a, 9))
            await c.reached("after set 9")
            await asyncio.wait_for(asyncio.to_thread(c.p._power_watch), WAIT)
            c.let("after set 9")
            await one
        run(go())
        eq([c.now, bool(c.p._sessions[a].get("power_user"))], [9, False])
        c.now = 14
        run(asyncio.to_thread(c.p._power_watch))
        eq(c.p._sessions[a]["power_user"], True)


@test
def accepted_over_somebody_elses():
    """Somebody has set 14 W outside, and the player accepts one here before the watcher knows: as it's asking the console, or before it's been written. It's the player's last word: it's written, and the session goes on being SweetSpot's.
    The same with the very number it had. And one the helper refuses doesn't leave the watcher blind."""
    for when in ("as it asks", "before it's written"):
        for w in (9, 15):
            a, real = game(), asyncio.to_thread
            with Console("get") if when == "as it asks" else Console() as c:
                opened(c, a, 15)
                c.now, c.p._tdp_base, c.p._power_set = 14, BASE, 15

                async def go():
                    if when == "as it asks":
                        one = asyncio.create_task(asyncio.to_thread(c.p._power_watch))
                        await c.reached("get")
                        two = asyncio.create_task(c.p.set_native_tdp(a, w))
                        for _ in range(20):
                            await asyncio.sleep(0.01)
                        c.let("get")
                        await one
                        return await two

                    async def late(f, *x):  # (the watcher looks just before)
                        if w in x:
                            await real(c.p._power_watch)
                        return await real(f, *x)
                    asyncio.to_thread = late
                    return await c.p.set_native_tdp(a, w)
                try:
                    eq([run(go()), c.now, saved(a), bool(c.p._sessions[a].get("power_user"))], [True, w, w, False], f"{when}, {w}: {c.told}")
                finally:
                    asyncio.to_thread = real
    a = game()
    with Console() as c:
        opened(c, a, 15)
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15
        real, m._helper = m._helper, lambda cmd: {"ok": False} if cmd.startswith("set") else c.helper(cmd)
        eq(run(c.p.set_native_tdp(a, 9)), False)
        m._helper = real
        c.now = 14
        run(asyncio.to_thread(c.p._power_watch))
        eq(c.p._sessions[a]["power_user"], True)


@test
def dropped_as_another_ones_accepted():
    """9 W are out of date, and as that's worked out (from the watcher's thread) the player accepts 11: 11 stays, with what it was accepted for."""
    a = game()
    B.run(m.Plugin().set_game_goal(a, "calidad"))
    with Console() as c:
        opened(c, a)
        m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(a): 9}))
        m._set_last(a, limits_for={"watts": {"goal": "bateria", "target": 30, "w": 9}}, native_written=None, native_asked=None)
        real, there, go_on = m._limit_obsolete, threading.Event(), threading.Event()

        def late(*x):
            out = real(*x)
            if threading.current_thread() is not MAIN and not there.is_set():
                there.set()
                assert go_on.wait(WAIT)
            return out
        m._limit_obsolete = late

        async def go():
            one = asyncio.create_task(asyncio.to_thread(c.p._drop_obsolete, a))
            assert await asyncio.to_thread(there.wait, WAIT)
            assert await c.p.set_native_tdp(a, 11)
            go_on.set()
            await one
        try:
            run(go())
        finally:
            go_on.set()
            m._limit_obsolete = real
        eq([saved(a), c.now, m._get_last(a)["limits_for"]["watts"]["goal"]], [11, 11, "calidad"])


@test
def the_trial_isnt_asked_on_the_event_loop():
    """It may be waiting for the console with its own lock taken: what's asked of it as a game opens, or as Steam's about to write, is from a thread. And unloaded, it writes nothing any more."""
    a, on, real = game(), [], m.trial.Engine.get
    m.trial.Engine.get = lambda e, x: on.append(threading.current_thread() is MAIN) or real(e, x)
    try:
        with Console() as c:
            run(c.p._on_start(a))
            run(c.p.steam_perf_check(a, {"there": {"own": True, "watts": 9}}))
            assert len(on) >= 2 and not any(on), on
            # and as the second session of one closes, it's judged by what was read before
            on.clear()
            ses, real_rec, real_ok = c.p._sessions[a], c.p._trial_record, m.evidence.power_ok
            ses.update(trial={"id": "x", "n": 2}, fps=[[60, 57, 8, 60 * (i + 1), "gamescope", 0] for i in range(12)])
            ses["m0"] -= 1800
            ses["boot0"] -= 1800
            c.p._tr().rt[a] = {"n": 2, "w0": None, "limit": 9, "moved": False, "cut": False}
            c.p._trial_record = lambda *x: {"n": 2, "win_min": 99}
            m.evidence.power_ok = lambda rec: (True, None, None)
            try:
                run(c.p._look_at_close(a))
            finally:
                c.p._trial_record, m.evidence.power_ok = real_rec, real_ok
                c.p._tr().rt.pop(a, None)
            assert on and not any(on), on
            c.p._tdp_base = None
            run(c.p._unload())
            eq([run(asyncio.to_thread(c.p._trial_helper_write, a, {"tid": 1, "req": 2, "watts": 9, "expect": [BASE]})), c.told], [{"tid": 1, "req": 2, "voided": True}, []])
    finally:
        m.trial.Engine.get = real


@test
def each_gets_its_own_answer():
    """Two threads ask the helper at once: one's question isn't written before the other's answer has been read."""
    class Pipe:
        def __init__(self):
            self.asked, self.worst, self.first, self.second = [], 0, threading.Event(), threading.Event()
            self.stdin = self.stdout = self

        def poll(self):
            return None

        def write(self, b):
            self.asked.append(b.decode().strip())
            self.worst = max(self.worst, len(self.asked))
            (self.second if self.first.is_set() else self.first).set()

        def flush(self):
            pass

        def readline(self):
            self.second.wait(0.3)  # (time for the other one to cut in, if it can)
            return json.dumps({"ok": True, "to": self.asked.pop()}).encode()
    real, h, out = m._TDP_HELPER, Pipe(), {}
    m._TDP_HELPER = h
    try:
        ts = [threading.Thread(target=lambda x=x: out.update({x: m._helper(x)["to"]})) for x in ("get", "set 9")]
        ts[0].start()
        assert h.first.wait(WAIT)
        ts[1].start()
        for t in ts:
            t.join(WAIT)
        eq([out, h.worst], [{"get": "get", "set 9": "set 9"}, 1])
    finally:
        m._TDP_HELPER = real


@test
def what_was_left_from_before_as_a_game_opens():
    """The plugin stopped with a limit of a game's in place, and as what there was is about to be put back a game with its own opens: its own stays."""
    a = game()
    with Console() as c:
        c.now, c.p._tdp_base, c.p._power_set = 15, BASE, 15
        m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(a): 9}))
        sleep, thread = asyncio.sleep, asyncio.to_thread

        async def go():
            there, on = asyncio.Event(), asyncio.Event()

            async def late(f, *x):  # (it had looked, and there was no game; its thread gets to start once there's one, with its limit written)
                if not there.is_set():
                    there.set()
                    await asyncio.wait_for(on.wait(), WAIT)
                return await thread(f, *x)
            asyncio.sleep, asyncio.to_thread = (lambda s: sleep(0 if s >= 5 else s)), late
            one = asyncio.create_task(c.p._restore_stale_base())
            await asyncio.wait_for(there.wait(), WAIT)
            asyncio.sleep, asyncio.to_thread = sleep, thread
            await c.p._on_start(a)
            on.set()
            await one
        try:
            run(go())
        finally:
            asyncio.sleep, asyncio.to_thread = sleep, thread
        eq([c.now, c.told[-1]], [9, 9], str(c.told))


@test
def unloaded_as_its_written():
    """The plugin's unloaded while a limit's being written: what there was before is the last thing written."""
    a, real = game(), asyncio.to_thread
    with Console("get") as c:
        opened(c, a)

        async def go():
            gone = asyncio.Event()

            async def late(f, *x):  # (the last one's thread doesn't get to start until it's all been put back)
                if 11 in x:
                    await asyncio.wait_for(gone.wait(), WAIT)
                return await real(f, *x)
            one = asyncio.create_task(c.p.set_native_tdp(a, 9))
            await c.reached("get")
            asyncio.to_thread = late
            last = asyncio.create_task(c.p.set_native_tdp(a, 11))
            await asyncio.sleep(0.05)
            two = asyncio.create_task(c.p._unload())
            await asyncio.sleep(0.05)
            c.let("get")
            await asyncio.gather(one, two)
            gone.set()
            return await last
        try:
            eq([run(go()), c.now, saved(a)], [False, BASE, 11], str(c.told))
        finally:
            asyncio.to_thread = real


def main():
    bad = 0
    for f in TESTS:
        try:
            BAD.clear()
            f()
            assert not BAD, sorted(set(BAD))
            print("ok   ", f.__name__, flush=True)
        except BaseException as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:500], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
