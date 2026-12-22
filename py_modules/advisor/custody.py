"""Whose data an app id's is. Steam keeps a shortcut's id when the program it opens is changed: everything kept under
that id then belongs to the program before. It goes into a box of that program, whole, and comes back only if the
shortcut opens it again (docs/design/u4, section 4). Moves only; nothing is deleted.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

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
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    os.replace(tmp, path)


def _load(path: Path) -> dict:
    """A shared file's contents; damaged, it holds nothing of anyone's. Raises when it can't be read now."""
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def put_away(appid: int, box: Path, dirs: dict, shared: list, copies: Path):
    """dirs: {name: folder with "<app id>.*" files}; shared: JSON files keyed by app id; copies: the folder of its
    copies. Can be run again after being cut short."""
    for f in shared:
        _load(f)  # nothing is moved if one can't be read
    for name, d in dirs.items():
        for f in sorted(d.glob(f"{int(appid)}.*")) if d.exists() else []:
            if f.is_file():
                _move(f, box / name / f.name)
    for f in sorted(copies.iterdir()) if copies.exists() else []:
        if f.name not in STAYS:
            _move(f, box / "copies" / f.name)
    for f in shared:
        d = _load(f)
        if str(int(appid)) in d:
            write(box / "shared" / f.name, d[str(int(appid))])
            del d[str(int(appid))]
            write(f, d)


def bring_back(appid: int, box: Path, dirs: dict, shared: list, copies: Path):
    """The reverse. Nothing already in place is overwritten: run only once the place is empty (put_away)."""
    for name, d in dirs.items():
        for f in sorted((box / name).glob("*")) if (box / name).exists() else []:
            if not (d / f.name).exists():
                _move(f, d / f.name)
    for f in sorted((box / "copies").iterdir()) if (box / "copies").exists() else []:
        if not (copies / f.name).exists():
            _move(f, copies / f.name)
    for f in shared:
        kept = box / "shared" / f.name
        if kept.exists():
            d = _load(f)
            if str(int(appid)) not in d:
                d[str(int(appid))] = json.loads(kept.read_text())
                write(f, d)
            kept.unlink()
