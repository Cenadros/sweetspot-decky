"""Writing a game's settings files: all of them or none, never without a copy of what was there.

One operation (an Optimize, a restore) changes one or more files:

1. preflight(): every folder is writable and has room. Nothing is touched if not.
2. backup(): the files are copied and each copy checked; its manifest is written last, so a half copy is never
   listed. If the copy fails its folder goes and nothing is written.
3. commit(): every new file is written next to its target first (".name.sweetspot-tmp"), then each target is
   replaced. A journal records the operation until it ends, with a fingerprint of each file's old and new contents.
   If a replacement fails, the files already replaced are put back from the copy (rolled back). An operation
   interrupted halfway (the plugin or the console stopped) leaves its journal: recover() puts back only the files that
   still hold what the operation wrote (a file the player changed since is left alone). A journal that can't be
   recovered is set aside (journal.failed.json), so it never blocks the game: the copy stays for Restore.

Every failure is raised as Failed(code): "permission", "no_space", "backup_failed", "write_failed" or "partial" (it
failed and the files couldn't all be put back: the copy stays, so Restore can do it). Pure: paths in, files out.
"""
import errno
import hashlib
import json
import os
import shutil
from pathlib import Path

MARGIN = 1 << 20  # free space kept beyond the new files themselves


class Failed(Exception):
    def __init__(self, code: str, detail: str = "", rolled_back: bool = True):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail, self.rolled_back = code, detail, rolled_back


class IO:
    """The calls that change the disk, replaceable in tests to simulate each failure."""
    replace = staticmethod(os.replace)
    copy2 = staticmethod(shutil.copy2)
    unlink = staticmethod(os.unlink)
    disk_usage = staticmethod(shutil.disk_usage)

    @staticmethod
    def write_bytes(path: Path, data: bytes):
        with open(path, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())


def _code(e: OSError, default: str) -> str:
    if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)):
        return "no_space"
    if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return "permission"
    return default


def tmp_of(path: Path) -> Path:
    return path.with_name(f".{path.name}.sweetspot-tmp")


def _digest(src) -> str | None:
    """Fingerprint of bytes or of a file's contents; None: no file."""
    if src is None:
        return None
    data = bytes(src) if isinstance(src, (bytes, bytearray)) else Path(src).read_bytes()
    return hashlib.sha256(data).hexdigest()


def _current(path: Path) -> str | None:
    try:
        return _digest(path) if path.exists() else None
    except OSError:
        return "unreadable"


def _size(src) -> int:
    if src is None:
        return 0
    return len(src) if isinstance(src, (bytes, bytearray)) else Path(src).stat().st_size


def preflight(targets: dict):
    """targets: {path: bytes, a file to copy (Path) or None (remove it)}."""
    for path, src in targets.items():
        folder = path.parent
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent  # created on write
        if not os.access(folder, os.W_OK | os.X_OK):
            raise Failed("permission", str(path.parent))
        if path.exists() and not os.access(path, os.R_OK):
            raise Failed("permission", str(path))
        if src is None:
            continue
        try:
            free = IO.disk_usage(folder).free
        except OSError:
            continue
        if free < _size(src) + MARGIN:
            raise Failed("no_space", str(folder))


def backup(bdir: Path, paths, meta: dict) -> dict:
    """Copy the files into bdir (a new folder) and check each copy; the manifest last. Raises Failed("backup_failed")
    and leaves nothing behind if any step fails."""
    created = False
    try:
        bdir.mkdir(parents=True)
        created = True
        man = {**meta, "files": []}
        for i, path in enumerate(paths):
            entry = {"path": str(path), "existed": path.exists()}
            if entry["existed"]:
                dst = bdir / f"{i}.bak"
                IO.copy2(path, dst)
                if dst.read_bytes() != path.read_bytes():
                    raise OSError(errno.EIO, "the copy differs from the file")
                entry["backup"] = dst.name
            man["files"].append(entry)
        tmp = bdir / "manifest.json.tmp"
        IO.write_bytes(tmp, json.dumps(man, indent=2).encode())
        IO.replace(tmp, bdir / "manifest.json")
        return man
    except OSError as e:
        if created:
            shutil.rmtree(bdir, ignore_errors=True)
        raise Failed("backup_failed", f"{_code(e, 'io')}: {e}") from e


def _write_journal(journal: Path, data: dict):
    journal.parent.mkdir(parents=True, exist_ok=True)
    tmp = journal.with_name(journal.name + ".tmp")
    IO.write_bytes(tmp, json.dumps(data).encode())
    IO.replace(tmp, journal)


def _stage(path: Path, src, create_dirs: bool = True):
    """Write the new contents next to the target; the target's permissions are kept."""
    if create_dirs:
        path.parent.mkdir(parents=True, exist_ok=True)
    t = tmp_of(path)
    if isinstance(src, (bytes, bytearray)):
        IO.write_bytes(t, bytes(src))
    else:
        IO.copy2(src, t)
    if path.exists():
        shutil.copymode(path, t)
    return t


def put_back(paths, bdir: Path, written: dict | None = None) -> dict:
    """The files as the copy in bdir has them (a file the copy says didn't exist is removed).
    written: {path: fingerprint of what the operation wrote}; a file holding anything else is left as it is.
    → {"restored": [...], "as_copy": [...] (already as in the copy), "changed": [...] (the player changed it since),
       "missing": [...] (its folder is gone: uninstalled, or a card not mounted yet), "failed": [...]}.
    A folder that's gone is never made again."""
    out = {"restored": [], "as_copy": [], "changed": [], "missing": [], "failed": []}
    try:
        man = json.loads((bdir / "manifest.json").read_text())
    except (OSError, ValueError):
        out["failed"] = [str(p) for p in paths]
        return out
    entries = {e["path"]: e for e in man.get("files") or []}
    for path in paths:
        e = entries.get(str(path))
        try:
            if e is None:
                out["failed"].append(str(path))
                continue
            old = _digest(bdir / e["backup"]) if e.get("existed") else None
            if not path.parent.is_dir():
                out["missing"].append(str(path))
                continue
            cur = _current(path)
            if cur == "unreadable":
                out["failed"].append(str(path))
            elif cur == old:
                out["as_copy"].append(str(path))
            elif written is not None and cur != written.get(str(path)):
                out["changed"].append(str(path))  # not what the operation wrote: nothing of it to undo here
            else:
                if e.get("existed"):
                    IO.replace(_stage(path, bdir / e["backup"], create_dirs=False), path)
                else:
                    IO.unlink(path)
                out["restored"].append(str(path))
        except OSError:
            out["failed"].append(str(path))
        finally:
            tmp_of(path).unlink(missing_ok=True)
    return out


def commit(targets: dict, bdir: Path, journal: Path, own_copy: bool = True):
    """Write targets ({path: bytes, Path to copy, or None to remove}) all or none. bdir: the copy of their current
    state (backup()). own_copy: bdir was taken for this operation (recover() may remove it once rolled back)."""
    paths = list(targets)
    done = []
    try:
        record = {"copy": str(bdir), "own_copy": own_copy, "files": [str(p) for p in paths],
                  "written": {str(p): _digest(src) for p, src in targets.items()}}
        _write_journal(journal, {**record, "state": "staging"})
        for path, src in targets.items():
            if src is not None:
                _stage(path, src)
        _write_journal(journal, {**record, "state": "replacing"})
        for path, src in targets.items():
            done.append(path)
            if src is not None:
                IO.replace(tmp_of(path), path)
            elif path.exists():
                IO.unlink(path)
    except OSError as e:
        code = _code(e, "write_failed")
        replaced = done[:-1]  # the last one failed: os.replace and unlink either happen or not, it holds what it had
        r = put_back(replaced, bdir) if replaced else {}
        back = not (r.get("failed") or r.get("missing"))
        for p in paths:
            tmp_of(p).unlink(missing_ok=True)
        if back:
            journal.unlink(missing_ok=True)
            raise Failed(code, str(e)) from e
        raise Failed("partial", f"{code}: {e}; {len(replaced)} file(s) not put back", rolled_back=False) from e
    journal.unlink(missing_ok=True)


def set_aside(journal: Path) -> Path:
    """A journal that couldn't be recovered: kept for diagnosis (one per failure), never run again."""
    import time
    dst = journal.with_name(f"journal.failed-{time.strftime('%Y%m%d-%H%M%S')}-{time.monotonic_ns() % 10**6}.json")
    try:
        IO.replace(journal, dst)
    except OSError:
        journal.unlink(missing_ok=True)
    return dst


def recover(journal: Path) -> dict | None:
    """An operation that didn't end: the files still holding what it wrote go back to the copy taken before it, and
    its temporary files go. → None (nothing pending) or {"copy", "own_copy", "rolled_back", "clean", "state",
    "result"}:
    - rolled_back: nothing of the operation is left in the files (a file the player changed since counts as theirs).
    - clean: every file is as in the copy; only then may the operation's own copy go (else it holds the only way
      back to the player's settings).
    A file whose folder is gone (a card not mounted yet) keeps the journal pending, to try again later. Anything else
    that can't be put back (unreadable journal or file, missing copy, a failed write) sets the journal aside: the copy
    stays, Restore can go back to it."""
    if not journal.exists():
        return None
    try:
        j = json.loads(journal.read_text())
        paths = [Path(p) for p in j["files"]]
        bdir = Path(j["copy"])
        written = j.get("written")
    except (OSError, ValueError, KeyError, TypeError):
        set_aside(journal)
        return {"copy": None, "own_copy": False, "rolled_back": False, "clean": False, "state": "unreadable",
                "result": {}}
    if j.get("state") == "replacing":
        r = put_back(paths, bdir, written)
    else:  # interrupted while writing its temporary files: no file was replaced
        r = {"restored": [], "as_copy": [str(p) for p in paths], "changed": [], "missing": [], "failed": []}
        for p in paths:
            tmp_of(p).unlink(missing_ok=True)
    rolled_back = not (r["failed"] or r["missing"])
    if rolled_back:
        journal.unlink(missing_ok=True)
    elif not r["missing"]:
        set_aside(journal)
    return {"copy": bdir, "own_copy": bool(j.get("own_copy")), "rolled_back": rolled_back,
            "clean": rolled_back and not r["changed"], "state": j.get("state"), "result": r}
