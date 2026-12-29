"""What each game was measured to draw (power_log.json) is one file for all of them: whoever reads it as it's being saved, or once a save was cut short,
finds it whole, as it was or as it is. Saved again from half of it, the rest of the games' would be lost.
Made-up games and figures; the save stops between emptying a file and writing it. Plain script:  python3 tests/test_power_log.py"""
import json
import os
import select
import signal
import sys
import threading
import time
from pathlib import Path

from test_installs import ELF, HOME, INI, look, m, put, run, shortcuts, two_programs
from test_two_backends import ALIVE, Backend, Gate, stops_at

TESTS, WAIT = [], 30
OLD = {"1001": {"calidad": {"secs": 600, "wh": 2.0, "at": "2031-01-01"}}, "1002": {"bateria": {"secs": 900, "wh": 1.5, "at": "2031-01-02"}}}
m._battery = lambda: {"status": "Discharging", "power_w": 10, "pct": 50}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def measured(p, appid):
    """One more look at a game that's running, and it's time to save"""
    p._power_dirty = 11
    p._sample_power({appid})


def stops_halfway(there, on):
    """Path.write_text, as it is (the file emptied, and then written), stopping in between the first time it's the log's"""
    real, been = Path.write_text, []

    def write_text(self, data, *x, **k):
        if been or not self.name.startswith("power_log.json"):
            return real(self, data, *x, **k)
        been.append(1)
        with open(self, "w") as f:
            there()
            on()
            return f.write(data)
    Path.write_text = write_text
    return real


def stops_ready(there, on):
    """As stops_halfway, with what's to be written ready and nothing touched yet"""
    real, been = Path.write_text, []

    def write_text(self, data, *x, **k):
        if not been and self.name.startswith("power_log.json"):
            been.append(1)
            there()
            on()
        return real(self, data, *x, **k)
    Path.write_text = write_text
    return real


class Saving:
    """Another process of the plugin, that knows the games there were and saves them, stopped halfway (or ready to write)"""

    def __init__(self, stops=stops_halfway):
        (self.r, w), (go, self.go) = os.pipe(), os.pipe()
        sys.stdout.flush(), sys.stderr.flush()
        self.pid = os.fork()
        if not self.pid:  # never back to this script
            try:
                stops(lambda: os.write(w, b"x"), lambda: select.select([go], [], [], WAIT))
                measured(m.Plugin(), 1001)
            finally:
                os._exit(0)
        os.close(w), os.close(go)
        try:
            assert select.select([self.r], [], [], WAIT)[0] and os.read(self.r, 1), "it didn't get to save"
        except BaseException:
            self.killed()
            raise

    def _gone(self):
        os.waitpid(self.pid, 0)
        os.close(self.r), os.close(self.go)

    def ends(self):
        os.write(self.go, b"x")
        self._gone()

    def killed(self):
        os.kill(self.pid, signal.SIGKILL)
        self._gone()


def secs() -> dict:
    return {a: sum(e["secs"] for e in by.values()) for a, by in json.loads(m.POWER_LOG.read_text()).items()}


def left() -> list:
    return sorted(f.name for f in m.POWER_LOG.parent.glob("power_log.json*") if ".tmp" not in f.name)


def fresh():
    m.POWER_LOG.parent.mkdir(parents=True, exist_ok=True)
    m.POWER_LOG.write_text(json.dumps(OLD))


@test
def read_as_another_process_saves_it():
    """A new process is to read it for the first time right then, and save it with its own game: neither, while the other one is at it, and both afterwards"""
    fresh()
    other = Saving()
    try:
        p = m.Plugin()
        measured(p, 1003)
        eq(secs(), {"1001": 600, "1002": 900})
    finally:
        other.killed()
    measured(p, 1003)
    eq(secs(), {"1001": 600, "1002": 900, "1003": 5})


@test
def saved_by_both_at_once():
    """Whoever ends last is who's kept, whole: never one's figures over the other's"""
    fresh()
    other = Saving()
    try:
        p = m.Plugin()
        for a in range(1003, 1009):  # (longer than the other's)
            measured(p, a)
    finally:
        other.ends()
    eq({k: v for k, v in secs().items() if k in OLD}, {"1001": 605, "1002": 900})


@test
def the_mean_is_the_whole_consoles():
    """What the panel works its hours out from: the battery's own draw, all sessions of a priority together, and nothing else in its place"""
    fresh()
    p, real, apu = m.Plugin(), m._battery, m._apu_watts
    say = lambda **k: setattr(m, "_battery", lambda: {"status": "Discharging", "power_w": 10, "pct": 50, "full_wh": 80.0, "now_wh": 40.0, **k})  # noqa: E731
    try:
        m._apu_watts = lambda: 99.0
        for w in (10, 20):
            say(power_w=w)
            for _ in range(12):
                measured(p, 1003)
        for k in ({"status": "Charging"}, {"status": "Full"}, {"status": "Unknown"}, {"power_w": None}, {"power_w": 0}):
            say(**k)
            measured(p, 1003)
        say(power_w=None)
        b = run(p.get_battery(1003))
        eq([b["measured"], b["full_wh"]], [{"sin_perfil": {"w": 15.0, "min": 2}}, 80.0])
        for _ in range(3):
            measured(p, 1004)
        eq(run(p.get_battery(1004))["measured"], {}, "the APU was read, and the battery's draw wasn't: there's no mean")
    finally:
        m._battery, m._apu_watts = real, apu


@test
def its_minutes_are_rounded():
    """The panel shows its hours from 5 of these (src/battery.ts): about five minutes, not five whole ones"""
    fresh()
    for s, says in ((265, 4), (275, 5), (295, 5), (300, 5), (325, 5), (335, 6)):
        m.POWER_LOG.write_text(json.dumps({"1002": {"bateria": {"secs": s, "wh": s / 360, "at": "2031-01-02"}}}))
        eq(run(m.Plugin().get_battery(1002))["measured"], {"bateria": {"w": 10.0, "min": says}}, s)


@test
def cut_short_and_started_again():
    fresh()
    Saving().killed()
    eq(run(m.Plugin().get_battery(1002))["measured"], {"bateria": {"w": 6.0, "min": 15}})
    measured(m.Plugin(), 1003)
    eq(secs(), {"1001": 600, "1002": 900, "1003": 5})


@test
def no_room_to_save_it():
    fresh()
    real = Path.write_text

    def full(self, data, *x, **k):
        if self.name.startswith("power_log.json"):
            open(self, "w").close()
            raise OSError(28, "No space left on device")
        return real(self, data, *x, **k)
    p = m.Plugin()
    Path.write_text = full
    try:
        measured(p, 1001)
    except OSError:
        pass  # (whoever watches goes on)
    finally:
        Path.write_text = real
    eq(secs(), {"1001": 600, "1002": 900})
    measured(p, 1001)
    eq(secs(), {"1001": 610, "1002": 900}, "and nothing measured meanwhile is lost")


@test
def a_shortcut_changes_hands_as_its_saved():
    """One process by itself: the watcher's thread saves it as the shortcut's data are put away. It isn't taken for a damaged file, and each game keeps its own"""
    a = 3190700001
    point, _ = two_programs(a, "primero", "segundo")
    look(a)
    m._set_last(a, preset="calidad")
    fresh()
    m.POWER_LOG.write_text(json.dumps({**OLD, str(a): {"calidad": {"secs": 100, "wh": 1.0, "at": "2031-01-03"}}}))
    p, there, on = m.Plugin(), threading.Event(), threading.Event()
    real = stops_halfway(there.set, lambda: on.wait(WAIT))
    t = threading.Thread(target=measured, args=(p, 1001), daemon=True)
    t.start()
    try:
        assert there.wait(WAIT)
        point("segundo")
        run(p.get_game(a))  # (it doesn't wait for a save that's held up)
    finally:
        on.set()
        t.join(WAIT)
        Path.write_text = real
    eq(left(), ["power_log.json"], "nothing set aside as damaged")
    point("primero")
    look(a)
    now = secs()
    eq((now.get(str(a)), now.get("1002")), (100, 900))


_n = [0]


def two_measured():
    """A shortcut whose first game, the one there, drew 100 s, and the second one 200 s. → (id, open(which))"""
    _n[0] += 1
    a = 3190710000 + _n[0]
    names = [f"one{a}", f"other{a}"]
    point, _ = two_programs(a, *names)
    look(a)
    fresh()
    for i, s in ((0, 100), (1, 200), (0, None)):
        point(names[i])
        look(a)
        if s:
            m._set_last(a, preset="calidad")
            m.POWER_LOG.write_text(json.dumps({**json.loads(m.POWER_LOG.read_text()), str(a): {"calidad": {"secs": s, "wh": 1.0, "at": "2031-01-03"}}}))
    eq(secs()[str(a)], 100)
    return a, lambda i: point(names[i])


def each_its_own(a, opens, first=100, msg=""):
    """As the plugin starts again: what's shown and saved of the second game, of the first one back, and of the rest"""
    look(a)  # (if it couldn't change hands before, now it does)
    shown = run(m.Plugin().get_battery(a))["measured"]["calidad"]
    eq((secs()[str(a)], shown["min"]), (200, 3), f"{msg}: the second one's")
    opens(0)
    look(a)
    eq((secs()[str(a)], secs()["1002"]), (first, 900), f"{msg}: the first one's, and another game's")
    opens(1)
    look(a)
    eq(secs()[str(a)], 200, f"{msg}: and the second one's again")


@test
def another_game_as_its_being_saved():
    """The watcher's thread has it ready, with the first game's, as the shortcut's data are asked to change hands: it's done once that's over"""
    a, opens = two_measured()
    p, there, on = m.Plugin(), threading.Event(), threading.Event()
    real = stops_ready(there.set, lambda: on.wait(WAIT))
    saver = threading.Thread(target=measured, args=(p, 1001), daemon=True)
    hands = threading.Thread(target=lambda: run(p.get_game(a)), daemon=True)
    saver.start()
    try:
        assert there.wait(WAIT)
        opens(1)
        hands.start()
        hands.join(0.3)
    finally:
        on.set()
        saver.join(WAIT), hands.join(WAIT)
        Path.write_text = real
    assert not saver.is_alive() and not hands.is_alive()
    each_its_own(a, opens)


@test
def another_game_just_before_its_saved():
    """Its data have just changed hands and this process hasn't dropped what it had in memory yet"""
    a, opens = two_measured()
    p, there, on = m.Plugin(), threading.Event(), threading.Event()
    measured(p, 1001)
    real = m._change_hands

    def change(*x, **k):
        out = real(*x, **k)
        there.set()
        on.wait(WAIT)
        return out
    m._change_hands = change
    opens(1)
    hands = threading.Thread(target=lambda: run(p.get_game(a)), daemon=True)
    saver = threading.Thread(target=measured, args=(p, 1001), daemon=True)
    hands.start()
    try:
        assert there.wait(WAIT)
        saver.start()
        saver.join(0.3)
    finally:
        on.set()
        hands.join(WAIT), saver.join(WAIT)
        m._change_hands = real
    each_its_own(a, opens)


@test
def another_game_seen_by_another_process():
    """The one that saves has it ready, or was killed so, as another one is to change hands: it's done once that's over"""
    for ends in (True, False):
        a, opens = two_measured()
        other = Saving(stops_ready)
        try:
            opens(1)
            run(m.Plugin().get_game(a))
            eq(m._other_program(a), True, "not yet")
        finally:
            other.ends() if ends else other.killed()
        each_its_own(a, opens, msg=ends)


@test
def handed_over_before_the_next_save():
    """No crossing at all: handed over by this process, or by another, and then saved by this one"""
    for mine in (True, False):
        a, opens = two_measured()
        p = m.Plugin()
        measured(p, 1001)
        opens(1)
        run((p if mine else m.Plugin()).get_game(a))
        measured(p, 1001)
        each_its_own(a, opens, msg=mine)


@test
def measured_as_it_changed():
    """The look at the battery was of the first game, and by the time it's noted its data are the second one's: it's nobody's"""
    a, opens = two_measured()
    p, real = m.Plugin(), m._battery
    measured(p, 1001)

    def battery():
        m._battery = real
        opens(1)
        run(p.get_game(a))
        return real()
    m._battery = battery
    try:
        measured(p, a)
    finally:
        m._battery = real
    measured(p, 1001)
    each_its_own(a, opens)


@test
def the_change_was_cut_short():
    """The first game's data are put away and there's no room to bring the second's back, or none has been put away yet; it's saved, and then the change ends"""
    for step in ("put_away", "bring_back"):
        for known in (True, False):
            a, opens = two_measured()
            if not known:  # the second one had never been measured
                opens(1), look(a)
                m.POWER_LOG.write_text(json.dumps({k: v for k, v in json.loads(m.POWER_LOG.read_text()).items() if k != str(a)}))
                opens(0), look(a)
            p, real = m.Plugin(), getattr(m.custody, step)
            measured(p, 1001)

            def no_room(*x):
                raise OSError(28, "No space left on device")
            setattr(m.custody, step, no_room)
            opens(1)
            try:
                run(p.get_game(a))
                measured(p, 1001)
            finally:
                setattr(m.custody, step, real)
            run(p.get_game(a))
            measured(p, 1001)
            look(a)
            eq(secs().get(str(a)), 200 if known else None, (step, known, "the second one's"))
            opens(0), look(a)
            eq((secs()[str(a)], secs()["1002"]), (100, 900), (step, known, "the first one's"))


@test
def its_folder_cant_be_locked():
    """What's measured isn't saved, and that's all: whoever watches the games goes on"""
    fresh()
    p, real = m.Plugin(), m._power_log_turn

    def cant(wait):
        raise OSError(95, "Operation not supported")
    m._power_log_turn = cant
    try:
        measured(p, 1001)
        eq(getattr(p, "_power_log", None), None)
        m._power_log_turn = real
        measured(p, 1001)
        m._power_log_turn = cant
        measured(p, 1001)
        eq((secs()["1001"], p._power_dirty), (605, 1))
    finally:
        m._power_log_turn = real
    measured(p, 1001)
    eq(secs(), {"1001": 615, "1002": 900}, "nothing of what was measured since is lost")


class Unread:
    """Reading the log (or another file) fails n times (error: raised; or what's read instead of it), and then it's read as ever. skip: after so many that don't"""

    def __init__(self, n, fails=None, file=None, skip=0):
        self.n, self.fails, self.file, self.skip = n, fails or OSError(5, "Input/output error"), file or m.POWER_LOG, skip

    def __enter__(self):
        self.real, me = Path.read_text, self

        def read_text(path, *x, **k):
            if path == me.file and me.skip:
                me.skip -= 1
            elif path == me.file and me.n:
                me.n -= 1
                if isinstance(me.fails, str):
                    return me.fails
                raise me.fails
            return me.real(path, *x, **k)
        Path.read_text = read_text
        return self

    def __exit__(self, *x):
        Path.read_text = self.real


@test
def it_cant_be_read_for_a_moment():
    """That isn't an empty one: nothing's saved over the rest of the games', and it's measured once it's been read. However many looks it takes, whoever watches goes on"""
    for fails in (OSError(5, "Input/output error"), PermissionError(13, "Permission denied"), "", '{"1001": {"cali', "[]"):
        for n in (1, 3):
            fresh()
            p, had = m.Plugin(), m.POWER_LOG.read_bytes()
            with Unread(n, fails) as u:
                if isinstance(fails, str):  # (being written by an earlier version's process, a bit more each time)
                    for i in range(n):
                        os.utime(m.POWER_LOG, ns=(i, i))
                        measured(p, 1003)
                else:
                    for _ in range(n):
                        measured(p, 1003)
                eq((u.n, getattr(p, "_power_log", None), m.POWER_LOG.read_bytes() == had), (0, None, True), (fails, n))
                measured(p, 1003)
                eq((secs(), left()), ({"1001": 600, "1002": 900, "1003": 5}, ["power_log.json"]), (fails, n))
                measured(p, 1003)
            eq(secs(), {"1001": 600, "1002": 900, "1003": 10}, (fails, n))


def a_while_later():
    """Since it was first seen damaged"""
    for f, (which, at) in list(m._BAD.items()):
        m._BAD[f] = which, at - m.BAD_S


def drops_damaged() -> list:
    """What was set aside, taken away. → what it held"""
    out = []
    for f in left():
        if "damaged" in f:
            out.append((m.POWER_LOG.parent / f).read_text())
            (m.POWER_LOG.parent / f).unlink()
    return out


@test
def half_written_as_a_shortcut_changes():
    """An earlier version's process is writing it, just then: the data don't change hands yet, and nothing's set aside. If it stays so, it's a damaged one, and they do"""
    a, opens = two_measured()
    whole, p = m.POWER_LOG.read_text(), m.Plugin()
    opens(1)
    m.POWER_LOG.write_text(whole[:40])
    for _ in range(2):
        run(p.get_game(a))
        eq((m._other_program(a), left(), m.POWER_LOG.read_text()), (True, ["power_log.json"], whole[:40]))
    m.POWER_LOG.write_text(whole)
    each_its_own(a, opens)
    opens(0)
    m.POWER_LOG.write_text(whole[:40])
    run(p.get_game(a))
    a_while_later()
    run(p.get_game(a))
    eq((m._other_program(a), drops_damaged()), (False, [whole[:40]]))


@test
def nobody_can_tell_if_its_there():
    """What a shortcut's change goes by to say that a file isn't there is that it isn't: any other error, and the change is left for later, with every game's data where they were"""
    a, opens = two_measured()
    real, on = os.stat, [0]

    def stat(path, *x, **k):
        if on[0] and str(path).endswith("power_log.json"):
            raise OSError(5, "Input/output error")
        return real(path, *x, **k)
    p = m.Plugin()
    opens(1)
    os.stat, on[0] = stat, 1
    try:
        run(p.get_game(a))
    finally:
        os.stat = real
    now = secs()
    eq((now["1001"], now["1002"], left()), (600, 900, ["power_log.json"]))
    each_its_own(a, opens)


@test
def a_folder_that_cant_be_read_as_it_changes():
    """Of the first game's copies and edits, or of the second's in its box: whichever fails once, the change is left for later. Nothing of the first's is left under the second's name, nor is the second's left in its box"""
    seen = 0
    for nth in range(1, 40):
        a, opens = two_measured()
        copy = m.BACKUP_DIR / str(a) / "20310101-000000-00"
        edits = lambda: json.loads(f.read_text()) if (f := m.OVERRIDES_DIR / f"{a}.json").exists() else None  # noqa: E731
        for i in (1, 0):
            opens(i), look(a)
            m.OVERRIDES_DIR.mkdir(parents=True, exist_ok=True)
            (m.OVERRIDES_DIR / f"{a}.json").write_text(json.dumps({"calidad": {"whose": i}}))
        copy.mkdir(parents=True)
        (copy / "manifest.json").write_text("{}")
        real_stat, real_scan, n = os.stat, os.scandir, [0]

        def fails(path):
            if isinstance(path, (str, os.PathLike)) and (str(m.OTHER_PROGRAMS) in str(path) or str(path) in (str(m.BACKUP_DIR / str(a)), str(m.OVERRIDES_DIR), str(m.OVERRIDES_DIR / f"{a}.json"))):
                n[0] += 1
                return n[0] == nth
            return False

        def stat(path, *x, **k):
            if fails(path):
                raise OSError(5, "Input/output error")
            return real_stat(path, *x, **k)

        def scan(path="."):
            if fails(path):
                raise OSError(5, "Input/output error")
            return real_scan(path)
        opens(1)
        os.stat, os.scandir = stat, scan
        try:
            run(m.Plugin().get_game(a))
        finally:
            os.stat, os.scandir = real_stat, real_scan
        seen += n[0] >= nth
        look(a)
        eq((copy.exists(), edits()), (False, {"calidad": {"whose": 1}}), (nth, "the second one's"))
        opens(0), look(a)
        eq((copy.exists(), edits()), (True, {"calidad": {"whose": 0}}), (nth, "the first one's"))
        if n[0] < nth:
            break
    assert seen > 5, seen


@test
def damaged_for_good_while_one_is_unread():
    """The second game's figure is still to be read, and the file is damaged since: a while later it's set aside, and what was measured of the rest is saved"""
    a, opens = two_measured()
    p, real = m.Plugin(), m._change_hands
    measured(p, 1001)
    opens(1)
    unread = Unread(1)

    def change(*x, **k):
        out = real(*x, **k)
        unread.__enter__()
        return out
    m._change_hands = change
    try:
        run(p.get_game(a))
    finally:
        m._change_hands = real
        unread.__exit__()
    eq(p._power_unread, {str(a)})
    m.POWER_LOG.write_text('{"1001"')
    lines, real_log = [], m.decky.logger.error
    m.decky.logger.error = lambda x, *y: lines.append(str(x))
    try:
        for _ in range(20):
            measured(p, 1001)
            p._sample_power({a})
    finally:
        m.decky.logger.error = real_log
    eq((m.POWER_LOG.read_text(), len([x for x in lines if "Measured power" in x])), ('{"1001"', 2), "told once each: not read, and not saved")
    a_while_later()
    measured(p, 1001)
    eq((secs(), drops_damaged(), p._power_unread), ({"1001": 710, "1002": 900}, ['{"1001"'], set()))


@test
def whose_they_are_cant_be_read_as_its_loaded():
    """The log is read as whose the shortcut's data are can't be: it isn't kept in memory as nobody's, that was then taken for whoever comes next. With nothing failing, the same"""
    for fails in (0, 1, 3):
        for by_another in (False, True):
            a, opens = two_measured()
            p, had = m.Plugin(), m.POWER_LOG.read_bytes()
            with Unread(fails, file=m.INSTALLS):
                for _ in range(max(fails, 1)):
                    p._load_power_log()
                    eq(getattr(p, "_power_log", None) is None, bool(fails), "all of it or none")
            if fails == 1:
                p._load_power_log()
                eq((p._power_log[str(a)]["calidad"]["secs"], p._stood[a] != ""), (100, True))
            opens(1)
            Backend(lambda says: look(a)).end() if by_another else look(a)
            eq(secs()[str(a)], 200)
            measured(p, 1001)
            eq((secs()[str(a)], secs()["1001"], secs()["1002"]), (200, 605, 900), (fails, by_another))
            each_its_own(a, opens, msg=(fails, by_another))


@test
def whose_they_are_fails_at_any_look():
    """Each of the times it's asked for, once: as it's measured, saved, shown and handed over, by this process and by another. Each game's stays its own, and nothing's raised to who watches"""
    failed = 0
    for by_another in (False, True):
        for skip in range(60):
            a, opens = two_measured()
            p = m.Plugin()
            measured(p, 1001)
            with Unread(1, file=m.INSTALLS, skip=skip) as u:
                measured(p, a)
                opens(1)
                run((m.Plugin() if by_another else p).get_game(a))
                measured(p, 1001)
                run(p.get_battery(a))
                p._save_power_log()
            failed += not u.n
            look(a)
            measured(p, 1001)
            now = secs()
            assert (now[str(a)], now["1002"]) == (200, 900) and now["1001"] >= 610, (by_another, skip, now)
            eq(run(p.get_battery(a))["measured"]["calidad"]["min"], 3, (by_another, skip))
            opens(0), look(a)
            assert secs()[str(a)] in (100, 105), (by_another, skip, secs())
            opens(1), look(a)
            eq(secs()[str(a)], 200, (by_another, skip))
            if u.n:
                break
    assert failed > 20, failed


@test
def one_nobody_had_seen_in_the_same_folder():
    """The second program is next to the first, and was never opened from the shortcut: with whose the data are unread once, at any of the looks, it isn't noted as their owner"""
    failed = 0
    for fails in (OSError(5, "Input/output error"), '{"3190'):
        for n in (1, 4):
            for skip in range(40):
                _n[0] += 1
                a, d = 3190730000 + _n[0], HOME / f"Juegos/juntos{_n[0]}"
                for x in ("one", "two"):
                    put(d / f"{x}.x86_64", ELF)
                put(d / "settings.ini", INI)

                def opens(x, a=a, d=d):
                    shortcuts([(a, "Atajo", d / f"{x}.x86_64")])
                fresh()
                opens("one"), look(a)
                run(m.Plugin().set_override(a, "calidad", "Video/ShadowQuality", "Low"))
                log = json.loads(m.POWER_LOG.read_text())
                m.POWER_LOG.write_text(json.dumps({**log, str(a): {"calidad": {"secs": 100, "wh": 1.0, "at": "2031-01-03"}}}))
                p = m.Plugin()
                measured(p, 1001)
                opens("two")
                with Unread(n, fails, m.INSTALLS, skip) as u:
                    run(p.get_game(a))
                    measured(p, 1001)
                failed += u.n < n
                run(p.get_game(a))
                measured(p, 1001)
                look(a)
                eq((secs().get(str(a)), m._load_overrides(a), secs()["1002"]), (None, {}, 900), (fails, n, skip, "the second one has nothing"))
                opens("one"), look(a)
                eq((secs()[str(a)], m._load_overrides(a)), (100, {"calidad": {"Video/ShadowQuality": "Low"}}), (fails, n, skip, "it's all of the first"))
                if u.n == n:
                    break
    assert failed > 20, failed


@test
def closed_with_whose_it_is_unread():
    """At any of the looks of a close: it ends, whoever watches goes on, and nothing of one is the other's"""
    failed = 0
    for changes in (False, True):
        for skip in range(80):
            a, opens = two_measured()
            p = m.Plugin()
            measured(p, a)
            p._sessions = {a: {"who": m._tenant(m._who(a)), "t0": time.time(), "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME), "fps": [], "apu_s": 0.0, "apu_n": 0}}
            if changes:
                opens(1)
            with Unread(1, file=m.INSTALLS, skip=skip) as u:
                run(p._on_exit(a))
            failed += not u.n
            eq(a in p._sessions, False, (changes, skip))
            opens(1), look(a)
            measured(p, 1001)
            eq((secs()[str(a)], secs()["1002"]), (200, 900), (changes, skip))
            opens(0), look(a)
            eq(secs()[str(a)] in (100, 105), True, (changes, skip, secs()))
            if u.n:
                break
    assert failed > 10, failed


@test
def a_write_cut_short_isnt_given_up():
    """A shortcut's settings are left halfway, and whose they are can't be read as that's to be undone, at any of the looks: it's left as it is, and undone the next time"""
    failed = 0
    for fails in (OSError(5, "Input/output error"), '{"3190'):
        for n in (1, 3):
            for skip in range(30):
                _n[0] += 1
                a = 3190750000 + _n[0]
                point, ini = two_programs(a, f"medias{a}", f"otro{a}")
                look(a)
                f = ini[f"medias{a}"]
                was, at, on = f.read_bytes(), Gate(), Gate()
                A = Backend(lambda says: (stops_at(m.filesafe, "recorded", at, on), run(m.Plugin().apply_graphics(a, "calidad"))))
                at.wait()
                A.kill(), A.end()
                assert f.read_bytes() != was and m._journal(a).exists()
                half = f.read_bytes()
                with Unread(n, fails, m.INSTALLS, skip) as u:
                    try:
                        m._recover(a)
                        out = "done"
                    except m.filesafe.Failed as e:
                        out = e.code
                failed += u.n < n
                if out == "busy":
                    eq((f.read_bytes() == half, m._journal(a).exists()), (True, True), (fails, n, skip, "as it was"))
                    m._recover(a)
                eq((f.read_bytes() == was, m._journal(a).exists(), [x.name for x in m._journal(a).parent.glob("journal*")]), (True, False, []), (fails, n, skip, out))
                at.close(), on.close()
                if u.n == n:
                    break
    assert failed > 6, failed


@test
def the_notes_are_damaged():
    """installs.json makes no sense for good: for a while nothing is gone by it, and then it's set aside whole, and it's measured and noted again"""
    a, _ = two_measured()
    m.INSTALLS.write_text('{"3190')
    p = m.Plugin()
    measured(p, 1001)
    run(p.get_game(a))
    eq((getattr(p, "_power_log", None), m.INSTALLS.read_text()), (None, '{"3190'))
    a_while_later()
    measured(p, 1001)
    aside = list(m.INSTALLS.parent.glob("installs.json.damaged-*"))
    eq((secs()["1001"], secs()["1002"], [f.read_text() for f in aside]), (605, 900, ['{"3190']))
    aside[0].unlink()
    look(a)
    assert m._standing(a), "it's noted again"


@test
def its_file_is_watched_all_the_same():
    """Whose it is can't be read as a game opens: its settings file begins to be watched at the next look"""
    a, _ = two_measured()
    assert run(m.Plugin().apply_graphics(a, "calidad"))["ok"]
    p = m.Plugin()
    with Unread(2, file=m.INSTALLS):
        p._gfx_start(a)
        eq(a in p._gfx, False)
        p._watch_graphics(a)
    p._watch_graphics(a)
    p._watch_graphics(a)
    eq((a in p._gfx, p._gfx_due), (True, set()))


@test
def nobodys_isnt_whoevers_next():
    """Known to be nobody's yet, and of a game by the next look: it may have been another's in between, so what's in memory isn't gone by; what's in the file is"""
    a, opens = two_measured()
    p = m.Plugin()
    measured(p, 1001)
    p._stood[a] = ""  # (as it was before it was known)
    opens(1), look(a)
    measured(p, 1001)
    each_its_own(a, opens)


@test
def nobody_elses_note_is_written_over():
    """What's noted of a shortcut when the notes can't be read: it isn't, and the others' stay"""
    a, _ = two_measured()
    had = m.INSTALLS.read_bytes()
    with Unread(1, file=m.INSTALLS):
        try:
            m._install_note(a + 5000, native=True)
            raise AssertionError("it was hushed")
        except OSError:
            pass
    eq(m.INSTALLS.read_bytes(), had)


@test
def there_was_none():
    fresh()
    m.POWER_LOG.unlink()
    p = m.Plugin()
    measured(p, 1003)
    eq(secs(), {"1003": 5}, "it's the first one")


@test
def a_damaged_one():
    """The same nonsense a while later: it's kept whole aside, and another one is begun. One game's that isn't as it's written: it stays, it isn't measured, and the rest are"""
    fresh()
    m.POWER_LOG.write_text('{"1001": {"calidad"')
    p = m.Plugin()
    measured(p, 1003)
    measured(p, 1003)
    eq((m.POWER_LOG.read_text(), left()), ('{"1001": {"calidad"', ["power_log.json"]))
    a_while_later()
    measured(p, 1003)
    aside = [f for f in left() if "damaged" in f]
    eq((secs(), [(m.POWER_LOG.parent / f).read_text() for f in aside]), ({"1003": 5}, ['{"1001": {"calidad"']))
    (m.POWER_LOG.parent / aside[0]).unlink()
    for odd in ("x", {"sin_perfil": 3}, {"sin_perfil": {"secs": "x"}}):
        m.POWER_LOG.write_text(json.dumps({**OLD, "1003": odd}))
        p = m.Plugin()
        measured(p, 1003)
        eq(run(p.get_battery(1003))["measured"], {}, odd)
        measured(p, 1001)
        now = json.loads(m.POWER_LOG.read_text())
        eq((now["1003"], sum(e["secs"] for e in now["1001"].values()), now["1002"]), (odd, 605, OLD["1002"]), odd)


@test
def the_second_ones_cant_be_read_as_it_changes():
    """The data have just changed hands, and the second game's figure can't be read: it isn't taken for none, nor saved as such with another game's; nor is it measured till it is"""
    for mine in (True, False):
        a, opens = two_measured()
        p, real = m.Plugin(), m._change_hands
        measured(p, 1001)
        opens(1)
        unread = Unread(3)

        def change(*x, **k):
            out = real(*x, **k)
            unread.__enter__()
            return out
        try:
            if mine:
                m._change_hands = change
                run(p.get_game(a))
            else:
                run(m.Plugin().get_game(a))
                unread.__enter__()
                p._still_theirs(a)
            m._change_hands = real
            eq((unread.n, str(a) in p._power_log), (2, False), mine)
            had = m.POWER_LOG.read_bytes()
            p._save_power_log()
            p._sample_power({a})
            eq((unread.n, m.POWER_LOG.read_bytes() == had, str(a) in p._power_log, p._power_dirty), (0, True, False, 1), mine)
            measured(p, 1001)
        finally:
            m._change_hands = real
            if hasattr(unread, "real"):
                unread.__exit__()
        eq(secs()["1001"], 610, "and nothing of the rest was lost")
        each_its_own(a, opens, msg=mine)


@test
def it_cant_be_read_with_a_change_cut_short():
    """What the file has for a shortcut whose change isn't ended can't be read: nothing's saved, neither the first one's in its place nor nothing at all"""
    a, opens = two_measured()
    p, real = m.Plugin(), m.custody.bring_back
    measured(p, 1001)

    def no_room(*x):
        raise OSError(28, "No space left on device")
    m.custody.bring_back = no_room
    opens(1)
    try:
        run(p.get_game(a))
        had = m.POWER_LOG.read_bytes()
        with Unread(1) as u:
            measured(p, 1001)
            eq((u.n, m.POWER_LOG.read_bytes() == had, p._power_dirty), (0, True, 1))
            measured(p, 1001)
        eq((secs()["1001"], str(a) in secs()), (615, False))
    finally:
        m.custody.bring_back = real
    each_its_own(a, opens)


@test
def another_process_that_doesnt_let_go():
    """It isn't waited for: it's saved the next time, with all that was measured, and a game's close saves it too"""
    fresh()
    p, other = m.Plugin(), None
    measured(p, 1001)
    try:
        other = Saving(stops_ready)
        measured(p, 1002)
        eq((secs(), p._power_dirty), ({"1001": 605, "1002": 900}, 1))
    finally:
        other.killed()
    p._save_power_log()
    eq(secs(), {"1001": 605, "1002": 905})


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
            for x in list(ALIVE):
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
