"""Writing a game's settings files: all of them or none, never without a copy of what was there.

One operation (an Optimize, a restore) changes one or more files:

1. preflight(): every folder is writable and has room. Nothing is touched if not.
2. backup(): the files are copied and each copy checked; its manifest is written last, as manifest.pending.json:
   a provisional copy, never listed (never a Restore target) until promote() confirms it, when the operation
   succeeded or when it must stay so Restore can go back to it. If the copy fails its folder goes and nothing is
   written.
3. commit(): every new file is written next to its target first (".name.sweetspot-tmp"), then each target is
   replaced. A journal records the operation until it ends, with a fingerprint of each file's old and new contents.
   If a replacement fails, the files already replaced are put back from the copy (rolled back). An operation
   interrupted halfway (the plugin or the console stopped) leaves its journal: recover() puts back only the files that
   still hold what the operation wrote (a file the player changed since is left alone). A journal that can't be
   recovered is set aside (journal.failed.json), so it never blocks the game: the copy stays for Restore.

Every failure is raised as Failed(code): "permission", "no_space", "backup_failed", "write_failed" or "partial" (it
failed and the files couldn't all be put back: the copy stays, so Restore can do it). Pure: paths in, files out.
"""
import base64
import errno
import hashlib
import json
import os
import shutil
from pathlib import Path

MARGIN = 1 << 20  # free space kept beyond the new files themselves
PENDING = "manifest.pending.json"  # a provisional copy: listed only once promote() renames it to manifest.json


def _manifest_of(bdir: Path) -> Path:
    return bdir / "manifest.json" if (bdir / "manifest.json").exists() else bdir / PENDING


def promote(bdir: Path) -> bool:
    """Confirm a provisional copy: from now on it is listed and Restore can go back to it."""
    if (bdir / "manifest.json").exists():
        return True
    if _quiet(IO.replace, bdir / PENDING, bdir / "manifest.json"):
        return True
    try:  # a rename refused: a written copy of the manifest confirms it as well
        IO.write_bytes(bdir / "manifest.json", (bdir / PENDING).read_bytes())
        return True
    except OSError:
        return False


def provisional(bdir: Path) -> bool:
    return (bdir / PENDING).exists() and not (bdir / "manifest.json").exists()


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
    """Fingerprint of the file now; None: it doesn't exist; "unreadable": it can't be told (Path.exists() would say
    False for a folder without permission)."""
    try:
        os.stat(path)
    except FileNotFoundError:
        return None
    except OSError:
        return "unreadable"
    try:
        return _digest(path)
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
        IO.replace(tmp, bdir / PENDING)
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
    """The files as the copy in bdir has them (a file the copy says didn't exist is removed). Never raises.
    written: {path: fingerprint of what the operation wrote}; a file holding anything else is left as it is.
    → {"restored": [...], "as_copy": [...] (already as in the copy), "changed": [...] (the player or the game
       changed it since), "missing": [...] (its folder is gone: uninstalled, or a card not mounted yet), "failed": [...]}.
    A folder that's gone is never made again."""
    out = {"restored": [], "as_copy": [], "changed": [], "missing": [], "failed": []}
    try:
        man = json.loads(_manifest_of(bdir).read_text())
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
            existed = bool(e.get("existed"))
            if not path.parent.is_dir():
                # a file the operation created, in a folder now gone, is as the copy says: not there
                out["missing" if existed else "as_copy"].append(str(path))
                continue
            old = _digest(bdir / e["backup"]) if existed else None
            cur = _current(path)
            if cur == "unreadable":
                out["failed"].append(str(path))
            elif cur == old:
                out["as_copy"].append(str(path))
            elif written is not None and cur != written.get(str(path)):
                out["changed"].append(str(path))  # not what the operation wrote: nothing of it to undo here
            else:
                if existed:
                    IO.replace(_stage(path, bdir / e["backup"], create_dirs=False), path)
                else:
                    IO.unlink(path)
                out["restored"].append(str(path))
        except OSError:
            out["failed"].append(str(path))
        finally:
            try:
                tmp_of(path).unlink(missing_ok=True)
            except OSError:
                pass
    return out


def _owner() -> dict:
    """Who is writing: this boot of the machine and this process (a journal of another live process of the plugin
    may be a write still in progress, after a reload)."""
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot = None
    return {"boot": boot, "pid": os.getpid()}


def busy(journal: Path) -> bool:
    """The journal belongs to a write another process of this boot may still be doing."""
    try:
        j = json.loads(journal.read_text())
    except (OSError, ValueError):
        return False
    me, who = _owner(), j.get("owner") or {}
    pid = who.get("pid")
    if not isinstance(pid, int) or pid == me["pid"] or who.get("boot") != me["boot"]:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # exists, owned by someone else
    return True


def _quiet(fn, *a):
    try:
        fn(*a)
        return True
    except OSError:
        return False


def commit(targets: dict, bdir: Path, journal: Path, own_copy: bool = True, meta: dict | None = None,
           finish: bool = True):
    """Write targets ({path: bytes, Path to copy, or None to remove}) all or none. bdir: the copy of their current
    state (backup()). own_copy: bdir was taken for this operation (recover() may remove it once rolled back).
    Raises only Failed: rolled_back True means every file is as before (the copy can go), False that some file may
    hold what was written (the copy must stay).
    meta: {path: bytes or None (absent)} of the caller's records as they were before the operation: put back by
    recover() with the files, so files and records always tell the same story.
    finish False: once written the journal stays, for the caller to record the operation and then call done(); a
    stop in between is undone by recover(), records included."""
    paths = list(targets)
    started = []
    try:
        record = {"copy": str(bdir), "own_copy": own_copy, "files": [str(p) for p in paths], "owner": _owner(),
                  "written": {str(p): _digest(src) for p, src in targets.items()},
                  "meta": {str(p): None if b is None else base64.b64encode(b).decode()
                           for p, b in (meta or {}).items()}}
        _write_journal(journal, {**record, "state": "staging"})
        for path, src in targets.items():
            if src is not None:
                _stage(path, src)
        _write_journal(journal, {**record, "state": "replacing"})
        for path, src in targets.items():
            started.append(path)
            if src is not None:
                IO.replace(tmp_of(path), path)
            elif path.exists():
                IO.unlink(path)
    except OSError as e:
        code = _code(e, "write_failed")
        replaced = started[:-1]  # the last one failed: os.replace and unlink either happen or not, it holds what it had
        r = put_back(replaced, bdir) if replaced else {}
        back = not (r.get("failed") or r.get("missing"))
        for p in paths:
            _quiet(tmp_of(p).unlink, True)
        if back and _quiet(journal.unlink, True):
            raise Failed(code, str(e)) from e
        promote(bdir)  # some file may hold the new contents: the copy is the way back
        raise Failed("partial", f"{code}: {e}; {len(replaced)} file(s) may hold the new contents",
                     rolled_back=False) from e
    if not finish:
        return
    # written: the copy is confirmed, then the journal goes (a stop in between is undone by recovery, which then
    # finds every file as in the copy)
    if done(bdir, journal):
        return
    # the copy can't be confirmed or the journal can't go: a later recovery would undo it. Undone now if possible.
    r = put_back(paths, bdir)
    if not (r["failed"] or r["missing"]) and _quiet(journal.unlink, True):
        raise Failed("write_failed", "the copy or the journal couldn't be recorded; the change was undone")
    promote(bdir)
    raise Failed("partial", "the copy or the journal couldn't be recorded", rolled_back=False)


def done(bdir: Path, journal: Path) -> bool:
    """The operation is complete (written and recorded): its copy is confirmed, then its journal goes. False: one of
    them couldn't be; recover(journal) then undoes the operation, records included."""
    return promote(bdir) and _quiet(journal.unlink, True)


def _put_meta(meta: dict) -> list:
    """The records as they were before the operation. → those that couldn't be put back."""
    bad = []
    for p, b in (meta or {}).items():
        path = Path(p)
        try:
            if b is None:
                IO.unlink(path) if path.exists() else None
            else:
                tmp = path.with_name(path.name + ".sweetspot-tmp")
                IO.write_bytes(tmp, base64.b64decode(b))
                IO.replace(tmp, path)
        except (OSError, ValueError):
            bad.append(p)
    return bad


def back_targets(bdir: Path) -> dict:
    """{path: its copy in bdir, or None if it didn't exist}: commit() targets that put the copy back."""
    man = json.loads(_manifest_of(bdir).read_text())
    return {Path(e["path"]): (bdir / e["backup"] if e.get("existed") else None) for e in man.get("files") or []}


def orphans(folder: Path, min_age_s: float = 3600) -> list:
    """Provisional copies (never confirmed) no journal in folder refers to: taken for an operation that stopped
    before its journal, so before any file was replaced. Older than min_age_s (not one being taken right now).
    [] when any journal there can't be read: nothing can then be shown safe to remove."""
    import time
    refs = set()
    for j in folder.glob("journal*.json"):
        try:
            refs.add(str(Path(json.loads(j.read_text())["copy"])))
        except (OSError, ValueError, KeyError, TypeError):
            return []
    out = []
    for d in folder.iterdir() if folder.is_dir() else []:
        try:
            if d.is_dir() and provisional(d) and str(d) not in refs \
                    and time.time() - (d / PENDING).stat().st_mtime > min_age_s:
                out.append(d)
        except OSError:
            continue
    return out


def set_aside(journal: Path, why: str = "failed") -> Path:
    """A journal that couldn't be recovered: kept for diagnosis (one per failure), never run again."""
    import time
    dst = journal.with_name(f"journal.{why}-{time.strftime('%Y%m%d-%H%M%S')}-{time.monotonic_ns() % 10**6}.json")
    if not _quiet(IO.replace, journal, dst):
        _quiet(journal.unlink, True)
    return dst


WAIT_DAYS = 30  # a journal waiting for a folder that's gone (a card not mounted): set aside after this long


def recover(journal: Path, records: bool = True) -> dict | None:
    """An operation that didn't end: the files still holding what it wrote go back to the copy taken before it, and
    its temporary files go. Never raises. → None (nothing pending) or {"copy", "own_copy", "rolled_back", "clean",
    "waiting", "state", "result"}:
    - rolled_back: no file is left holding what the operation wrote, as far as can be told (a file changed since is
      the player's or the game's; the copy stays for it).
    - clean: every file is as in the copy; only then may the operation's own copy go.
    - waiting: some file's folder is gone (a card not mounted yet): the journal is moved aside as
      journal.waiting-*.json, which doesn't block the game, and recover_waiting() tries it again later.
    Anything else that can't be put back (unreadable journal or file, missing copy, a failed write) sets the journal
    aside: the copy stays, Restore can go back to it.
    The records the journal holds (meta) go back too, once files were replaced. An undo cut short is finished by the
    next recover(): the journal stays until everything is back, and running it again changes nothing. A record
    that can't be put back is a failure: never reported as rolled back.
    records False: a waiting journal tried again; its records went back the first time (later operations may have
    recorded since)."""
    if not journal.exists():
        return None
    try:
        j = json.loads(journal.read_text())
        paths = [Path(p) for p in j["files"]]
        bdir = Path(j["copy"])
        written = j.get("written")
    except (OSError, ValueError, KeyError, TypeError):
        set_aside(journal)
        return {"copy": None, "own_copy": False, "rolled_back": False, "clean": False, "waiting": False,
                "state": "unreadable", "result": {}}
    if j.get("state") == "replacing":
        r = put_back(paths, bdir, written)
    else:  # interrupted while writing its temporary files: no file was replaced
        r = {"restored": [], "as_copy": [str(p) for p in paths], "changed": [], "missing": [], "failed": []}
        for p in paths:
            _quiet(tmp_of(p).unlink, True)
    bad_meta = _put_meta(j.get("meta")) if records and j.get("state") == "replacing" else []
    if bad_meta:
        r["failed"] = r["failed"] + [f"record {p}" for p in bad_meta]
    waiting = bool(r["missing"]) and not r["failed"]
    rolled_back = not (r["failed"] or r["missing"])
    aside = None
    if rolled_back:
        if not _quiet(journal.unlink, True):
            rolled_back = False
            aside = set_aside(journal)
    else:
        aside = set_aside(journal, "waiting" if waiting else "failed")  # (a rename keeps its time: its age)
    if not (rolled_back and not r["changed"]):
        promote(bdir)  # the files may differ from the copy: it stays as a way back
    return {"copy": bdir, "own_copy": bool(j.get("own_copy")), "rolled_back": rolled_back,
            "clean": rolled_back and not r["changed"], "waiting": waiting, "state": j.get("state"), "result": r,
            "aside": str(aside) if aside else None}


def recover_waiting(folder: Path) -> list:
    """Journals waiting for a folder to come back: tried again; set aside for good after WAIT_DAYS."""
    import time
    out = []
    for w in sorted(folder.glob("journal.waiting-*.json")):
        try:
            old = time.time() - w.stat().st_mtime > WAIT_DAYS * 86400
            pending = w.with_name("journal.json")
            if pending.exists():
                continue  # one at a time: the current operation's own journal goes first
            IO.replace(w, pending)
        except OSError:
            continue
        r = recover(pending, records=False)
        if r and r["waiting"] and old and r["aside"]:
            set_aside(Path(r["aside"]))  # waited long enough: the copy stays for Restore
        out.append(r)
    return out
