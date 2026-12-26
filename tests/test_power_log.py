"""What each game was measured to draw (power_log.json) is one file for all of them: whoever reads it as it's being saved, or once a save was cut short,
finds it whole, as it was or as it is. Saved again from half of it, the rest of the games' would be lost.
Made-up games and figures; the save stops between emptying a file and writing it. Plain script:  python3 tests/test_power_log.py"""
import json
import os
import select
import signal
import sys
import threading
from pathlib import Path

from test_installs import look, m, run, two_programs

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


class Saving:
    """Another process of the plugin, that knows the games there were and saves them, stopped halfway"""

    def __init__(self):
        (self.r, w), (go, self.go) = os.pipe(), os.pipe()
        sys.stdout.flush(), sys.stderr.flush()
        self.pid = os.fork()
        if not self.pid:  # never back to this script
            try:
                stops_halfway(lambda: os.write(w, b"x"), lambda: select.select([go], [], [], WAIT))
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
    """A new process reads it for the first time right then, and saves it with its own game"""
    fresh()
    other = Saving()
    try:
        measured(m.Plugin(), 1003)
        now = secs()
    finally:
        other.killed()
    eq((now, secs()), ({"1001": 600, "1002": 900, "1003": 5},) * 2)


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
        run(p.get_game(a))
    finally:
        on.set()
        t.join(WAIT)
        Path.write_text = real
    eq(left(), ["power_log.json"], "nothing set aside as damaged")
    point("primero")
    look(a)
    now = secs()
    eq((now.get(str(a)), now.get("1002")), (100, 900))


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
