"""Version of SweetSpot's saved data, and the migrations that bring it up to date after an update.

The data lives outside the plugin folder (Decky's settings and runtime folders), so it survives updates, but a new
version may need it in another shape. `data_version.json` in the settings folder records the shape it is in:

    {"v": 1, "by": "0.1.0"}     v: data version; by: the plugin version that last migrated it

On start, `migrate()` runs, in order, every step newer than the recorded version. Before the first step it keeps a
copy of both folders (without the graphics backups, which are already copies) in the runtime folder's
`migrations/`, the last KEEP_SNAPSHOTS of them. A step that fails stops the run without moving the version on,
so it is tried again on the next start: steps must be safe to run twice. Data newer than this plugin (an older
release installed over a newer one) is left untouched.
"""
import json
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


def read_version(settings: Path) -> int | None:
    """The recorded data version; None when there is none (a fresh install or data from before versioning)."""
    try:
        return int(json.loads((settings / VERSION_FILE).read_text())["v"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_version(settings: Path, v: int, by: str) -> None:
    settings.mkdir(parents=True, exist_ok=True)
    tmp = settings / (VERSION_FILE + ".tmp")
    tmp.write_text(json.dumps({"v": v, "by": by}))
    tmp.replace(settings / VERSION_FILE)


def has_data(settings: Path, runtime: Path) -> bool:
    """Any file saved by an earlier install (empty folders, made on start, and the version file don't count)."""
    for d in (settings, runtime):
        if d.is_dir() and any(p.is_file() and p.name != VERSION_FILE and SNAPSHOTS not in p.relative_to(d).parts
                              for p in d.rglob("*")):
            return True
    return False


def snapshot(settings: Path, runtime: Path, tag: str) -> Path:
    """A .tar.gz of both folders in runtime/migrations/, keeping the newest KEEP_SNAPSHOTS."""
    out_dir = runtime / SNAPSHOTS
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{tag}.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        for name, d in (("settings", settings), ("runtime", runtime)):
            if not d.is_dir():
                continue
            for p in sorted(d.iterdir()):
                if p.name not in SKIP:
                    tar.add(p, arcname=f"{name}/{p.name}")
    for old in sorted(out_dir.glob("*.tar.gz"))[:-KEEP_SNAPSHOTS]:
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
        snap = snapshot(settings, runtime, f"v{cur}")
        log(f"Data v{cur} → v{latest}: copy kept in {snap}")
    except OSError as e:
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
