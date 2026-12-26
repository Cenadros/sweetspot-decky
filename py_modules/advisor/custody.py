"""Whose data an app id's is. Steam keeps a shortcut's id when the program it opens is changed: everything kept under
that id then belongs to the program before. It goes into a box of that program, whole, and comes back only if the
shortcut opens it again (docs/design/u4, section 4). Moves only; nothing is deleted.
"""
import hashlib
import json
import os
import shutil
import stat
import time
from pathlib import Path

from . import proofs

STAYS = {"launch_original.txt"}  # the shortcut's own launch options, whatever it opens


def box_of(root: Path, appid: int, program: str) -> Path:
    return Path(root) / str(int(appid)) / hashlib.sha256(program.encode("utf-8", "surrogateescape")).hexdigest()[:24]


def _move(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)
    except OSError:
        if dst.exists():
            raise
        shutil.move(str(src), str(dst))  # another drive


def write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)


def _there(path: Path) -> bool:
    """Path.exists() takes any error for its not being there, and what's written goes by it. Raises when it can't be told."""
    try:
        os.stat(path)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False


def _is_file(path: Path) -> bool:
    """Path.is_file(), that raises when it can't be told; one that has gone since isn't"""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except FileNotFoundError:
        return False


def _in(folder: Path, start: str = "") -> list:
    """What a folder has, by name (that begins so); nothing, only if it isn't there: exists() and glob() take any error for that, and what's left behind would be the next game's. Raises when it can't be read."""
    try:
        with os.scandir(folder) as found:
            return sorted(folder / x.name for x in found if x.name.startswith(start))
    except (FileNotFoundError, NotADirectoryError):
        return []


def _load(path: Path) -> dict:
    """A shared file's contents, to be written again; damaged, it's kept whole aside first. Raises when it can't be read now: only one that isn't there is an empty one."""
    try:
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        return {}
    except ValueError:
        d = None
    if isinstance(d, dict):
        return d
    to, n = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"), 0
    while to.exists():
        n += 1
        to = to.with_name(f"{to.name}-{n}")
    os.replace(path, to)
    return {}


def _newer(d: dict) -> bool:
    """evidence.json as a newer SweetSpot keeps it: not to be touched, and nothing here reads it."""
    return d.get("_v", proofs.V) != proofs.V


def put_away(appid: int, box: Path, dirs: dict, shared: list, copies: Path):
    """dirs: {name: folder with "<app id>.*" files}; shared: JSON files keyed by app id; copies: the folder of its
    copies. Can be run again after being cut short: what the box has then stays, and anything written since is kept
    apart (later/)."""
    for f in shared:
        _load(f)  # nothing is moved if one can't be read
    for name, d in dirs.items():
        for f in _in(d, f"{int(appid)}."):
            if _is_file(f):
                _move(f, box / ("later/" if _there(box / name / f.name) else "") / name / f.name)
    for f in _in(copies):
        if f.name not in STAYS:
            _move(f, box / "copies" / f.name)
    for f in shared:
        d = _load(f)
        if str(int(appid)) in d and not _newer(d):
            write(box / ("later/shared" if _there(box / "shared" / f.name) else "shared") / f.name, d[str(int(appid))])
            del d[str(int(appid))]
            write(f, d)


def begun(box: Path) -> bool:
    """Something of the game's is in its box: putting it away was cut short, or went through. (later/ and what was damaged may be there
    from other times, with the game's own back in its place.)"""
    return any(f.is_file() for d in (box.iterdir() if box.exists() else ()) if d.is_dir() and d.name != "later"
               for f in d.rglob("*") if not f.name.endswith((".damaged", ".tmp")))


def bring_back(appid: int, box: Path, dirs: dict, shared: list, copies: Path):
    """The reverse. What the box has is this game's: anything written in its place while the change was half done is
    kept apart (later/). A damaged file in the box is left there."""
    for name, d in dirs.items():
        for f in _in(box / name):
            if _there(d / f.name):
                _move(d / f.name, box / "later" / name / f.name)
            _move(f, d / f.name)
    for f in _in(box / "copies"):
        if not _there(copies / f.name):
            _move(f, copies / f.name)
    for f in shared:
        kept = box / "shared" / f.name
        if _there(kept):
            try:
                mine = json.loads(kept.read_text())
            except ValueError:
                os.replace(kept, kept.with_name(f"{f.name}.damaged"))
                continue
            d = _load(f)
            if _newer(d):
                continue
            if str(int(appid)) in d:
                write(box / "later/shared" / f.name, d[str(int(appid))])
            d[str(int(appid))] = mine
            write(f, d)
            kept.unlink()
