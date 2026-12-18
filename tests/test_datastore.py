"""Data versioning and migrations (py_modules/advisor/datastore.py).

Plain script (no pytest needed):  python3 tests/test_datastore.py
"""
import json
import sys
import tarfile
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import datastore  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def dirs():
    t = Path(tempfile.mkdtemp(prefix="sweetspot-ds-"))
    s, r = t / "settings", t / "runtime"
    s.mkdir(), r.mkdir()
    return s, r


def recorder():
    ran = []
    return ran, [lambda: ran.append(1), lambda: ran.append(2)]


@test
def fresh_install_starts_at_latest():
    s, r = dirs()
    (s / "profiles").mkdir()  # empty folders made on start are not data
    ran, steps = recorder()
    eq(datastore.migrate(s, r, steps, "0.1.0", lambda m: None), 2)
    eq(ran, [], "nothing runs")
    eq(json.loads((s / "data_version.json").read_text()), {"v": 2, "by": "0.1.0"})
    assert not (r / "migrations").exists(), "no copy for a fresh install"


@test
def unversioned_data_runs_every_step_after_a_copy():
    s, r = dirs()
    (s / "sessions.json").write_text("{}")
    (r / "backups").mkdir()
    (r / "backups" / "big").write_text("x")
    (r / "applied").mkdir()
    (r / "applied" / "1.last.json").write_text("{}")
    ran, steps = recorder()
    eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 2)
    eq(ran, [1, 2])
    snaps = list((r / "migrations").glob("*-v0.tar.gz"))
    eq(len(snaps), 1)
    names = tarfile.open(snaps[0]).getnames()
    assert "settings/sessions.json" in names and "runtime/applied/1.last.json" in names, names
    assert not any(n.startswith("runtime/backups") for n in names), "graphics backups are not copied again"


@test
def only_newer_steps_run():
    s, r = dirs()
    datastore.write_version(s, 1, "0.1.0")
    ran, steps = recorder()
    eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 2)
    eq(ran, [2])
    eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 2)
    eq(ran, [2], "up to date: nothing runs")


@test
def a_failing_step_stops_and_is_retried():
    s, r = dirs()
    (s / "tune.json").write_text("{}")
    calls = []

    def bad():
        calls.append("bad")
        raise ValueError("boom")

    steps = [lambda: calls.append("ok"), bad]
    eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 1)
    eq(datastore.read_version(s), 1, "the step before the failure is kept")
    eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 1)
    eq(calls, ["ok", "bad", "bad"], "only the failed step is tried again")


@test
def newer_data_is_left_alone():
    s, r = dirs()
    datastore.write_version(s, 5, "0.9.0")
    ran, steps = recorder()
    eq(datastore.migrate(s, r, steps, "0.1.0", lambda m: None), 5)
    eq(ran, [])
    eq(datastore.read_version(s), 5)


@test
def keeps_the_last_copies():
    s, r = dirs()
    (s / "a.json").write_text("{}")
    (r / "migrations").mkdir()
    for i in range(5):
        (r / "migrations" / f"2020010{i}-000000-v0.tar.gz").write_text("")
    datastore.snapshot(s, r, "v1")
    eq(len(list((r / "migrations").glob("*.tar.gz"))), datastore.KEEP_SNAPSHOTS)


@test
def a_retry_reuses_the_first_copy():
    s, r = dirs()
    (s / "tune.json").write_text("{}")

    def bad():
        raise ValueError("boom")

    datastore.migrate(s, r, [bad], "0.2.0", lambda m: None)
    (s / "tune.json").write_text('{"changed": 1}')  # what a partly run step could leave
    datastore.migrate(s, r, [bad], "0.2.0", lambda m: None)
    snaps = list((r / "migrations").glob("*.tar.gz"))
    eq(len(snaps), 1, "one copy, from before the first try")
    eq(tarfile.open(snaps[0]).extractfile("settings/tune.json").read(), b"{}")


@test
def an_unreadable_file_does_not_block_the_copy():
    s, r = dirs()
    (s / "ok.json").write_text("{}")
    bad = s / "root-owned.json"
    bad.write_text("{}")
    bad.chmod(0)
    try:
        ran, steps = recorder()
        eq(datastore.migrate(s, r, steps, "0.2.0", lambda m: None), 2)
        snaps = list((r / "migrations").glob("*"))
        eq([p.suffix for p in snaps], [".gz"], "a finished archive, no .tmp left")
        names = tarfile.open(snaps[0]).getnames()
        assert "settings/ok.json" in names, names
    finally:
        bad.chmod(0o600)


def run():
    ok = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
            ok += 1
        except Exception:
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{ok}/{len(TESTS)} passed")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    run()
