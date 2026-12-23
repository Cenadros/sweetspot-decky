"""The writer's own tests once more, on a system that makes no files without a name (no O_TMPFILE: macOS, exFAT, NTFS or some network drives), where the
temporary ones have their name from the start.
Usage: python3 tests/test_named_temps.py"""
import os
import runpy
import sys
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
    bad = 0
    for name in ("test_filesafe.py", "test_writer.py"):
        print(f"-- {name}, with no O_TMPFILE")
        sys.argv = [str(HERE / name)]
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
        except SystemExit as e:
            bad += bool(e.code)
        else:
            raise AssertionError(f"{name} didn't say how it went")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
