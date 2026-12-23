"""The writer's own tests once more, on a system that makes no files without a name (no O_TMPFILE: macOS, exFAT, NTFS or some network drives), where the
temporary ones have their name from the start. filesafe's also with the temporary folder behind a link, as macOS has it (/var is /private/var).
Usage: python3 tests/test_named_temps.py"""
import os
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "py_modules"), str(HERE)]


def main():
    if hasattr(os, "O_TMPFILE"):
        del os.O_TMPFILE
    from advisor import filesafe
    assert filesafe._nameless(HERE) is None
    link = os.link

    def no_proc(src, *a, **k):
        assert not str(src).startswith("/proc/"), "a file with no name was made after all"
        return link(src, *a, **k)
    os.link = no_proc
    bad, own, usual = 0, Path(tempfile.mkdtemp(prefix="sweetspot-named-")), tempfile.tempdir
    try:
        (own / "real").mkdir()
        (own / "link").symlink_to(own / "real")
        for name, at in (("test_filesafe.py", usual), ("test_filesafe.py", str(own / "link")), ("test_writer.py", usual)):
            print(f"-- {name}, with no O_TMPFILE{'' if at == usual else ', its folder behind a link'}")
            tempfile.tempdir, sys.argv = at, [str(HERE / name)]
            try:
                runpy.run_path(sys.argv[0], run_name="__main__")
            except SystemExit as e:
                bad += bool(e.code)
            else:
                raise AssertionError(f"{name} didn't say how it went")
    finally:
        shutil.rmtree(own, ignore_errors=True)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
