"""scripts/run_tests.py, over made-up test files: all of them once each, their failures told, and what they say in one piece.
Usage: python3 tests/test_run_tests.py"""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RUNNER, TESTS = REPO / "scripts/run_tests.py", []
NOTE = "import os, sys, time, pathlib\npathlib.Path('ran').open('a').write(pathlib.Path(__file__).name + '\\n')\n"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


class Made:
    """A folder with tests/ in it, and what they left"""

    def __init__(self, d: str, **files):
        self.d, self.env = Path(d), {}
        (self.d / "tests").mkdir()
        (self.d / "tmp").mkdir()
        for n, body in files.items():
            self.add(n, body)

    def add(self, name, body):
        (self.d / "tests" / f"{name}.py").write_text(NOTE + body + "\n")

    def begin(self, *args):
        args = args if "--alone" in args else (*args, "--alone", "")
        return subprocess.Popen([sys.executable, str(RUNNER), *args], cwd=self.d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env={**{k: v for k, v in os.environ.items() if k != "SWEETSPOT_FIXTURES"}, "TMPDIR": str(self.d / "tmp"), **self.env})

    def run(self, *args):
        p = self.begin(*args)
        out, _ = p.communicate(timeout=60)
        eq(list((self.d / "tmp").iterdir()), [], "nothing's left behind")
        return p.returncode, out

    def ran(self):
        return sorted((self.d / "ran").read_text().split()) if (self.d / "ran").exists() else []


def made(**files):
    d = tempfile.TemporaryDirectory(prefix="sweetspot-runner-")
    m = Made(d.name, **files)
    m.keep = d
    return m


@test
def every_file_once_however_many_at_a_time():
    for jobs in ("1", "2", "3", "20"):
        m = made(**{f"test_{i:02}": f"print('said by {i:02}')" for i in range(12)}, helper="raise SystemExit(9)")
        code, out = m.run("--jobs", jobs)
        eq((code, m.ran()), (0, [f"test_{i:02}.py" for i in range(12)]), jobs)
        assert "12/12 files passed" in out, out


@test
def it_finds_what_the_shell_does():
    m = made(test_b="", test_a="", other="", testing="", test="")
    m.add("test_new", "")
    (m.d / "tests/sub").mkdir()
    (m.d / "tests/sub/test_deep.py").write_text(NOTE)
    shell = subprocess.run(["sh", "-c", "ls tests/test_*.py"], cwd=m.d, capture_output=True, text=True).stdout.split()
    eq((m.run()[0], ["tests/" + x for x in m.ran()]), (0, shell))
    sys.path.insert(0, str(RUNNER.parent))
    import run_tests
    real = subprocess.run(["sh", "-c", "ls tests/test_*.py"], cwd=REPO, capture_output=True, text=True).stdout.split()
    eq(sorted(f.relative_to(REPO).as_posix() for f in run_tests.found(REPO / "tests")), sorted(real), "this repository's")


@test
def one_that_fails_is_told_and_the_others_run():
    m = made(test_a="print('fine')", test_b="print('about to'); sys.exit(3)", test_c="raise ValueError('made up')", test_d="this isn't python",
             test_e="import signal\nprint('last words', flush=True)\nos.kill(os.getpid(), signal.SIGKILL)", test_f="print('also fine')")
    code, out = m.run()
    end = out[out.index("files passed"):]
    eq((code, "2/6 files passed" in out), (1, True), out)
    eq(re.findall(r"FAIL  tests/(test_\w)\.py: (.+)", end), [("test_b", "exit 3"), ("test_c", "exit 1"), ("test_d", "exit 1"), ("test_e", "killed by signal 9")])
    for x in ("about to", "ValueError: made up", "SyntaxError", "last words", "also fine"):
        assert x in out, x


@test
def none_or_one_that_comes_meanwhile_is_a_failure():
    eq(made().run()[0], 1, "no files")
    m = made(test_a="pathlib.Path('tests/test_late.py').write_text('')")
    code, out = m.run()
    eq((code, "FAIL  tests/test_late.py: not there when this began" in out), (1, True), out)
    m = made(test_a="time.sleep(1)", test_b="time.sleep(1)", test_c="")
    p = m.begin()
    time.sleep(0.5)
    (m.d / "tests/test_c.py").unlink()
    out, _ = p.communicate(timeout=60)
    eq((p.returncode, "FAIL  tests/test_c.py: exit 2" in out), (1, True), out)


@test
def what_each_says_comes_in_one_piece():
    says = "\nfor i in range(40):\n print(NAME, i, flush=True)\n print(NAME, i, 'err', file=sys.stderr, flush=True)\n time.sleep(0.005)\nsys.stdout.buffer.write(b'\\xff no newline')"
    m = made(**{f"test_{x}": f"NAME = '{x}'" + says for x in "abcd"})
    p = subprocess.run([sys.executable, str(RUNNER), "--alone", ""], cwd=m.d, capture_output=True, env={**os.environ, "TMPDIR": str(m.d / "tmp")})
    lines, seen = p.stdout.decode(errors="replace").splitlines(), []
    for x in "abcd":
        i = lines.index(f"== tests/test_{x}.py")
        block = lines[i + 1:i + 82]
        eq(block, [f"{x} {k}{e}" for k in range(40) for e in ("", " err")] + ["\ufffd no newline"], x)
        assert lines[i + 82].startswith(f"-- tests/test_{x}.py: ok"), lines[i + 82]
        seen.append(x)
    eq((p.returncode, len(seen)), (0, 4))


@test
def two_go_at_once_and_share_no_temporary_folder_nor_environment():
    meet = """
import tempfile
me = pathlib.Path(__file__).stem
(pathlib.Path(tempfile.gettempdir()) / 'same_name').write_text(me)
pathlib.Path('at_' + me).write_text(tempfile.gettempdir())
until = time.monotonic() + 20
while len(list(pathlib.Path('.').glob('at_*'))) < 2:
    assert time.monotonic() < until, 'the other one never came'
    time.sleep(0.01)
time.sleep(0.2)
assert (pathlib.Path(tempfile.gettempdir()) / 'same_name').read_text() == me
if pathlib.Path('/proc/self/environ').exists():
    env = pathlib.Path('/proc/self/environ').read_bytes()
    pathlib.Path('env_' + me).write_bytes(env)
"""
    m = made(test_a=meet, test_b=meet)
    code, out = m.run()
    eq(code, 0, out)
    assert (m.d / "at_test_a").read_text() != (m.d / "at_test_b").read_text()
    if (m.d / "env_test_a").exists():
        assert (m.d / "env_test_a").read_bytes() != (m.d / "env_test_b").read_bytes()


@test
def a_process_left_behind_keeps_nothing_waiting():
    m = made(test_a="import subprocess\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\nprint('done')", test_b="")
    t = time.monotonic()
    code, out = m.run()
    eq((code, time.monotonic() - t < 7), (0, True), out)


@test
def stopped_halfway_it_says_so_and_leaves_no_process():
    for sig in (signal.SIGTERM, signal.SIGINT):
        body = "print('so far', flush=True)\npathlib.Path('pid_' + pathlib.Path(__file__).stem).write_text(str(os.getpid()))\ntime.sleep(60)"
        m = made(test_a=body, test_b=body, test_c="")
        p = m.begin()
        until = time.monotonic() + 20
        while len([x for x in m.d.glob("pid_*") if x.read_text()]) < 2:
            assert time.monotonic() < until, "they never began"
            time.sleep(0.02)
        p.send_signal(sig)
        out, _ = p.communicate(timeout=30)
        eq((p.returncode, out.count("so far"), out.count("CUT SHORT"), f"stopped by {sig.name}: 0/3" in out), (1, 2, 2, True), out)
        eq((m.ran(), list((m.d / "tmp").iterdir())), (["test_a.py", "test_b.py"], []))
        for x in m.d.glob("pid_*"):
            try:
                os.kill(int(x.read_text()), 0)
                raise AssertionError(f"{x.name} is still there")
            except ProcessLookupError:
                pass


WHEN = """
import atexit
t0, mine = time.monotonic(), pathlib.Path('when_' + pathlib.Path(__file__).stem)
atexit.register(lambda: mine.write_text(f'{t0} {time.monotonic()}'))
time.sleep(0.25)
"""


def beside(m) -> tuple:
    """(the order they began in, the pairs that were going at once)"""
    at = {f.name[5:]: tuple(map(float, f.read_text().split())) for f in m.d.glob("when_*")}
    return sorted(at, key=at.get), [(a, b) for a in sorted(at) for b in sorted(at) if a < b and at[a][0] < at[b][1] and at[b][0] < at[a][1]]


@test
def those_that_go_alone_have_nothing_beside_them_and_the_rest_do():
    m = made(**{f"test_{x}": WHEN for x in "abcdefg"})
    m.add("test_brand_new", WHEN)  # nobody named it: with the rest
    code, out = m.run("--jobs", "3", "--alone", "test_c.py,test_f.py")
    order, pairs = beside(m)
    eq((code, len(m.ran()), order[:2]), (0, 8, ["test_c", "test_f"]), out)
    eq([p for p in pairs if {"test_c", "test_f"} & set(p)], [], "alone")
    assert pairs and any("test_brand_new" in p for p in pairs), pairs
    assert "8 files: 2, 1 at a time, then 6, 3 at a time" in out, out


@test
def a_failure_in_either_half_is_told_and_all_of_them_run():
    m = made(test_a="sys.exit(4)", test_b="print('fine')", test_c="raise ValueError('alone')", test_d="print('fine')", test_e="os.kill(os.getpid(), 9)")
    code, out = m.run("--alone", "test_c.py,test_d.py,test_e.py")
    eq((code, m.ran(), re.findall(r"FAIL  tests/(test_\w)\.py: (.+)", out)),
       (1, [f"test_{x}.py" for x in "abcde"], [("test_a", "exit 4"), ("test_c", "exit 1"), ("test_e", "killed by signal 9")]), out)
    assert "ValueError: alone" in out and "2/5 files passed" in out, out


@test
def one_to_go_alone_that_isnt_there_is_a_failure_before_anything_runs():
    m = made(test_a="", test_b="")
    code, out = m.run("--alone", "test_a.py,test_renamed.py")
    eq((code, m.ran(), "FAIL  to go alone, and not in tests: test_renamed.py" in out), (1, [], True), out)
    p = subprocess.run([sys.executable, str(RUNNER)], cwd=m.d, capture_output=True, text=True)
    eq((p.returncode, m.ran(), "test_history_turn.py" in p.stdout), (1, [], True), "the usual ones too, if nobody says otherwise")


@test
def this_repositorys_that_go_alone_are_there():
    sys.path.insert(0, str(RUNNER.parent))
    import run_tests
    there = [f.name for f in run_tests.found(REPO / "tests")]
    eq([(x, there.count(x)) for x in run_tests.ALONE], [(x, 1) for x in sorted(set(run_tests.ALONE))])


@test
def making_the_fixtures_again_is_never_more_than_one_at_a_time():
    for value, at_once in (("1", False), ("yes", False), ("", True)):
        m = made(**{f"test_{x}": WHEN for x in "abcd"})
        m.env = {"SWEETSPOT_FIXTURES": value}
        code, out = m.run("--jobs", "4", "--alone", "test_c.py")
        order, pairs = beside(m)
        eq((code, len(m.ran()), bool(pairs)), (0, 4, at_once), out)
        if not at_once:
            eq(order, [f"test_{x}" for x in "abcd"], "in the shell's order")


@test
def stopped_while_one_goes_alone_nothing_else_begins_and_what_wont_end_is_ended():
    child = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up', flush=True); time.sleep(60)"
    body = f"""
import signal, subprocess
if STUBBORN: signal.signal(signal.SIGTERM, signal.SIG_IGN)
c = subprocess.Popen([sys.executable, '-c', {child!r}], stdout=subprocess.PIPE)
c.stdout.readline()
pathlib.Path('part').write_text(f'{{os.getpid()}} {{c.pid}}'), os.rename('part', 'pids')
time.sleep(60)"""
    for stubborn in (False, True):
        m = made(test_a="", test_b=f"STUBBORN = {stubborn}" + body, test_c="")
        p, until = m.begin("--alone", "test_b.py,test_c.py"), time.monotonic() + 20
        while not (m.d / "pids").exists():
            assert time.monotonic() < until, "it never began"
            time.sleep(0.02)
        p.send_signal(signal.SIGTERM)
        t = time.monotonic()
        out, _ = p.communicate(timeout=30)
        eq((p.returncode, m.ran(), "stopped by SIGTERM: 0/3" in out, time.monotonic() - t < 15), (1, ["test_b.py"], True, True), out)
        for pid in (m.d / "pids").read_text().split():
            for _ in range(100):  # (whoever takes it in has to see that it ended)
                try:
                    if Path(f"/proc/{pid}/stat").exists() and Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                        break
                    os.kill(int(pid), 0)
                except (ProcessLookupError, FileNotFoundError):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError(f"{pid} is still there, stubborn: {stubborn}")


if __name__ == "__main__":
    failed = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    sys.exit(1 if failed else 0)
