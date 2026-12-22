"""What an install is: its programs' platform, the folders a native game keeps its settings in, and the program a
non-Steam shortcut opens (docs/design/u4). Reads names and a few header bytes; never writes.
"""
import os
import re
import shlex
import struct
from pathlib import Path

MAX_ENTRIES = 4000  # looked at when telling an install folder's platform
EXE_DEPTH = 4       # <install>/<Project>/Binaries/Linux/<program>
# Names that say nothing about which game it is
GENERIC = {"game", "games", "launcher", "launch", "start", "run", "main", "app", "application", "bin", "client", "linux",
           "windows", "win64", "win32", "x64", "x86", "x8664", "shipping", "release", "build", "data", "default", "demo",
           "beta", "config", "settings", "steam", "epic", "epicgames", "unity", "unity3d", "unityplayer", "unreal",
           "unrealengine", "ue4game", "godot", "gamemaker", "runner", "player", "engine", "proton", "wine", "setup",
           "install", "installer", "update", "updater", "crashhandler", "crashpadhandler", "server", "local", "share",
           "cache", "home", "deck", "user", "applications", "nwjs", "nw", "electron", "java", "python", "mono"}
# Folders that hold many programs or anything of the player's: never one game's own
CONTAINERS = {"games", "juegos", "game", "juego", "downloads", "descargas", "desktop", "escritorio", "documents",
              "documentos", "applications", "aplicaciones", "apps", "programs", "programas", "bin", "roms", "emulation",
              "steam", "common", "homebrew", "media", "mnt", "home", "tmp", "opt", "usr", "music", "videos", "pictures",
              "public", "program files", "program files (x86)", "windows", "system32", "drive_c"}
SHARED = {".config", ".local", ".local/share", ".config/unity3d", ".config/Epic", ".local/share/godot",
          ".local/share/godot/app_userdata"}
_PROGRAM_TAIL = re.compile(r"([-_. ]?(appimage|linux|win64|win32|windows|x86[-_]64|x86|x64|amd64|64|32|shipping|release|sh|exe|bin))+$",
                           re.I)


def norm(name: str) -> str:
    """Letters and digits only, any alphabet, lower case: how two names are compared (whole, never a part)."""
    return "".join(c for c in (name or "").casefold() if c.isalnum())


def _names(*names) -> set:
    return {n for n in map(norm, names) if len(n) >= 3 and n not in GENERIC and not n.isdigit()}


def identities(names, unity=()) -> set:
    """What an install's names say it is; generic ones say nothing."""
    return _names(*names, *(p for _, p in unity))


def inside(path, root) -> bool:
    """path, with every link followed, is root or something in it."""
    try:
        return Path(path).resolve().is_relative_to(Path(root).resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def is_link(path) -> bool:
    """The folder (or file) itself is a link to somewhere else."""
    p = Path(path)
    try:
        return p.resolve() != p.parent.resolve() / p.name
    except (OSError, RuntimeError):
        return True


def own_folder(path, home):
    """The game's own folder that holds a file in the home folder (~/.config/<Game>, ~/.<game>, ~/<Game>,
    ~/Games/<Game>), or the file itself when it's directly in a place every program shares. None: not in home."""
    home = Path(home)
    try:
        parts = Path(path).relative_to(home).parts
    except ValueError:
        return None
    if not parts or ".." in parts:
        return None
    for n in range(1, len(parts)):
        rel = "/".join(parts[:n])
        if rel in SHARED or (n == 3 and rel.startswith(".config/unity3d/")) \
                or (not rel.startswith(".") and parts[n - 1].lower() in CONTAINERS):
            continue  # unity3d/<company> holds several games
        return home / rel
    return home.joinpath(*parts)


def program(path) -> str | None:
    """'native' (an ELF program), 'windows' (PE) or None, by its first bytes."""
    try:
        with open(path, "rb") as f:
            h = f.read(20)
    except OSError:
        return None
    if h[:4] == b"\x7fELF" and len(h) >= 18:
        return "native" if struct.unpack(">H" if h[5] == 2 else "<H", h[16:18])[0] in (2, 3) else None
    return "windows" if h[:2] == b"MZ" else None


def _might_be_program(name: str) -> bool:
    low = name.lower()
    if ".so" in low and re.search(r"\.so(\.|$)", low):
        return False
    return "." not in name or low.endswith((".exe", ".x86_64", ".x86", ".x64", ".bin", ".elf", ".amd64", ".64")) \
        or not re.search(r"\.[a-z]\w{1,4}$", low)


def program_name(name: str) -> str:
    """A program's file name without what only says its platform (umbral.x86_64, Umbral-Linux-Shipping → umbral)."""
    return _PROGRAM_TAIL.sub("", name)


_HELPER = re.compile(r"crash[-_. ]?(handler|report|pad|sender|dump)|^crash$|redist|unins|dotnet|directx", re.I)


def scan(install_dir) -> dict:
    """{"platform": 'native' | 'windows' | None (can't tell), "names": what its programs say it's called, "unity":
    [(company, product)]}. A bounded look at the folder; links aren't followed.
    .NET games ship one Game.exe for every system next to the Linux program that runs it: a Windows program with a
    Linux one of its name says nothing. The only name taken is Unreal's project: a program's own is often its engine's
    or a tool's (love, dosbox), and would lead to that program's folder."""
    out = {"platform": None, "names": set(), "unity": []}
    root = Path(install_dir)
    left, level = MAX_ENTRIES, [root]
    native, windows = set(), set()
    for _ in range(EXE_DEPTH):  # level by level: the programs near the top are seen first, in any directory order
        below = []
        for d in sorted(level):
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError:
                continue
            for e in entries:
                left -= 1
                if left < 0:
                    break
                if e.is_symlink() or _HELPER.search(e.name):
                    continue
                if e.is_dir():
                    below.append(Path(e.path))
                    continue
                if e.name == "app.info" and d.name.endswith("_Data"):
                    try:
                        lines = Path(e.path).read_text(encoding="utf-8", errors="replace").splitlines()
                    except OSError:
                        continue
                    if len(lines) >= 2 and all(_plain(x) for x in lines[:2]):
                        out["unity"].append((lines[0].strip(), lines[1].strip()))
                elif _might_be_program(e.name):
                    kind, name = program(e.path), program_name(e.name)
                    if kind == "windows":
                        windows.add(norm(name))
                    elif kind == "native":
                        native.add(norm(name))
                        if d.name == "Linux" and d.parent.name == "Binaries":
                            out["names"].add(d.parent.parent.name)
        level = below
    if native and not windows - native:
        out["platform"] = "native"
    elif windows and not native:
        out["platform"] = "windows"
    return out


def _plain(name: str) -> bool:
    n = name.strip()
    return bool(n) and n not in (".", "..") and "/" not in n and "\0" not in n


def native_dirs(home, names, unity=()) -> list:
    """The existing folders, in the places native games use, named exactly as the game (see norm()). Only these are
    ever looked into: the home folder and those places are listed, not walked. A folder that is a link to somewhere
    else isn't the game's own."""
    home = Path(home)
    wanted = _names(*names)
    out = []

    def take(parent: Path, match):
        try:
            hits = sorted(e.name for e in os.scandir(parent) if match(e.name) and e.is_dir())
        except OSError:
            return
        for n in hits:
            if not is_link(parent / n) and parent / n not in out:
                out.append(parent / n)
    if wanted:
        for rel in (".config", ".local/share", ".config/Epic", ".local/share/godot/app_userdata"):
            take(home / rel, lambda n: norm(n) in wanted)
        take(home, lambda n: n.startswith(".") and norm(n) in wanted)
    for company, product in unity:
        if _plain(company) and _plain(product):
            take(home / ".config/unity3d" / company, lambda n, p=product: n == p)
    return out


# ------------------------------------------------------------------ non-Steam shortcuts

def _vdf(data: bytes) -> dict:
    """Steam's binary VDF as nested dicts with lower-case keys. A broken file gives what could be read before."""
    i, root = 0, {}
    stack = [root]

    def text():
        nonlocal i
        j = data.index(b"\0", i)
        s, i = data[i:j].decode("utf-8", "replace"), j + 1
        return s
    try:
        while i < len(data) and stack:
            kind = data[i]
            i += 1
            if kind == 8:
                stack.pop()
                continue
            key = text().lower()
            if kind == 0:
                if len(stack) > 8:
                    break
                node = {}
                stack[-1][key] = node
                stack.append(node)
            elif kind == 1:
                stack[-1][key] = text()
            elif kind == 2:
                stack[-1][key] = struct.unpack("<I", data[i:i + 4])[0]
                i += 4
            else:
                break
    except (ValueError, struct.error):
        pass
    return root


def _exe(raw: str) -> str:
    raw = (raw or "").strip()
    return raw[1:].partition('"')[0] if raw.startswith('"') else raw


def picks(options: str) -> str:
    """The part of a shortcut's launch options that tells a store which game to open (an address, --exec="launch X"):
    with another one it opens another game. Any other option (wrappers, variables, -novid) says nothing."""
    try:
        words = shlex.split(options)
    except ValueError:
        words = options.split()
    return " ".join(w for w in words if "://" in w or re.match(r"-{0,2}(exec|launch|launch-game|game-?id|app-?id|run)\b[= ]?", w, re.I))


_cache = {"key": None, "rows": {}}


def shortcuts(steam) -> dict:
    """{app id: {"name", "exe"}} from every account's shortcuts.vdf. exe is None when two accounts disagree."""
    files = sorted((Path(steam) / "userdata").glob("*/config/shortcuts.vdf"))
    key = []
    for f in files:
        try:
            st = f.stat()
            key.append((str(f), st.st_mtime_ns, st.st_size, st.st_ino))
        except OSError:
            pass
    if key == _cache["key"]:
        return _cache["rows"]
    rows = {}
    for f in files:
        try:
            top = _vdf(f.read_bytes()).get("shortcuts")
        except OSError:
            continue
        for s in (top.values() if isinstance(top, dict) else ()):
            if not isinstance(s, dict) or not isinstance(s.get("appid"), int):
                continue
            row = {"name": str(s.get("appname") or ""), "exe": _exe(str(s.get("exe") or "")) or None,
                   "picks": picks(str(s.get("launchoptions") or ""))}
            old = rows.get(s["appid"])
            if old and (old["exe"], old["picks"]) != (row["exe"], row["picks"]):
                row = {"name": old["name"] or row["name"], "exe": None, "picks": ""}
            rows[s["appid"]] = row
    _cache.update(key=key, rows=rows)
    return rows


def in_steam_library(path) -> bool:
    """In a folder Steam installs its own games in (as written, or once links are followed): another install's."""
    return any(re.search(r"/steamapps/common/", str(p), re.I) for p in (path, Path(path).resolve()))


_folders = {"rows": None, "count": {}}


def _program_count(rows: dict) -> dict:
    """{folder: how many shortcuts open a program in it, at any depth}, worked out once per shortcuts file."""
    if _folders["rows"] is not rows:
        count = {}
        for r in rows.values():
            if r.get("exe"):
                try:
                    where = Path(r["exe"]).resolve().parents
                except (OSError, RuntimeError):
                    continue
                for d in where:
                    count[d] = count.get(d, 0) + 1
        _folders.update(rows=rows, count=count)
    return _folders["count"]


_LIBRARY = CONTAINERS | {"steamapps", "steamlibrary", "library", "biblioteca", "prefixes", "compatdata", "isos"}


def _holds_other_games(d: Path, exe: str, name: str) -> bool:
    """Another program is in it, at any depth looked at, or a folder made to hold games: a store's or an emulator's
    folder. When there's too much to look at, it can't be told: yes."""
    left, level = MAX_ENTRIES, [d]
    for depth in range(8):
        below = []
        for x in level:
            try:
                entries = list(os.scandir(x))
            except OSError:
                return True
            for e in entries:
                left -= 1
                if left < 0:
                    return True
                if e.is_dir(follow_symlinks=False):
                    if e.name.lower() in _LIBRARY - {"bin", "common", "game", "public", "media", "music", "videos"}:
                        return True
                    below.append(Path(e.path))
                elif e.is_file() and _might_be_program(e.name) and not _HELPER.search(e.name) and program(e.path) \
                        and Path(e.path) != Path(exe).resolve() \
                        and not (_same_game(program_name(e.name), program_name(Path(exe).name))
                                 or _same_game(program_name(e.name), name) or _same_game(d.name, program_name(e.name))):
                    return True
        if not below:
            return False
        level = below
    return True


def _same_game(folder: str, name: str) -> bool:
    """The folder is named as this ("Celeste", "Celeste v1.4"); generic names say nothing."""
    a, b = norm(folder), norm(name)
    return bool(_names(name)) and (a == b or (len(b) >= 4 and a.startswith(b)) or (len(a) >= 4 and a not in GENERIC
                                                                                   and b.startswith(a)))


def marks(root, folder=None) -> dict:
    """What says a folder is the same one after being renamed or moved within its drive: the inodes from root down to
    `folder`, and those of what root holds. A copy of it, or another folder with its name, has others."""
    root, folder = Path(root), Path(folder or root)
    try:
        chain, d = [], root
        dev = root.stat().st_dev
        for part in ("", *folder.relative_to(root).parts):
            d = d / part
            chain.append(d.stat().st_ino)
        held = {e.name: e.inode() for e in sorted(os.scandir(root), key=lambda e: e.name)[:16]}
    except (OSError, ValueError):
        return {}
    return {"dev": dev, "chain": chain, "held": held}


def same_marks(was: dict | None, now: dict | None) -> bool:
    if not was or not now or was.get("dev") != now.get("dev") or not was.get("chain") or was["chain"] != now.get("chain"):
        return False
    held = was.get("held") or {}  # (the game's updates change some; an inode used again for another folder, all)
    return bool(held) and 2 * sum(now["held"].get(n) == i for n, i in held.items()) >= len(held)


def system_link(p: Path, st) -> bool:
    """A link the system makes again at every mount (SteamOS's old card paths in /run/media): never the player's."""
    return st.st_uid == 0 and str(p).startswith("/run/media/")


def link_times(path, depth: int = 8) -> list:
    """When each link on the way to a path was made, the links it leads through included (its change time: renaming
    or replacing a link renews it)."""
    if depth == 0:
        return [float("inf")]
    out, p = [], Path(path)
    for d in (p, *p.parents):
        try:
            if d.is_symlink():
                st = d.lstat()
                if not system_link(d, st):
                    out.append(st.st_ctime)
                out += link_times(d.parent / os.readlink(d), depth - 1)
        except OSError:
            out.append(float("inf"))
    return out


def shortcut_dir(appid: int, rows: dict, home) -> str | None:
    """The folder of the program a shortcut opens, when everything says it is that game's own (see the design's
    table), else None: named as the program or the shortcut, with no other game or shortcut in it."""
    exe = (rows.get(appid) or {}).get("exe")
    if not exe or not os.path.isabs(exe) or not program(exe) or in_steam_library(exe):
        return None
    d = Path(exe).resolve().parent
    if d.name.lower() in ("linux", "win64", "win32", "wingdk") and d.parent.name.lower() == "binaries":
        d = d.parent.parent  # Unreal: <Project>/Binaries/Linux
    home = Path(home).resolve()
    if home.is_relative_to(d):
        return None
    if d.is_relative_to(home):
        parts = d.relative_to(home).parts
    elif re.match(r"/run/media/|/media/|/mnt/", str(d)) and not os.path.ismount(d):
        parts = d.parts[1:]
    else:
        return None  # a system folder
    if any(p.startswith(".") for p in parts) or d.name.lower() in CONTAINERS:
        return None
    if not (_same_game(d.name, program_name(Path(exe).name)) or _same_game(d.name, rows[appid].get("name") or "")):
        return None
    # another shortcut opens a program in it, or this same one (an emulator with two games): whose settings they
    # are can't be told
    if _program_count(rows).get(d, 0) > 1 or _holds_other_games(d, exe, rows[appid].get("name") or ""):
        return None
    return str(d)


def game_program(appid: int, rows: dict, prefix, wanted: str, title: str, own_id=None) -> str | None:
    """The path of `wanted` (a Windows program's file name) when it is what this shortcut plays: the program it
    opens, or, when it opens something else (a store), the one in its own prefix, if the shortcut is named after the
    game or is the very one the profile was made for (own_id). Never one in a Steam library: that is Steam's edition."""
    row = rows.get(appid) or {}
    exe = row.get("exe")
    low = wanted.lower()
    if exe and Path(exe).name.lower() == low:
        return exe if program(exe) == "windows" and not in_steam_library(exe) else None
    if not exe or not ((norm(title) and norm(title) in norm(row.get("name"))) or appid == own_id):
        return None
    drive, level = Path(prefix) / "drive_c", [Path(prefix) / "drive_c"]
    for _ in range(4):  # C:/<folder>, C:/Program Files/<store>/<folder>...; never Windows' or the user's folders
        below = []
        for d in level:
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError:
                continue
            for e in entries:
                if e.is_symlink():
                    continue
                if e.is_dir():
                    if e.name.lower() not in ("steamapps", "windows", "users", "programdata", "proton_shortcuts"):
                        below.append(Path(e.path))
                elif d != drive and e.name.lower() == low and program(e.path) == "windows":
                    return e.path
        level = below[:400]
    return None
