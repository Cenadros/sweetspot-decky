"""Known settings locations (Ludusavi manifest / PCGamingWiki, MIT license).

Translates the manifest's Windows paths into paths inside the Proton prefix.
The index is generated with tools/build_ludusavi.py.
"""
import glob
import gzip
import json
import os
import re
from pathlib import Path

from . import installs

DATA = Path(__file__).resolve().parent / "data/ludusavi.json.gz"
# Copy refreshed monthly by the "sweetspot-ludusavi" user timer (tools/build_ludusavi.py --out …)
FRESH = Path(os.environ.get("DECKY_PLUGIN_SETTINGS_DIR") or Path.home() / "homebrew/settings/sweetspot") / "ludusavi.json.gz"
_index = None
_stamp = None
MAX_FILES = 40


def _read(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return d if len(d.get("steam", {})) > 1000 else None
    except (OSError, ValueError):
        return None


def _load():
    global _index, _stamp
    try:
        stamp = FRESH.stat().st_mtime
    except OSError:
        stamp = None
    if _index is None or stamp != _stamp:
        _stamp = stamp
        cands = [d for d in (_read(FRESH) if stamp else None, _read(DATA)) if d]
        _index = max(cands, key=lambda d: d.get("v", "")) if cands else {"steam": {}, "names": {}}
    return _index


def version() -> str:
    return _load().get("v", "")


def status() -> dict:
    """What Advanced settings shows: is there an index, which copy and with its licence. Reads files only."""
    idx = _load()
    n = len(idx.get("steam") or {})
    lic = DATA.with_name("ludusavi-manifest.LICENSE")
    fresh = bool(_stamp) and idx is not None and idx.get("v", "") and idx.get("v") == (_read(FRESH) or {}).get("v")
    return {"present": n > 0, "entries": n, "version": idx.get("v", ""), "licence": lic.exists() and lic.stat().st_size > 0,
            "copy": ("refreshed" if fresh else "bundled") if n else None}


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def entries(appid: int, name: str = "") -> list:
    """[[type, path], ...] of settings for a Steam appid or, if not found, by name."""
    idx = _load()
    return idx["steam"].get(str(appid)) or idx["names"].get(norm(name)) or []


def version() -> str:
    return _load().get("v", "")


def _placeholders(prefix: Path, install_dir) -> dict:
    user = prefix / "drive_c/users/steamuser"
    home = Path.home()
    return {
        "<winDocuments>": user / "Documents",
        "<winAppData>": user / "AppData/Roaming",
        "<winLocalAppData>": user / "AppData/Local",
        "<home>": user,
        "<osUserName>": "steamuser",
        "<winPublic>": prefix / "drive_c/users/Public",
        "<winProgramData>": prefix / "drive_c/ProgramData",
        "<winDir>": prefix / "drive_c/windows",
        "<base>": Path(install_dir) if install_dir else None,
        "<root>": home / ".local/share/Steam",
        "<xdgConfig>": None,  # native places: only _native_placeholders() has them
        "<xdgData>": None,
        "<storeUserId>": "*",
    }


def _native_placeholders(install_dir, home=None) -> list:
    """Linux equivalents of the Windows folders (native games: GameMaker, Unity, Godot...)."""
    home = Path(home or Path.home())
    common = {"<home>": home, "<osUserName>": home.name, "<base>": Path(install_dir) if install_dir else None,
              "<root>": home / ".local/share/Steam", "<xdgConfig>": home / ".config",
              "<xdgData>": home / ".local/share", "<storeUserId>": "*", "<winDocuments>": home / "Documents"}
    return [{**common, "<winLocalAppData>": home / ".local/share", "<winAppData>": home / ".config"},
            {**common, "<winLocalAppData>": home / ".config", "<winAppData>": home / ".local/share"}]


def _expand_path(raw: str, ph: dict, prefix=None):
    path = raw
    for k, v in ph.items():
        if k in path:
            if v is None:
                return None
            path = path.replace(k, str(v))
    if "<" in path:
        return None
    if re.match(r"^[A-Za-z]:/", path):
        if prefix is None:
            return None
        path = str(prefix / "drive_c") + path[2:]
    return path


def home_folder(path, appid: int, home):
    """The game's own folder in the home folder that holds this file (see installs.own_folder), or Steam's
    userdata/<account>/<app id>; None when it's a link to somewhere else or isn't the game's."""
    home = Path(home)
    try:
        parts = Path(path).relative_to(home).parts
    except ValueError:
        return None
    if parts[:3] == (".local", "share", "Steam"):
        own = home.joinpath(*parts[:6]) \
            if parts[3:4] == ("userdata",) and parts[5:6] == (str(appid),) and len(parts) > 6 else None
    else:
        own = installs.own_folder(path, home)
    return own if own and not installs.is_link(own) else None


def resolve(prefix: Path, install_dir, appid: int, name: str = "", native: bool = True, home=None) -> dict:
    """{"files": [existing Paths], "patterns": [resolved paths], "registry": [user.reg sections], "homes": [the game's
    own folders in the home folder that hold those files], "exact": {files named one by one, not by their folder}}. native False: a Windows game, whose files are never in the
    home folder's native places."""
    ph = _placeholders(prefix, install_dir)
    natives = _native_placeholders(install_dir, home) if native else []
    files, patterns, registry, exact = [], [], [], set()
    for kind, raw in entries(appid, name):
        if kind == "r":
            m = re.match(r"HKEY_CURRENT_USER/(.+)", raw)
            if m:
                registry.append(m.group(1).replace("/", "\\\\"))
            continue
        cands = []
        if kind == "f":
            cands.append(_expand_path(raw, ph, prefix))
        cands += [_expand_path(raw, n) for n in natives]
        if natives and "<home>/AppData/LocalLow/" in raw:  # Unity on Linux
            cands.append(_expand_path(raw.replace("<home>/AppData/LocalLow/", "<xdgConfig>/unity3d/"), natives[0]))
        for path in dict.fromkeys(c for c in cands if c):
            patterns.append(path)
            for hit in glob.glob(glob.escape(path).replace("[*]", "*")):
                p = Path(hit)
                if p.is_file():
                    files.append(p)
                    exact.add(p)
                elif p.is_dir():
                    for q in sorted(p.rglob("*")):
                        if q.is_file() and q.stat().st_size < 512 * 1024:
                            files.append(q)
                        if len(files) >= MAX_FILES:
                            break
    seen, uniq = set(), []
    for f in files:
        if str(f) not in seen:
            seen.add(str(f))
            uniq.append(f)
    uniq.sort(key=lambda f: -f.stat().st_mtime)
    homes = [d for d in dict.fromkeys(home_folder(f, appid, home or Path.home()) for f in uniq[:MAX_FILES]) if d]
    return {"files": uniq[:MAX_FILES], "patterns": patterns, "registry": registry, "homes": homes, "exact": exact}
