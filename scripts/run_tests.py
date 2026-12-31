#!/usr/bin/env python3
"""Every tests/test_*.py once, each in a process of its own, some at a time (two unless told otherwise).

    python3 scripts/run_tests.py [--jobs N] [--tests FOLDER] [--alone FILE,FILE]

First, one by one and with nothing else going, those that check how long something takes (ALONE): another process beside them could make them fail with nothing
wrong. They go first so that nothing the others leave behind is there either. Then all the rest, a new file too.
With SWEETSPOT_FIXTURES, that writes the answers other tests read, it's all one by one, in the shell's order.

What there is to run is found in the folder, as `for f in tests/test_*.py` does: a new file needs nothing here. Each one has a temporary folder of its own as
TMPDIR, so that no two share files; nor the same environment, by which test_session_ids.py tells the processes that are its own.
A file's output is told whole once it ends, below its "== name". One that fails doesn't stop the others, and all that failed are named again at the end.
Ends with 0 only if every file ran once and ended with 0.
"""
import argparse
import collections
import contextlib
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

GRACE = 2  # seconds for what's cut short to end by itself
ALONE = ("test_aiprovider.py", "test_diagnostics.py", "test_history_turn.py", "test_installs.py", "test_last_record.py", "test_queue_replaced.py",
         "test_tune_turns.py", "test_two_backends.py")  # one that isn't there any more is a failure: its new name goes here


class Stopped(BaseException):
    pass


def found(folder: Path) -> list:
    return sorted(folder.glob("test_*.py"))


class Run:
    def __init__(self, phases: list, own: Path):
        """phases: (how many at a time, files), one after the other"""
        self.phases, self.own, self.total = phases, own, sum(len(fs) for _, fs in phases)
        self.lock, self.stopping, self.todo = threading.Lock(), False, queue.SimpleQueue()
        self.started, self.ended, self.going = collections.Counter(), {}, {}

    def say(self, text: str = "", output: Path | None = None) -> None:
        """With the lock: what two files say never comes mixed"""
        sys.stdout.write(text)
        sys.stdout.flush()
        if output:
            raw = output.read_bytes()
            sys.stdout.buffer.write(raw if not raw or raw.endswith(b"\n") else raw + b"\n")
            sys.stdout.buffer.flush()

    def one(self, i: int, f: Path) -> None:
        name, d = f.as_posix(), self.own / str(i)  # (i: its place in the whole run)
        tmp, out, t0 = d / "tmp", d / "output", time.monotonic()
        tmp.mkdir(parents=True)
        with self.lock:
            if self.stopping:
                return
            self.started[name] += 1
            with open(out, "wb") as o:  # a file and not a pipe: a process that's left behind can't keep this waiting
                p = subprocess.Popen([sys.executable, str(f)], stdin=subprocess.DEVNULL, stdout=o, stderr=subprocess.STDOUT,
                                     env={**os.environ, "TMPDIR": str(tmp)}, start_new_session=True)
            self.going[name] = (p, out)
            self.say(f".. {name} begins\n")
        code = p.wait()
        with self.lock:
            if self.stopping:
                return  # (stop() tells it)
            del self.going[name]
            self.ended[name] = code
            how = "ok" if code == 0 else f"FAILED, killed by signal {-code}" if code < 0 else f"FAILED, exit {code}"
            self.say(f"== {name}\n", out)
            self.say(f"-- {name}: {how}, {time.monotonic() - t0:.1f} s ({len(self.ended)}/{self.total})\n")

    def worker(self, broken: list) -> None:
        try:
            while not self.stopping:
                try:
                    i, f = self.todo.get_nowait()
                except queue.Empty:
                    return
                self.one(i, f)
        except Exception as e:  # noqa: BLE001 (told, and it fails)
            broken.append(repr(e))

    def all(self) -> list:
        broken, n = [], 0
        for jobs, files in self.phases:
            for f in files:
                self.todo.put((n, f))
                n += 1
            ts = [threading.Thread(target=self.worker, args=(broken,), daemon=True) for _ in range(jobs)]
            [t.start() for t in ts]
            while any(t.is_alive() for t in ts):  # (short waits: a signal is heard meanwhile)
                [t.join(0.1) for t in ts]
        return broken

    def stop(self) -> None:
        """Only what this run started: each file's own group of processes"""
        with self.lock:
            self.stopping, cut = True, dict(self.going)
        for how, wait in ((signal.SIGTERM, GRACE), (signal.SIGKILL, GRACE)):
            for p, _ in cut.values():
                with contextlib.suppress(ProcessLookupError):  # (the second time too, though it has ended: what it started may not have)
                    os.killpg(p.pid, how)
            until = time.monotonic() + wait
            while any(p.poll() is None for p, _ in cut.values()) and time.monotonic() < until:
                time.sleep(0.05)
        with self.lock:
            for name, (_, out) in cut.items():
                self.say(f"== {name} (CUT SHORT; what it had said)\n", out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--tests", type=Path, default=Path("tests"))
    ap.add_argument("--alone", default=",".join(ALONE), help="those that go one by one, with nothing else going")
    a = ap.parse_args()
    if a.jobs < 1:
        ap.error("--jobs: one at least")
    files, t0 = found(a.tests), time.monotonic()
    if not files:
        print(f"FAIL  no test_*.py in {a.tests}")
        return 1
    alone = [x for x in a.alone.split(",") if x]
    lost = sorted(set(alone) - {f.name for f in files})
    if lost:
        print(f"FAIL  to go alone, and not in {a.tests}: {', '.join(lost)}")
        return 1
    phases = [(1, [f for f in files if f.name in alone]), (a.jobs, [f for f in files if f.name not in alone])]
    if os.environ.get("SWEETSPOT_FIXTURES"):
        phases = [(1, files)]

    def heard(sig, _):
        raise Stopped(signal.Signals(sig).name)
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, heard)
    with tempfile.TemporaryDirectory(prefix="run-tests-", ignore_cleanup_errors=True) as d:
        r = Run(phases, Path(d))
        print(f"{len(files)} files: " + ", then ".join(f"{len(fs)}, {n} at a time" for n, fs in phases if fs), flush=True)
        try:
            broken = r.all()
        except Stopped as e:
            [signal.signal(s, signal.SIG_IGN) for s in (signal.SIGTERM, signal.SIGINT)]
            r.stop()
            print(f"\nFAIL  stopped by {e}: {len(r.ended)}/{len(files)} had ended", flush=True)
            return 1
    names = [f.as_posix() for f in files]
    bad = [f"{n}: " + (f"exit {r.ended[n]}" if r.ended[n] > 0 else f"killed by signal {-r.ended[n]}") for n in names if r.ended.get(n)]
    bad += [f"{n}: ran {r.started[n]} times" for n in names if r.started[n] != 1 or n not in r.ended]
    bad += [f"{f.as_posix()}: not there when this began" for f in found(a.tests) if f not in files]
    bad += [f"this runner: {x}" for x in broken]
    print(f"\n{sum(r.ended.get(n) == 0 for n in names)}/{len(files)} files passed, {time.monotonic() - t0:.0f} s")
    for x in bad:
        print(f"FAIL  {x}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
