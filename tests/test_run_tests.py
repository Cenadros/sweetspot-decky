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
        self.d = Path(d)
        (self.d / "tests").mkdir()
        (self.d / "tmp").mkdir()
        for n, body in files.items():
            self.add(n, body)

    def add(self, name, body):
        (self.d / "tests" / f"{name}.py").write_text(NOTE + body + "\n")

    def begin(self, *args):
        return subprocess.Popen([sys.executable, str(RUNNER), *args], cwd=self.d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env={**os.environ, "TMPDIR": str(self.d / "tmp")})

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
    p = subprocess.run([sys.executable, str(RUNNER)], cwd=m.d, capture_output=True, env={**os.environ, "TMPDIR": str(m.d / "tmp")})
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
