"""Two backends of SweetSpot alive at once (Decky can lose track of one and start another next to it) asked to write the same game's queued Optimize.
Real processes, each with its own Plugin, over the same made-up files; pipes say who goes when. Whatever they do, what's said, the file, its copy and
what's still queued tell one story, also once the plugin has started again.
Plain script:  python3 tests/test_two_backends.py"""
import asyncio
import fcntl
import json
import os
import select
import signal
import sys
import time
import traceback

from test_installs import INI, look, m, run, steam, two_programs

TESTS = []
GOAL, WAIT = "calidad", 30


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


class Gate:
    """Opened once by one process, and any other may wait for it."""

    def __init__(self):
        self.r, self.w = os.pipe()

    def open(self):
        os.write(self.w, b"x" * 8)

    def wait(self):
        if not select.select([self.r], [], [], WAIT)[0]:
            raise TimeoutError("nobody opened it")
        os.read(self.r, 1)

    def close(self):
        os.close(self.r), os.close(self.w)


ALIVE = []


class Backend:
    """work(says) in a process of its own. says(x): kept for whoever started it, even if it's killed."""

    def __init__(self, work):
        r, w = os.pipe()
        sys.stdout.flush(), sys.stderr.flush()
        self.pid = os.fork()
        if not self.pid:  # never back to this script: not even its folders are its own to remove
            try:
                os.close(r)
                work(lambda *x: os.write(w, (json.dumps(x) + "\n").encode()))
            except BaseException:  # noqa: BLE001
                os.write(w, (json.dumps(["broke", traceback.format_exc()[-700:]]) + "\n").encode())
            finally:
                os._exit(0)
        os.close(w)
        self.r, self.out, self.ended = r, b"", False
        ALIVE.append(self)

    def end(self) -> list:
        """What it said, once it has ended."""
        until = time.monotonic() + 2 * WAIT
        while not self.ended:
            if not select.select([self.r], [], [], max(0, until - time.monotonic()))[0]:
                self.kill()
                raise TimeoutError("it didn't end")
            self.out += (got := os.read(self.r, 65536))
            if not got:
                os.close(self.r)
                self._gone()
        said = [json.loads(x) for x in self.out.splitlines()]
        assert not [x for x in said if x[0] == "broke"], said
        return said

    def _gone(self):
        os.waitpid(self.pid, 0)
        self.ended = True
        ALIVE.remove(self)

    def kill(self):
        if not self.ended:  # (not waited for yet: its number is still its own)
            os.kill(self.pid, signal.SIGKILL)


def tells(says):
    """This process's Plugin says what each write came to and what the player is told."""
    apply = m.Plugin.apply_graphics

    async def applies(self, *x, **k):
        r = await apply(self, *x, **k)
        says("did", "ok" if r.get("ok") else r.get("code") or r.get("error"))
        return r

    async def notice(self, appid, d):
        says("told", d.get("kind"))
    m.Plugin.apply_graphics, m.Plugin._notice = applies, notice


def stops_at(where, name, there: Gate, on: Gate, after=False):
    """As it first gets to where.name, it says so and waits."""
    real, been = getattr(where, name), []

    def f(*x, **k):
        out = real(*x, **k) if after else None
        if not been:
            been.append(1)
            there.open()
            on.wait()
        return out if after else real(*x, **k)
    setattr(where, name, f)


def writes(a):
    run(m.Plugin()._apply_queued(a, GOAL))


def starts_again(a) -> list:
    """The plugin, on its own now, starts with the game closed. → what it says"""
    def work(says):
        tells(says)

        async def nothing(self):
            return None
        m.Plugin._watch = m.Plugin._yield_to_newer = nothing
        m._running_appids = lambda: set()

        async def go():
            await m.Plugin()._main()
            for _ in range(200):
                ts = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and "_apply_queued" in repr(t.get_coro())]
                if not ts:
                    return
                await asyncio.wait(ts, timeout=WAIT)
        run(go())
    return Backend(work).end()


_n = [0]


def queued():
    """A made-up game, closed, with an Optimize still to be written. → (id, its file)"""
    _n[0] += 1
    a, d = steam(f"Two Backends {_n[0]}", {"bin/m.exe": b"MZ" + b"\0" * 200}, prefix=True)
    f = d / "settings.ini"
    f.write_text(INI)
    look(a)
    m._set_last(a, gfx_pending=GOAL)
    return a, f


def story(a, f) -> dict:
    """What's left on the disk"""
    last = m._get_last(a) or {}
    copies = m._stamps(a)
    return {"written": f.read_text() != INI, "recorded": bool(m._get_applied(a)), "pending": last.get("gfx_pending"),
            "copies": [(m.BACKUP_DIR / str(a) / s / "0.bak").read_text() == INI for s in copies],
            "journal": sorted(p.name for p in (m.BACKUP_DIR / str(a)).glob("journal*")) if (m.BACKUP_DIR / str(a)).exists() else [],
            "attention": m._op_get(a), "strays": sorted(p.name for p in f.parent.iterdir() if "sweetspot" in p.name)}


def says_if_it_waits(there: Gate):
    """The turn is somebody else's: it says so, and waits for it."""
    real, said = fcntl.flock, []

    def f(fd, how):
        try:
            return real(fd, how)
        except BlockingIOError:
            if not said:
                said.append(1)
                there.open()
            raise
    fcntl.flock = f


FS = m.filesafe
POINTS = {"its copy made, nothing written": (FS, "commit"), "right before replacing the file": (FS.Temps, "put"),
          "written, not recorded": (FS, "recorded"), "recorded, not ended": (FS, "done")}
WHOLE = {"written": True, "recorded": True, "pending": None, "copies": [True], "journal": [], "attention": {}, "strays": []}


def both(a, point, asks, kill=False) -> tuple:
    """One backend stops at `point` of writing what waits, and another is asked for something: it goes as far as it can. Then the first one ends (or is
    killed), and then the other. → (what the first said, what the other did)"""
    at, on, there, go = (Gate() for _ in range(4))

    def first(says):
        tells(says), stops_at(*POINTS[point], at, on), writes(a)

    def other(says):
        tells(says), says_if_it_waits(there), stops_at(FS, "put_back", there, go)
        asks(a)
        there.open()
    A, B = Backend(first), None
    try:
        at.wait()
        B = Backend(other)
        there.wait()
        A.kill() if kill else on.open()
        one = A.end()
        go.open()
        return one, B.end()
    finally:
        for x in (A, B):
            if x:
                x.kill()
        for g in (at, on, there, go):
            g.close()


@test
def written_once_and_said_once():
    """What's being written isn't taken for a write cut short: undone, it was still said to be applied, with no copy and nothing waiting."""
    for point in POINTS:
        a, f = queued()
        one, other = both(a, point, writes)
        eq(one, [["did", "ok"], ["told", "gfx_applied"]], point)
        eq([x for x in other if x[0] == "told"], [], f"{point}: the other has nothing to say")
        eq(story(a, f), WHOLE, point)
        eq((starts_again(a), story(a, f)), ([], WHOLE), f"{point}: and so it stays")


@test
def restored_by_the_other_once_its_written():
    """The player's Restore waits for it to end, and then undoes it whole"""
    for point in ("written, not recorded", "recorded, not ended"):
        a, f = queued()
        one, _ = both(a, point, lambda a: run(m.Plugin().restore_last(a)))
        eq(one, [["did", "ok"], ["told", "gfx_applied"]], point)
        now = story(a, f)
        eq([now[k] for k in ("written", "recorded", "pending", "journal", "attention")], [False, False, None, [], {}], point)
        assert True in now["copies"], (point, now)
        eq((starts_again(a), story(a, f)), ([], now), point)


@test
def killed_as_the_other_waits():
    """Whoever was writing is gone, however it went: the other has the turn, undoes what was left and writes it, once"""
    for point in POINTS:
        a, f = queued()
        one, other = both(a, point, writes, kill=True)
        eq(one, [], point)
        then = starts_again(a)
        # (recorded, nothing is queued any more: it's left for the game's next operation, or the next start, as with nobody else there)
        eq((other, then) if point != "recorded, not ended" else (then, other), ([["did", "ok"], ["told", "gfx_applied"]], []), point)
        eq(story(a, f), WHOLE, point)


@test
def killed_alone():
    """Nobody else was there: it's undone and written as the plugin starts"""
    for point in POINTS:
        a, f = queued()
        at, on = Gate(), Gate()
        A = Backend(lambda says: (tells(says), stops_at(*POINTS[point], at, on), writes(a)))
        try:
            at.wait()
        finally:
            A.kill()
        eq(A.end(), [], point)
        eq(starts_again(a), [["did", "ok"], ["told", "gfx_applied"]], point)
        eq(story(a, f), WHOLE, point)
        at.close(), on.close()


@test
def one_that_never_ends_isnt_waited_for_ever():
    """It gives up with nothing touched: what was queued stays so, and what's asked for now says why"""
    a, f = queued()
    at, on = Gate(), Gate()
    A = Backend(lambda says: (tells(says), stops_at(*POINTS["written, not recorded"], at, on), writes(a)))

    def impatient(asks):
        def work(says):
            tells(says)
            FS.TURN_WAIT = 0.2
            asks(says)
        return Backend(work).end()
    try:
        at.wait()
        eq(impatient(lambda says: writes(a)), [["did", "busy"], ["did", "busy"]], "tried twice, and nobody's told it failed")
        last = m._get_last(a)
        eq([last.get("gfx_pending"), last.get("gfx_waits"), m._op_get(a)], [GOAL, True, {}], "it waits")
        for ask in (lambda p: p.apply_graphics(a, GOAL), lambda p: p.restore_last(a), lambda p: p.restore_backup(a, "20000101-000000-00")):
            got = [x for x in impatient(lambda says: says("got", run(ask(m.Plugin())))) if x[0] == "got"][0][1]
            eq([got.get("ok"), got.get("code"), got.get("error")], [False, "busy", m.tr("err.write.busy")])
            eq(m._op_get(a), {}, "nor is it noted: the other one may have applied them by then")
        on.open()
        eq(A.end(), [["did", "ok"], ["told", "gfx_applied"]])
    finally:
        A.kill()
        at.close(), on.close()
    now = story(a, f)
    eq(now, WHOLE)
    eq((starts_again(a), story(a, f)), ([], WHOLE))


def opened(*ids):
    """The games that run, for every process"""
    new = m.HOME / "running.new"
    new.write_text(json.dumps(ids))
    new.replace(m.HOME / "running.json")


def sees_whats_opened():
    m._game_running = lambda a: a in json.loads((m.HOME / "running.json").read_text())


@test
def opened_while_it_waits():
    """The game is opened as an Optimize waits for the other process, and that one is killed: nothing's put back nor written till it's closed"""
    for point in POINTS:
        for waits_in in ("_recover", "_commit"):
            a, f = queued()
            opened()
            at, on, there, before, go = (Gate() for _ in range(5))

            def second(says):
                tells(says), says_if_it_waits(there), sees_whats_opened()
                for name in ("put_back", "commit"):
                    def looks(*x, _real=getattr(FS, name), **k):
                        assert not m._game_running(a), "with the game open"
                        return _real(*x, **k)
                    setattr(FS, name, looks)
                if waits_in == "_commit":
                    stops_at(m, "_commit", before, go)
                m.CLOSED_WAIT_S = 0
                p = m.Plugin()
                p._sessions = {a: {}}  # (the watcher has seen it)
                run(p._apply_queued(a, GOAL))
                there.open()  # (once recorded nothing's queued, and it had nothing to wait for)
            def first():
                x = Backend(lambda says: (tells(says), stops_at(*POINTS[point], at, on), writes(a)))
                at.wait()
                return x
            if waits_in == "_commit":  # the other one gets there after it has looked for what was left halfway
                B = Backend(second)
                before.wait()
                A = first()
                go.open()
            else:
                A = first()
                B = Backend(second)
            there.wait()
            opened(a)
            A.kill(), A.end()
            was = f.read_bytes()
            said = B.end()
            eq([[x for x in said if x[0] == "told"], f.read_bytes() == was], [[], True], (point, waits_in, said))
            opened()
            starts_again(a)
            eq(story(a, f), WHOLE, (point, waits_in))
            for g in (at, on, there, before, go):
                g.close()


def shortcut():
    """A shortcut with an Optimize still to be written for the first of its two games. → (id, open(which), {which: its file})"""
    _n[0] += 1
    a = 3190600000 + _n[0]
    names = [f"first{a}", f"second{a}"]
    point, ini = two_programs(a, *names)
    look(a)
    m._set_last(a, gfx_pending=GOAL)
    return a, lambda i: point(names[i]), [ini[n] for n in names]


@test
def another_game_while_it_waits():
    """The shortcut opens another game as one process writes the first one's and the other waits: that one gives up well before its time, so nobody waits for
    it to watch the games. Nothing is the second game's: neither its file, nor a copy, nor that something failed"""
    for ends in ("ends", "is killed"):
        a, opens, (one, two) = shortcut()
        was = two.read_bytes()
        opened()
        at, on, there, gave_up = (Gate() for _ in range(4))

        def second(says):
            tells(says), says_if_it_waits(there), sees_whats_opened()

            async def go():
                p = m.Plugin()
                q = asyncio.create_task(p._apply_queued(a, GOAL))
                await asyncio.to_thread(there_too.wait)
                t = time.monotonic()
                await p._settle_first(a)  # as the watcher does when it's opened
                says("waited", time.monotonic() - t < FS.TURN_WAIT / 2)
                says("handed", m._other_program(a))
                await q
            run(go())
            gave_up.open()
        there_too = Gate()
        A = Backend(lambda says: (tells(says), stops_at(*POINTS["written, not recorded"], at, on), writes(a)))
        at.wait()
        B = Backend(second)
        there.wait()
        opens(1)
        there_too.open()
        gave_up.wait()
        said = B.end()
        eq([x for x in said if x[0] in ("told", "waited", "handed")], [["waited", True], ["handed", True]], f"{ends}: its data stay till the first one ends: {said}")
        if ends == "is killed":
            A.kill()
        else:
            on.open()
        eq(A.end(), [] if ends == "is killed" else [["did", "ok"]], f"{ends}: done, and not told: it'd bear the second one's name")
        look(a)
        eq([two.read_bytes() == was, m._stamps(a), m._op_get(a), bool(m._get_applied(a)), (m._get_last(a) or {}).get("gfx_pending"), m._journal(a).exists()],
           [True, [], {}, False, None, False], f"{ends}: the second one's")
        opens(0)
        look(a)
        starts_again(a)
        now = story(a, one)
        eq([now[k] for k in ("recorded", "pending", "copies", "journal", "attention")], [True, None, [False], [], {}], f"{ends}: the first one's, back ({now})")
        copy = m.BACKUP_DIR / str(a) / m._stamps(a)[0] / "0.bak"
        eq([copy.read_text() == one.read_text(), "Owner=first" in copy.read_text(), two.read_bytes() == was], [False, True, True], ends)
        for g in (at, on, there, gave_up, there_too):
            g.close()


class Stuck:
    """Another process has a game's files and doesn't let go till it's told."""

    def __init__(self, a, point="written, not recorded"):
        self.at, self.on = Gate(), Gate()
        self.it = Backend(lambda says: (tells(says), stops_at(*POINTS[point], self.at, self.on), writes(a)))
        self.at.wait()

    def ends(self) -> list:
        self.on.open()
        said = self.it.end()
        self.at.close(), self.on.close()
        return said


@test
def closed_as_another_game_while_its_files_are_taken():
    """Its data can't change hands yet: the close ends all the same (whoever watches goes on with the rest of the games, once each), and what's queued isn't lost"""
    a, opens, (one, two) = shortcut()
    other = Stuck(a)

    def closes(says):
        tells(says)
        p = m.Plugin()

        async def go():
            p._sessions = {a: {"who": m._tenant(m._who(a)), "t0": time.time(), "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME), "fps": [],
                               "apu_s": 0.0, "apu_n": 0}}
            opens(1)
            await p._on_exit(a)
            says("closed", a in p._sessions, a in getattr(p, "_queue_stuck", ()), m._other_program(a))
        run(go())
    eq(Backend(closes).end(), [["closed", False, True, True]])
    eq(other.ends(), [["did", "ok"]], "done, and not told: it'd bear the second one's name")
    look(a)
    eq([m._op_get(a), m._stamps(a), bool(m._get_applied(a))], [{}, [], False], "the second one's")


@test
def nobody_can_tell_whether_to_wait():
    """No room to note whose the shortcut is, as it waits: what's queued stays so"""
    a, opens, _ = shortcut()
    other = Stuck(a)

    def second(says):
        tells(says)
        FS.TURN_WAIT = 0.2
        real, over = m._other_program, m._wait_is_over

        def no_room(appid):
            raise OSError(28, "No space left on device")

        def asked(appid):
            m._other_program = no_room
            try:
                return over(appid)
            finally:
                m._other_program = real
        m._wait_is_over = asked
        writes(a)
    eq(Backend(second).end(), [["did", "busy"], ["did", "busy"]])
    eq([(m._get_last(a) or {}).get("gfx_pending"), m._op_get(a)], [GOAL, {}])
    eq(other.ends(), [["did", "ok"], ["told", "gfx_applied"]])


@test
def both_see_another_game_at_once():
    """One is about to put the first game's data away as the other sees the change too: each game keeps its own, with no copies yet or with them"""
    for copies in (False, True):
        a, opens, _ = shortcut()
        m._set_last(a, gfx_pending=None, fps_target=41)
        opens(1), look(a)
        m._set_last(a, fps_target=52)
        opens(0), look(a)
        eq(m._get_last(a).get("fps_target"), 41)
        folder = m._journal(a).parent
        if not copies and folder.exists():
            folder.rmdir()
        at, on = Gate(), Gate()
        opens(1)
        A = Backend(lambda says: (stops_at(m.custody, "put_away", at, on), look(a)))
        at.wait()
        Backend(lambda says: run(m.Plugin().get_game(a))).end()  # (it may be told nothing of it for now)
        on.open()
        A.end()
        look(a)
        eq(m._get_last(a).get("fps_target"), 52, (copies, "the second one's"))
        opens(0), look(a)
        eq(m._get_last(a).get("fps_target"), 41, (copies, "the first one's"))
        opens(1), look(a)
        eq(m._get_last(a).get("fps_target"), 52, (copies, "and the second one's again"))
        at.close(), on.close()


def second_ones_too():
    """shortcut(), with both games optimized and measured, and the first one there. → (id, open(which), what's kept of the shortcut now)"""
    a, opens, inis = shortcut()
    for i in (1, 0):
        opens(i), look(a)
        r = run(m.Plugin().apply_graphics(a, GOAL))
        assert r["ok"], r
        log = m._power_logged()
        m.POWER_LOG.write_text(json.dumps({**log, str(a): {GOAL: {"secs": 100 * (i + 1), "wh": 1.0, "at": "2031-01-01"}}}))

    def kept():
        files = [f for d in m._stores()[0].values() for f in d.glob(f"{a}.*")]
        return {f"{f.parent.name}/{f.name}": f.read_text() for f in files}, m._install_note(a)
    return a, opens, kept


def handed_over_by_another(a):
    Backend(lambda says: look(a)).end()


@test
def what_was_seen_of_the_first_game_isnt_noted_on_the_second():
    """The first game is watched here as another process gives the shortcut's data to the second: this one knows it, and notes nothing of what it saw"""
    a, opens, kept = second_ones_too()
    p = m.Plugin()
    p._gfx_start(a)
    assert p._gfx.get(a), "it's watched"
    opens(1)
    handed_over_by_another(a)
    was = kept()
    p._watch_graphics(a)
    eq((kept(), a in p._gfx), (was, False))
    opens(0)
    handed_over_by_another(a)
    p._gfx_start(a)
    assert p._gfx.get(a), "and it's watched again as itself"


@test
def what_the_first_game_drew_isnt_the_seconds():
    """Measured here, and the data given to the second game by another process: each goes on with its own, also as another game's close saves them all"""
    battery = m._battery
    m._battery = lambda: {"status": "Discharging", "power_w": 10, "pct": 50}
    try:
        for saves in (False, True):
            a, opens, _ = second_ones_too()
            p = m.Plugin()
            p._sample_power({a})
            eq(p._power_log[str(a)][GOAL]["secs"], 105)
            opens(1)
            handed_over_by_another(a)
            if saves:
                p._save_power_log()
            else:
                eq(run(p.get_battery(a))["measured"][GOAL]["min"], 3, "the second one's is what's shown")
                p._sample_power({a})
                p._save_power_log()
            eq(m._power_logged()[str(a)][GOAL]["secs"], 200 if saves else 205, saves)
        a, opens, _ = second_ones_too()
        p = m.Plugin()
        p._sample_power({a})
        p._save_power_log()
        for i, secs in ((1, 200), (0, 105), (1, 200)):  # and with nobody else, handed over here
            opens(i)
            run(p.get_game(a))
            p._save_power_log()
            eq(m._power_logged().get(str(a), {}).get(GOAL, {}).get("secs"), secs, "each one's comes back")
    finally:
        m._battery = battery


@test
def already_done_by_the_other():
    """The other process changes hands right as this one is about to: it finds it done, and does nothing"""
    a, opens, _ = shortcut()
    at, on = Gate(), Gate()
    opens(1)

    def late(says):
        stops_at(m, "_change_hands", at, on)
        put, hands = m.custody.put_away, []
        m.custody.put_away = lambda *x: hands.append(1) or put(*x)
        run(m.Plugin().get_game(a))
        says(hands, m._HANDS.get(a, 0))
    A = Backend(late)
    at.wait()
    handed_over_by_another(a)
    on.open()
    eq(A.end(), [[[], 0]])
    opens(0), look(a)
    eq((m._get_last(a) or {}).get("gfx_pending"), GOAL)
    at.close(), on.close()


@test
def told_that_the_game_is_open():
    """Asked for on the panel, and the game is opened as it waits: that's what's said, and nothing is noted"""
    for ask, why in ((lambda p, a: p.apply_graphics(a, GOAL), "err.closeGameToApply"), (lambda p, a: p.restore_last(a), "err.closeGameToRestore")):
        a, f = queued()
        opened()
        other, there = Stuck(a), Gate()

        def second(says):
            says_if_it_waits(there), sees_whats_opened()
            r = run(ask(m.Plugin(), a))
            says(r["ok"], r.get("code"), r["error"])
        B = Backend(second)
        there.wait()
        opened(a)
        eq([B.end(), m._op_get(a)], [[[False, "running", m.tr(why)]], {}])
        eq(other.ends(), [["did", "ok"], ["told", "gfx_applied"]])
        eq(story(a, f), WHOLE)
        opened()
        there.close()


@test
def searching_again_while_its_files_are_taken():
    """An order that needs the data to change hands is refused, not broken"""
    a, opens, _ = shortcut()
    whose, other = m._whose(a), Stuck(a)
    p, real = m.Plugin(), m._unconfirmed
    m._unconfirmed = lambda *x: True
    try:
        r = run(p.order(a, whose, "forget_detection"))
    finally:
        m._unconfirmed = real
    eq([r["done"], r["maybe"]], [False, False], r)
    eq(other.ends()[-1:], [["told", "gfx_applied"]])


@test
def the_turn_is_the_folders_thats_there():
    """Put away with its game while somebody waited, and another in its place: it's the turn of that one"""
    folder = m.BACKUP_DIR / "turns"
    folder.mkdir(parents=True)
    has, let, there, got, end = (Gate() for _ in range(5))

    def holds(says):
        with FS.turn(folder):
            has.open(), let.wait()

    def waits(says):
        says_if_it_waits(there)
        with FS.turn(folder):
            got.open(), end.wait()
    A = Backend(holds)
    has.wait()
    B = Backend(waits)
    there.wait()
    folder.rename(folder.with_name("turns-away"))
    folder.mkdir()
    let.open()
    A.end()
    got.wait()
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raise AssertionError("nobody has it")
    except BlockingIOError:
        pass
    finally:
        os.close(fd)
        end.open()
    B.end()
    with FS.turn(folder):
        pass  # let go as it ended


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
