"""Writing a game's settings files: all of them or none, never without a copy of what was there.

One operation (an Optimize, a restore) changes one or more files:

1. preflight(): every folder is writable and has room. Nothing is touched if not.
2. backup(): the files are copied and each copy checked; its manifest is written last, as manifest.pending.json:
   a provisional copy, never listed (never a Restore target) until promote() confirms it, when the operation
   succeeded or when it must stay so Restore can go back to it. If the copy fails its folder goes and nothing is
   written.
3. commit(): every new file is written next to its target first (Temps: a name of this operation's own, made only if nothing has it,
   and known afterwards by its inode and never by its name), then each target is
   replaced. A journal records the operation until it ends, with a fingerprint of each file's old and new contents.
   If a replacement fails, the files already replaced are put back from the copy (rolled back). An operation
   interrupted halfway (the plugin or the console stopped) leaves its journal: recover() puts back only the files that
   still hold what the operation wrote (a file the player changed since is left alone). A journal that can't be
   recovered is set aside (journal.failed.json), so it never blocks the game: the copy stays for Restore.

Two paths that lead to one file (a linked folder, a link to the file, two names of it) are never written in one
operation: each would be written from its own contents, and one would undo the other. It's refused before anything else.

A path that is itself a link is never replaced: the file it led to when the operation was checked is (landings()). That's
noted in the journal, and only that very file is written or put back. A link that leads elsewhere since, or nowhere, is left as
it is, and so is what it leads to.

Two processes of the plugin may be alive at once. Whoever writes a game's files or recovers what was left of a write has the turn (turn())
until it ends: a journal seen with the turn is never one still being written.

Every failure is raised as Failed(code): "same_file", "permission", "no_space", "backup_failed", "write_failed", "file_changed" (it isn't
what the change was worked out from, or what was copied: nothing's written, and it can be tried again) or "partial" (it
failed and the files couldn't all be put back: the copy stays, so Restore can do it) or "busy" (another process has the turn and
doesn't end: nothing was tried). Pure: paths in, files out.
"""
import base64
import contextlib
import errno
import fcntl
import hashlib
import json
import os
import secrets
import shutil
import stat
import time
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
    def write_bytes(path: Path, data: bytes, fd: int | None = None):
        """fd: path, already open (a temporary file just made)."""
        with open(path if fd is None else fd, "wb", closefd=fd is None) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())


def _code(e: OSError, default: str) -> str:
    if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)):
        return "no_space"
    if e.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return "permission"
    return default


TMP_END = ".sweetspot-tmp"


def _is_own(path, ident) -> bool:
    """That name is the very file that was made. ident: [its drive, its inode, when it last changed by the disk's own word]. The inode alone isn't enough:
    a disk gives that of what's deleted to the next file made. Nor does what it holds make up for it: with its change not noted (None: cut short
    before it was), or another, it isn't known to be, and it stays. A link never is."""
    try:
        st = os.lstat(path)
        dev, ino, changed = ident
        return stat.S_ISREG(st.st_mode) and changed is not None and (st.st_dev, st.st_ino, st.st_ctime_ns) == (dev, ino, changed)
    except (OSError, ValueError, TypeError):
        return False


def _idents(own) -> dict:
    """What a journal says of its temporary files, if it's as it's written: {} otherwise, and nothing is taken for its own."""
    ok = isinstance(own, dict) and all(isinstance(v, list) and len(v) == 3 and all(type(n) is int for n in v[:2]) and (v[2] is None or type(v[2]) is int) for v in own.values())
    return own if ok else {}


def sweep(own):
    """The temporary files an operation cut short left: {name: ident}, as it noted them. Whatever else has that name is somebody else's, and
    stays; and so does one that wasn't noted, though it looks like one of SweetSpot's."""
    for t, ident in _idents(own).items():
        if _is_own(t, ident):
            _quiet(IO.unlink, t)


def _nameless(folder: Path) -> int | None:
    """A new file in a folder with no name yet (it goes by itself if nobody gives it one). None: this disk doesn't make them."""
    try:
        return os.open(folder, os.O_TMPFILE | os.O_WRONLY | os.O_CLOEXEC, 0o666)
    except (AttributeError, OSError):
        return None


class Swapped(OSError):
    """Something else took the temporary file's name as it was taking a file's place."""


class Temps:
    """One operation's temporary files, next to what they're to replace. Each is made with no name, noted by its inode, written, and only then given a
    name that nobody has; where that can't be, it's made with such a name, never opened if it's there nor through a link, and noted before anything's
    written. It's kept open till it's used or removed, so its inode can't be another's meanwhile, and it's looked at again before either.
    note(own): keeps {name: ident} (_is_own) where the operation's recovery finds it. must: with no room to note it, nothing new is written; what's being
    put back is all the same."""
    def __init__(self, note=None, must: bool = True):
        self.id, self.own, self.open, self.note, self.must, self.n = secrets.token_hex(8), {}, {}, note, must, 0
        self.folders = {}  # {name: the folder it's in, open}: it's still that one if it's given another name meanwhile

    def _tell(self):
        try:
            if self.note:
                self.note(self.own)
        except OSError:
            if self.must:
                raise

    def _still(self, t) -> bool:
        """That name is the file kept open."""
        return self.took(t, t)

    def took(self, t, dest) -> bool:
        """What was made as t is what's in dest now."""
        try:
            a, b = os.fstat(self.open[str(t)]), os.lstat(dest)
        except (KeyError, OSError):
            return False
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)

    def make(self, dest: Path, src, mode: int | None = None) -> Path:
        """dest's new contents (bytes, or a file to copy with its dates), with dest's permissions, or the copy's if it isn't there."""
        fd = _nameless(dest.parent)
        if fd is not None:
            try:
                return self._make(dest, src, mode, fd, named=False)
            except OSError as e:
                if e.errno not in (errno.EXDEV, errno.ENOENT, errno.EOPNOTSUPP, errno.EPERM):  # (it can't be given a name here: as on the rest)
                    raise
        return self._make(dest, src, mode, None, named=True)

    def _make(self, dest: Path, src, mode: int | None, fd: int | None, named: bool) -> Path:
        name = dest.name if len(os.fsencode(dest.name)) < 150 else ""
        t = dest.with_name(f".{name}.{self.id}-{self.n}{TMP_END}")
        self.n += 1
        try:  # the folder first, and the file in that very one (O_PATH: one that can be written and not listed will do)
            folder = os.open(t.parent, getattr(os, "O_PATH", os.O_RDONLY) | os.O_DIRECTORY | os.O_CLOEXEC)
        except OSError:
            if fd is not None:
                os.close(fd)
            raise
        self.folders[str(t)] = folder
        if named:
            try:
                fd = os.open(t.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, 0o666, dir_fd=folder)
            except OSError:
                self._let_go(t)
                raise
        self.open[str(t)] = fd
        try:
            copied = None if isinstance(src, (bytes, bytearray)) else os.stat(src)
            data = bytes(src) if copied is None else Path(src).read_bytes()
            st = os.fstat(fd)
            self.own[str(t)] = [st.st_dev, st.st_ino, None]
            self._tell()
            IO.write_bytes(t, data, fd)
            if copied is not None:
                _quiet(lambda: [_quiet(os.setxattr, fd, x, os.getxattr(src, x)) for x in os.listxattr(src)] if hasattr(os, "listxattr") else None)
                os.utime(fd, ns=(copied.st_atime_ns, copied.st_mtime_ns))
            if mode is None:
                try:
                    mode = os.stat(dest).st_mode
                except FileNotFoundError:
                    mode = copied and copied.st_mode
            if mode is not None:
                os.fchmod(fd, stat.S_IMODE(mode))
            if not named:
                self._name(fd, t, self.folders[str(t)])
            self.own[str(t)][2] = os.fstat(fd).st_ctime_ns
            self._tell()
        except Exception:
            self._drop(t)
            raise
        return t

    @staticmethod
    def _name(fd: int, t: Path, folder: int):
        """Gives the open file a name, refused if there's anything by it. (With the folder open: without one, Python 3.11 takes /proc's own link for the file.)"""
        os.link(f"/proc/self/fd/{fd}", t.name, src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=True)

    def _drop(self, t):
        """Removes it if it's still there and still itself, and lets it go."""
        if self._still(t):
            _quiet(IO.unlink, t)
        elif self._went_along(t):
            _quiet(lambda: os.unlink(Path(t).name, dir_fd=self.folders[str(t)]))
        self.own.pop(str(t), None)
        self._let_go(t)

    def _went_along(self, t) -> bool:
        """Its folder has another name since, and it's in it, being itself."""
        try:
            a, b = os.fstat(self.open[str(t)]), os.stat(Path(t).name, dir_fd=self.folders[str(t)], follow_symlinks=False)
        except (KeyError, OSError):
            return False
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)

    def _let_go(self, t):
        for held in (self.open, self.folders):
            if (fd := held.pop(str(t), None)) is not None:
                _quiet(os.close, fd)

    def put(self, t: Path, dest: Path):
        """Takes dest's place, being what was made, and dest a name with no link in it."""
        _firm(dest)
        if not self._still(t):
            raise OSError(errno.ESTALE, "the temporary file isn't the one that was made", str(t))
        IO.replace(t, dest)
        # (between looking and replacing there's an instant: it can't be closed, but what came of it isn't called right)
        if not self.took(t, dest):
            raise Swapped(errno.ESTALE, "another file took its place", str(dest))

    def clean(self):
        for t in list(self.open):
            self._drop(t)


def put_one(dest: Path, data: bytes, note=None, mode: int | None = None, must: bool = True):
    """One file's new contents, by itself and with no copy: all of it, or nothing."""
    temps = Temps(note, must)
    try:
        temps.put(temps.make(Path(dest), data, mode), Path(dest))
    finally:
        temps.clean()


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


def _file_of(path: Path):
    """Which file a path leads to, links followed: the file itself if it's there, or where it would be."""
    path = Path(path)
    try:
        st = os.stat(path)
        if st.st_ino:  # (0: that disk doesn't number its files)
            return st.st_dev, st.st_ino
    except (OSError, ValueError):
        pass
    return os.path.realpath(path)  # one that isn't there yet, too: its folder may be reached by two paths


def one_file(paths) -> list:
    """The paths that lead to one same file, each group in the order given: [[path, path...]]. [] when each leads to its own."""
    by: dict = {}
    for p in dict.fromkeys(map(Path, paths)):
        by.setdefault(_file_of(p), []).append(p)
    return [g for g in by.values() if len(g) > 1]


def landing(path: Path) -> Path:
    """The file that's replaced for a path: itself, or the one it leads to if it's a link."""
    return Path(os.path.realpath(path)) if Path(path).is_symlink() else Path(path)


def landings(paths) -> dict:
    """{path: the file that would be replaced for it, with every link followed}, as it is now: taken before an operation is checked, and
    asked for again before writing."""
    return {Path(p): _seat(p) for p in paths}


def _seat(path: Path) -> str:
    """The very name in the very folder that would be replaced, folders' links followed."""
    dest = landing(path)
    return os.path.join(os.path.realpath(dest.parent), dest.name)


def _firm(dest: Path):
    """The name still is the file's own, with no link in it: a folder may have been put behind one just now."""
    if _seat(dest) != str(dest):
        raise OSError(errno.ESTALE, "it leads elsewhere now", str(dest))


def _alike(targets: dict, group: list) -> bool:
    return len({_digest(targets[p]) for p in group}) == 1


def once(targets: dict) -> dict:
    """The targets with each file once, when all the paths that lead to it ask for the very same contents (a copy taken through
    two paths). Those that ask for different ones stay as they are, to be refused."""
    out = dict(targets)
    for group in one_file(targets):
        done = set()
        for p in group if _alike(targets, group) else ():
            if _seat(p) in done:
                del out[p]
            done.add(_seat(p))
    return out


def _each_its_own(targets: dict):
    """No file asked to hold two things, nor written twice in one place. (Two names of one file that are to hold the same are each put back.)"""
    for group in one_file(targets):
        if not _alike(targets, group) or len({_seat(p) for p in group}) < len(group):
            raise Failed("same_file", " and ".join(str(p) for p in group))


def preflight(targets: dict):
    """targets: {path: bytes, a file to copy (Path) or None (remove it)}."""
    _each_its_own(targets)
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


def backup(bdir: Path, paths, meta: dict, real: dict | None = None, was: dict | None = None) -> dict:
    """Copy the files into bdir (a new folder) and check each copy; the manifest last. Raises Failed("backup_failed")
    and leaves nothing behind if any step fails.
    real: landings() of them, as they were checked: that's what is copied, wherever a path leads as it's done. was: {path: what it held
    (bytes; None: it wasn't there) as what's to be written was worked out}; not so any more, and it's refused."""
    created = False
    try:
        bdir.mkdir(parents=True)
        created = True
        man = {**meta, "files": []}
        for i, path in enumerate(paths):
            src, held = Path((real or {}).get(path, path)), None
            entry = {"path": str(path), "existed": src.exists()}
            if entry["existed"]:
                dst = bdir / f"{i}.bak"
                IO.copy2(src, dst)
                held = dst.read_bytes()
                if held != (now := src.read_bytes()):
                    if was is not None and path in was and now != was[path]:
                        raise Failed("file_changed", "saved again as it was copied")
                    raise OSError(errno.EIO, "the copy differs from the file")
                entry["backup"] = dst.name
            if was is not None and path in was and held != was[path]:
                raise Failed("file_changed", "it isn't what the change was worked out from")
            man["files"].append(entry)
        tmp = bdir / "manifest.json.tmp"
        IO.write_bytes(tmp, json.dumps(man, indent=2).encode())
        IO.replace(tmp, bdir / PENDING)
        return man
    except (OSError, Failed) as e:
        if created:
            shutil.rmtree(bdir, ignore_errors=True)
        if isinstance(e, Failed):
            raise
        raise Failed("backup_failed", f"{_code(e, 'io')}: {e}") from e


def _not_copied(bdir: Path, lands: dict) -> str | None:
    """The first of the files that would be replaced (lands: {path: where it really is}) whose copy doesn't hold what's there now: it's the
    way back, by itself or by the player's hand. Gone since, or there since, it isn't either. None: they all do."""
    try:
        held = {e["path"]: e for e in json.loads(_manifest_of(bdir).read_text()).get("files") or []}
    except (OSError, ValueError):
        return bdir.name
    for path, dest in lands.items():
        e = held.get(str(path))
        try:
            if e is None or bool(e.get("existed")) != dest.exists() or e.get("existed") and _digest(bdir / e["backup"]) != _digest(dest):
                return str(path)
        except (OSError, KeyError):
            return str(path)
    return None


def _write_journal(journal: Path, data: dict):
    journal.parent.mkdir(parents=True, exist_ok=True)
    tmp = journal.with_name(journal.name + ".tmp")
    IO.write_bytes(tmp, json.dumps(data).encode())
    IO.replace(tmp, journal)


def put_back(paths, bdir: Path, written: dict | None = None, real: dict | None = None, note=None) -> dict:
    """The files as the copy in bdir has them (a file the copy says didn't exist is removed). Never raises.
    written: {path: fingerprint of what the operation wrote}; a file holding anything else is left as it is.
    → {"restored": [...], "as_copy": [...] (already as in the copy), "changed": [...] (the player or the game
       changed it since), "missing": [...] (its folder is gone: uninstalled, or a card not mounted yet), "failed": [...]}.
    A folder that's gone is never made again.
    real: {path: the file the operation replaced for it, every link followed}. A path that leads elsewhere now is "failed": neither the link
    nor what it leads to is touched, and it isn't said to be undone. Without it (an earlier version's journal, that replaced links): one that's still a link wasn't written, nor is it now.
    Paths that lead to one file whose copies don't agree: nobody knows which is right, and they're all "failed".
    note: Temps', for its own temporary files."""
    temps = Temps(note, must=False)  # (it's never left undone for want of room to note it)
    out = {"restored": [], "as_copy": [], "changed": [], "missing": [], "failed": []}
    try:
        man = json.loads(_manifest_of(bdir).read_text())
    except (OSError, ValueError):
        out["failed"] = [str(p) for p in paths]
        return out
    entries = {e["path"]: e for e in man.get("files") or []}
    unsure = set()
    for group in one_file(paths):
        try:
            if len({_digest(bdir / entries[str(p)]["backup"]) if entries[str(p)].get("existed") else None for p in group}) > 1:
                unsure |= set(group)
        except (OSError, KeyError):
            unsure |= set(group)
    for path in map(Path, paths):
        e = entries.get(str(path))
        if path in unsure:
            out["failed"].append(str(path))
            continue
        try:
            if e is None:
                out["failed"].append(str(path))
                continue
            existed = bool(e.get("existed"))
            if not path.parent.is_dir():
                # a file the operation created, in a folder now gone, is as the copy says: not there
                # (its folder is a link that leads nowhere now, and the file is where it led: that isn't undone)
                out["missing" if existed else "failed" if _elsewhere(path, real) else "as_copy"].append(str(path))
                continue
            old = _digest(bdir / e["backup"]) if existed else None
            at = Path((real or {}).get(str(path)) or path)  # (what was replaced, by that name: a link may lead elsewhere for a moment)
            cur = _current(at)
            if cur == "unreadable":
                out["failed"].append(str(path))
            elif _elsewhere(path, real):
                out["failed"].append(str(path))  # what the operation replaced isn't what's here: it may still hold what was written
            elif cur == old:
                out["as_copy"].append(str(path))
            elif written is not None and cur != written.get(str(path)):
                out["changed"].append(str(path))  # not what the operation wrote: nothing of it to undo here
            else:
                dest = at if real and real.get(str(path)) else Path(_seat(path))
                if existed:
                    _firm(dest)
                    temps.put(temps.make(dest, bdir / e["backup"]), dest)
                else:
                    _firm(dest)
                    IO.unlink(dest)
                out["restored"].append(str(path))
        except OSError as e:
            out["failed"].append(str(path))
            if isinstance(e, Swapped):
                out["swapped"] = True
        finally:
            temps.clean()
    return out


def _elsewhere(path: Path, real: dict | None) -> bool:
    """The path doesn't lead to the file the operation replaced for it, or it isn't known that it does."""
    if real is None or str(path) not in real:
        return path.is_symlink()
    return _seat(path) != real[str(path)]


def _owner() -> dict:
    """Who is writing: this boot of the machine and this process (a journal of another live process of the plugin
    may be a write still in progress, after a reload)."""
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot = None
    return {"boot": boot, "pid": os.getpid()}


TURN_WAIT = 20  # seconds to wait for another process's write: it takes well under one, unless its disk doesn't answer


@contextlib.contextmanager
def turn(folder: Path, wait: float | None = None, stop=None):
    """One at a time with that game's copies and journal, among processes too: waits for whoever has it. The system lets it go if its process
    stops, however it does. It's the folder itself that's locked: there's no file to make (there may be no room), nor any left. Raises OSError, or Failed("busy") after TURN_WAIT: a write that never ends doesn't keep everybody else waiting.
    wait: seconds, instead of TURN_WAIT. stop(): what's waited for no longer makes sense (the game was opened, or it's another's): asked about once a
    second as it waits, and once more when its turn comes after waiting; then it's "busy" too.
    Not to be asked for by who has it, nor with the records' lock held (it's taken inside)."""
    until, look, waited = time.monotonic() + (TURN_WAIT if wait is None else wait), 0.0, False
    while True:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    waited, now = True, time.monotonic()
                    if now >= until:
                        raise Failed("busy", str(folder)) from None
                    if stop and now >= look:
                        if stop():
                            raise Failed("busy", f"{folder}: no longer waited for") from None
                        look = time.monotonic() + 1
                    time.sleep(0.05)
            try:
                same = os.path.samestat(os.fstat(fd), os.stat(folder))
            except FileNotFoundError:
                same = False
            if same and waited and stop and stop():
                raise Failed("busy", f"{folder}: no longer waited for")
            if same:  # (put away meanwhile with the game it was of, and another in its place: that one's)
                yield
                return
        finally:
            os.close(fd)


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
           finish: bool = True, real: dict | None = None, keys: dict | None = None):
    """Write targets ({path: bytes, Path to copy, or None to remove}) all or none. bdir: the copy of their current
    state (backup()). own_copy: bdir was taken for this operation (recover() may remove it once rolled back).
    Raises only Failed: rolled_back True means every file is as before (the copy can go), False that some file may
    hold what was written (the copy must stay).
    meta: {path: bytes or None (absent)} of the caller's records as they were before the operation: put back by
    recover() with the files, so files and records always tell the same story.
    real: landings() of the targets as they were checked: only those files are written. Not so any more: refused ("outside").
    keys: {path: what's being written in it}, the caller's own: kept in the journal, and recover() gives it back.
    finish False: once written the journal stays, for the caller to record the operation and then call done(); a
    stop in between is undone by recover(), records included."""
    _each_its_own(targets)  # again: a folder may have become a link while the copy was made
    if real is not None and landings(targets) != real:
        raise Failed("outside", "a path leads elsewhere since it was checked")
    # written by those names, with no link left in them: one made to lead elsewhere from now on takes nothing with it
    lands = {p: Path(d) for p, d in (real or landings(targets)).items()}
    paths = list(targets)
    if (bad := _not_copied(bdir, lands)) is not None:
        raise Failed("file_changed", f"{bad}: the copy isn't of what would be replaced")
    noted = {str(p): str(d) for p, d in lands.items()}
    started, state, removing = [], "staging", None

    def note(own: dict):
        _write_journal(journal, {**record, "state": state, "temps": {**record.get("temps", {}), **own}})
    temps, made = Temps(note), {}
    try:
        record = {"copy": str(bdir), "own_copy": own_copy, "files": [str(p) for p in paths], "owner": _owner(),
                  "written": {str(p): _digest(src) for p, src in targets.items()}, "real": noted,
                  "meta": _b64(meta), **({"keys": keys} if keys else {})}
        _write_journal(journal, {**record, "state": "staging"})
        for path, src in targets.items():
            if src is not None:
                lands[path].parent.mkdir(parents=True, exist_ok=True)
                _firm(lands[path])
                made[path] = temps.make(lands[path], src)
        state, record["temps"] = "replacing", dict(temps.own)
        _write_journal(journal, {**record, "state": state})
        for path, src in targets.items():
            started.append(path)
            _firm(lands[path])
            if src is not None:
                temps.put(made[path], lands[path])
            elif lands[path].exists():
                removing = path
                IO.unlink(lands[path])
    except OSError as e:
        code = _code(e, "write_failed")
        # the last one failed: os.replace and unlink either happen or not, it holds what it had (or what was written, if the disk said no after doing it)
        last = started[-1] if started else None
        did = last is not None and (temps.took(made[last], lands[last]) if last in made else last == removing and not os.path.lexists(lands[last]))
        replaced = started if did else started[:-1]
        r = put_back(replaced, bdir, real=noted, note=note) if replaced else {}
        back = not (r.get("failed") or r.get("missing") or isinstance(e, Swapped))  # (what's in that one now is somebody else's)
        temps.clean()
        if back and _quiet(journal.unlink, True):
            raise Failed(code, str(e)) from e
        promote(bdir)  # some file may hold the new contents: the copy is the way back
        if isinstance(e, Swapped) or r.get("swapped"):  # no later recovery goes by what's in there: it may hold the very same, and it's still somebody else's
            set_aside(journal, "swapped")
        raise Failed("partial", f"{code}: {e}; {len(replaced)} file(s) may hold the new contents",
                     rolled_back=False) from e
    except BaseException:
        for t in list(temps.open):
            temps._let_go(t)
        raise
    temps.clean()
    if not finish:
        return
    # written: the copy is confirmed, then the journal goes (a stop in between is undone by recovery, which then
    # finds every file as in the copy)
    if done(bdir, journal):
        return
    # the copy can't be confirmed or the journal can't go: a later recovery would undo it. Undone now if possible.
    r = put_back(paths, bdir, real=noted, note=note)
    if not (r["failed"] or r["missing"]) and _quiet(journal.unlink, True):
        raise Failed("write_failed", "the copy or the journal couldn't be recorded; the change was undone")
    promote(bdir)
    if r.get("swapped"):
        set_aside(journal, "swapped")
    raise Failed("partial", "the copy or the journal couldn't be recorded", rolled_back=False)


def done(bdir: Path, journal: Path) -> bool:
    """The operation is complete (written and recorded): its copy is confirmed, then its journal goes. False: one of
    them couldn't be; recover(journal) then undoes the operation, records included."""
    return promote(bdir) and _quiet(journal.unlink, True)


def _b64(d: dict) -> dict:
    return {str(p): None if b is None else base64.b64encode(b).decode() for p, b in (d or {}).items()}


def _unb64(v):
    return None if v is None else base64.b64decode(v.encode(), validate=True)


def recorded(journal: Path, after: dict, before: dict | None = None):
    """The operation's records as it is about to write them ({path: bytes or None}), kept in its journal before any
    of them is written: recovery then undoes only what still holds them, never what was written to the records since
    (a goal, an FPS limit, a cancelled queue). A journal without them: the operation wrote no record, and recovery
    leaves the records alone. before: as they are right then, instead of as they were when it began: what others wrote to them in between isn't undone."""
    j = json.loads(journal.read_text())
    _write_journal(journal, {**j, "meta_after": _b64(after), **({} if before is None else {"meta": _b64(before)})})


def unrecorded(journal: Path):
    """None of what recorded() noted was written."""
    def forget():
        j = json.loads(journal.read_text())
        if "meta_after" in j:
            _write_journal(journal, {k: v for k, v in j.items() if k != "meta_after"})
    with contextlib.suppress(OSError, ValueError):  # (then recovery compares them one by one)
        forget()


_ABSENT = object()


def _merge(before: bytes | None, after: bytes | None, cur: bytes | None):
    """The record with this operation's changes undone and anything changed since kept. → (bytes or None (absent),
    kept_later: bool) or None when it can't be told (not JSON objects): left as it is."""
    def obj(b):
        if b is None:
            return {}
        v = json.loads(b)
        if not isinstance(v, dict):
            raise ValueError("not an object")
        return v
    try:
        B, A, C = obj(before), obj(after), obj(cur)
    except ValueError:
        return None
    out, kept = dict(C), False
    for k in set(A) | set(B):
        if C.get(k, _ABSENT) == A.get(k, _ABSENT):
            if k in B:
                out[k] = B[k]
            else:
                out.pop(k, None)
        elif A.get(k, _ABSENT) != B.get(k, _ABSENT):
            kept = True  # changed by the operation, then again since: the later value stays
    if before is None and not out:
        return None, kept
    return (before if out == B else json.dumps(out).encode()), kept


def _put_meta(meta: dict, after: dict | None) -> tuple:
    """The records as they were before the operation, keeping what was written to them since. after: as the
    operation wrote them. → (records that couldn't be put back, records where a later change was kept)."""
    bad, kept = [], []
    for p, b in (meta or {}).items():
        path = Path(p)
        try:
            before = _unb64(b)
            try:
                cur = path.read_bytes()
            except FileNotFoundError:
                cur = None
            if cur == before:
                continue
            if p not in after:
                continue  # not written by the operation
            aft = _unb64(after[p])
            if cur == aft:
                target = before
            else:
                m = _merge(before, aft, cur)
                if m is None:
                    kept.append(p)
                    continue
                target, later = m
                if later:
                    kept.append(p)
            if target is None:
                if path.exists():
                    IO.unlink(path)
            else:
                tmp = path.with_name(path.name + ".sweetspot-tmp")
                IO.write_bytes(tmp, target)
                IO.replace(tmp, path)
        except (OSError, ValueError, TypeError, AttributeError):
            bad.append(p)
    return bad, kept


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


def recover(journal: Path, records=None) -> dict | None:
    """An operation that didn't end: the files still holding what it wrote go back to the copy taken before it, and
    its temporary files go. Never raises. → None (nothing pending) or {"copy", "own_copy", "rolled_back", "clean",
    "waiting", "state", "result"}:
    - rolled_back: no file is left holding what the operation wrote, as far as can be told (a file changed since is
      the player's or the game's; the copy stays for it).
    - clean: every file is as in the copy; only then may the operation's own copy go.
    - waiting: some file's folder is gone (a card not mounted yet): the journal is moved aside as
      journal.waiting-*.json, which doesn't block the game, and recover_waiting() tries it again later (given_up: it won't any more; waited: it's one of those).
    - keys: commit()'s.
    Anything else that can't be put back (unreadable journal or file, missing copy, a failed write) sets the journal
    aside: the copy stays, Restore can go back to it.
    The records the journal holds (meta) go back too, once the files are back: only what the operation wrote to
    them (meta_after; without it the operation wrote none, and they're left alone) is undone, anything written
    since is kept (like a file the player changed: not clean). An undo cut short is finished by the next recover():
    the journal stays until everything is back, and running it again changes nothing. A record that can't be put
    back is a failure: never reported as rolled back.
    records(): the turn of whoever changes the records, a context manager, held only while they go back. One that doesn't come (OSError) is one of those failures."""
    if not journal.exists():
        return None
    try:
        j = json.loads(journal.read_text())
        paths = [Path(p) for p in j["files"]]
        bdir = Path(j["copy"])
        written = j.get("written")
        meta, meta_after, real = j.get("meta") or {}, j.get("meta_after"), j.get("real")
        for d in (written, meta, meta_after, real):  # a journal not as written: never acted on
            if d is not None and not (isinstance(d, dict) and all(
                    isinstance(k, str) and (v is None or isinstance(v, str)) for k, v in d.items())):
                raise TypeError("malformed journal")
        temps = _idents(j.get("temps"))  # (as it isn't written, nothing is known to be its own: the rest goes on)
    except (OSError, ValueError, KeyError, TypeError):
        aside = set_aside(journal)
        return {"aside": str(aside), "copy": None, "own_copy": False, "rolled_back": False, "clean": False, "waiting": False,
                "state": "unreadable", "result": {}}
    if j.get("state") == "replacing":
        r = put_back(paths, bdir, written, real, lambda own: _write_journal(journal, {**j, "temps": {**temps, **own}}))
    else:  # interrupted while writing its temporary files: no file was replaced
        r = {"restored": [], "as_copy": [str(p) for p in paths], "changed": [], "missing": [], "failed": []}
    sweep(temps)
    # the records go back once the files are back (or the player's): never while a file still holds what was
    # written and can't be put back, so files and records keep telling the same story
    if j.get("state") == "replacing" and meta_after is not None and not (r["failed"] or r["missing"]):
        try:
            with records() if records else contextlib.nullcontext():
                bad_meta, kept = _put_meta(meta, meta_after)
        except OSError:
            bad_meta, kept = list(meta), []
        r["failed"] = r["failed"] + [f"record {p}" for p in bad_meta]
        r["changed"] = r["changed"] + [f"record {p}" for p in kept]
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
            "clean": rolled_back and not r["changed"], "waiting": waiting, "state": j.get("state"), "result": r, "keys": j.get("keys"),
            "aside": str(aside) if aside else None}


def recover_waiting(folder: Path, records=None) -> list:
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
        r = recover(pending, records)
        if r:
            r["waited"] = True
        if r and r["waiting"] and old and r["aside"]:
            r.update(given_up=True, aside=str(set_aside(Path(r["aside"]))))  # waited long enough: the copy stays for Restore
        out.append(r)
    return out
