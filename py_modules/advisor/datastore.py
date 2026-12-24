"""Version of SweetSpot's saved data, and the migrations that bring it up to date after an update.

The data lives outside the plugin folder (Decky's settings and runtime folders), so it survives updates, but a new
version may need it in another shape. `data_version.json` in the settings folder records the shape it is in:

    {"v": 1, "by": "0.1.0"}     v: data version; by: the plugin version that last migrated it

On start, `migrate()` runs, in order, every step newer than the recorded version. Before the first step it keeps a
copy of both folders (without the graphics backups, which are already copies) in the runtime folder's
`migrations/`: one per starting version (a retry reuses it, so the copy is always of the data before any step
touched it), the last KEEP_SNAPSHOTS of them. A step that raises stops the run without moving the version on, so
it is tried again on the next start: steps must be safe to run twice, and must not raise for one bad record (log
it and go on), or every later version stays blocked. Data newer than this plugin (an older release installed over
a newer one) is left untouched.
"""
import json
import os
import tarfile
import time
from pathlib import Path
from typing import Callable

VERSION_FILE = "data_version.json"
SNAPSHOTS = "migrations"
KEEP_SNAPSHOTS = 3
# Not copied into a snapshot: the graphics backups (copies already), the downloadable settings-location index
# and older snapshots
SKIP = {"backups", SNAPSHOTS, "ludusavi.json.gz"}
NEVER = "install_mark"  # nor what starts like this: this installation's mark, or one half made, never leaves it


def read_version(settings: Path) -> int | None:
    """The recorded data version; None when there is none (a fresh install or data from before versioning)."""
    try:
        return int(json.loads((settings / VERSION_FILE).read_text())["v"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_version(settings: Path, v: int, by: str) -> None:
    settings.mkdir(parents=True, exist_ok=True)
    tmp = settings / (VERSION_FILE + ".tmp")
    with open(tmp, "w") as f:  # on disk before the rename: a power cut must not leave it empty
        f.write(json.dumps({"v": v, "by": by}))
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(settings / VERSION_FILE)


def has_data(settings: Path, runtime: Path) -> bool:
    """Any file saved by an earlier install (empty folders, made on start, and the version file don't count)."""
    for d in (settings, runtime):
        if d.is_dir() and any(p.is_file() and not p.name.startswith(VERSION_FILE) and SNAPSHOTS not in p.relative_to(d).parts
                              for p in d.rglob("*")):
            return True
    return False


def _snapshots(runtime: Path) -> list[Path]:
    return sorted((runtime / SNAPSHOTS).glob("*.tar.gz"), key=lambda p: p.stat().st_mtime)


def snapshot(settings: Path, runtime: Path, tag: str) -> Path:
    """A .tar.gz of both folders in runtime/migrations/, keeping the newest KEEP_SNAPSHOTS. A file that can't be
    read is left out rather than failing the copy; the archive only appears once it is complete."""
    out_dir = runtime / SNAPSHOTS
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}.tar.gz"
    tmp = out.with_name(out.name + ".tmp")
    try:
        with tarfile.open(tmp, "w:gz") as tar:
            for name, d in (("settings", settings), ("runtime", runtime)):
                if not d.is_dir():
                    continue
                for p in sorted(d.rglob("*")):
                    rel = p.relative_to(d)
                    if rel.parts[0] in SKIP or rel.parts[0].startswith(NEVER) or p.is_dir() and not p.is_symlink():
                        continue
                    try:
                        tar.add(p, arcname=f"{name}/{rel}", recursive=False)
                    except OSError:
                        pass  # unreadable or gone meanwhile: the rest still gets copied
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    for old in _snapshots(runtime)[:-KEEP_SNAPSHOTS]:
        old.unlink(missing_ok=True)
    return out


def migrate(settings: Path, runtime: Path, steps: list[Callable[[], None]], by: str,
            log: Callable[[str], None] = print) -> int:
    """Brings the data up to len(steps); returns the data version it ends at. steps[0] takes it to 1, and so on."""
    latest = len(steps)
    cur = read_version(settings)
    if cur is None:
        if not has_data(settings, runtime):
            write_version(settings, latest, by)  # fresh install: nothing to migrate
            return latest
        cur = 0  # data from before versioning: every step runs
    if cur > latest:
        log(f"Data version {cur} is newer than this SweetSpot ({latest}): left as it is")
        return cur
    if cur == latest:
        return cur
    try:
        # one copy per starting version: a retry after a failed step keeps the copy from before any step ran
        prev = [p for p in _snapshots(runtime) if p.name.endswith(f"-v{cur}.tar.gz")] if (runtime / SNAPSHOTS).is_dir() else []
        snap = prev[-1] if prev else snapshot(settings, runtime, f"v{cur}")
        log(f"Data v{cur} → v{latest}: copy kept in {snap}")
    except Exception as e:  # noqa: BLE001
        log(f"Data v{cur} → v{latest}: no copy could be made ({e}); not migrating")
        return cur
    for v in range(cur + 1, latest + 1):
        try:
            steps[v - 1]()
        except Exception as e:  # noqa: BLE001 — any failure stops here and is retried next start
            log(f"Data migration to v{v} failed: {e}")
            return v - 1
        write_version(settings, v, by)
        log(f"Data migrated to v{v}")
    return latest
