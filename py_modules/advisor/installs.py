"""What an install is: its programs' platform, the folders a native game keeps its settings in, and the program a
non-Steam shortcut opens (docs/design/u4). Reads names and a few header bytes; never writes.
"""
import hashlib
import json
import os
import re
import shlex
import struct
import sys
import threading
import time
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

def _vdf(data: bytes) -> tuple:
    """(Steam's binary VDF as nested dicts with lower-case keys, whether it is whole). Whole: every record and the file
    itself are closed and nothing follows; a file cut anywhere, also between two records, isn't."""
    i, root = 0, {}
    stack = [root]

    def text():
        nonlocal i
        j = data.index(b"\0", i)
        s, i = data[i:j].decode("utf-8", "surrogateescape"), j + 1
        return s
    try:
        while i < len(data) and stack:
            kind = data[i]
            i += 1
            if kind == 8:
                stack.pop()
                continue
            key = text().lower()
            if kind == 0 and len(stack) <= 8 and key not in stack[-1]:
                node = {}
                stack[-1][key] = node
                stack.append(node)
            elif kind == 1:
                stack[-1][key] = text()
            elif kind == 2:
                stack[-1][key] = struct.unpack("<I", data[i:i + 4])[0]
                i += 4
            else:
                return root, False
    except (ValueError, struct.error):
        return root, False
    return root, not stack and i == len(data) and isinstance(root.get("shortcuts"), dict)


def _exe(raw: str) -> tuple:
    """(program, its own arguments) of a shortcut's target."""
    raw = (raw or "").strip()
    if raw.startswith('"'):
        exe, _, rest = raw[1:].partition('"')
        return exe, rest.strip()
    if " " in raw and not os.path.exists(raw):  # not quoted: the program is the shortest start that is a file
        for m in re.finditer(" ", raw):
            if os.path.isfile(raw[:m.start()]):
                return raw[:m.start()], raw[m.end():].strip()
    return raw, ""


# Options that tell a launcher which game to open, compared without dashes or separators (--game-id, -gameid, --game_id)
_SELECTS = {"exec", "launch", "launchgame", "launchid", "launchproduct", "applaunch", "game", "gameid", "gamename", "gid",
            "app", "appid", "appname", "applicationid", "run", "rungame", "rungameid", "runid", "play", "playgame", "start", "startgame",
            "open", "opengame", "title", "titleid", "product", "productid", "productcode", "command", "gamepath", "rom", "uplayid",
            "id", "slug"}


# What is known to say nothing about the game, in the exact form it is known. Anything that doesn't fit whole, and
# doesn't name a game (_SELECTS), is unsure: never assumed.
# Programs that run another one: {name: {option: how many words follow it}}; "" how many numbers of its own it takes
_WRAPPERS = {
    "mangohud": {"--dlsym": 0}, "gamemoderun": {}, "switcherooctl": {}, "prime-run": {}, "obs-gamecapture": {}, "lsfg": {}, "fgmod": {},
    "game-performance": {}, "env": {}, "strangle": {"": 1}, "nice": {"-n": 1}, "taskset": {"": 1, "-c": 1},
    "gamescope": {**dict.fromkeys(("-w", "-h", "-W", "-H", "-r", "-o", "-m", "-S", "-F", "-s", "-O", "-T", "-C", "--nested-width", "--nested-height",
                                   "--output-width", "--output-height", "--nested-refresh", "--nested-unfocused-refresh", "--max-scale",
                                   "--scaler", "--filter", "--sharpness", "--fsr-sharpness", "--framerate-limit", "--prefer-output",
                                   "--default-touch-mode", "--hide-cursor-delay", "--hdr-sdr-content-nits", "--hdr-itm-target-nits",
                                   "--backend"), 1),
                  **dict.fromkeys(("-f", "-b", "-g", "-e", "-U", "-n", "-Y", "--fullscreen", "--borderless", "--grab", "--steam", "--rt",
                                   "--adaptive-sync", "--hdr-enabled", "--hdr-itm-enable", "--immediate-flips", "--mangoapp", "--expose-wayland",
                                   "--force-grab-cursor", "--force-windows-fullscreen", "--force-composition"), 0)},
}
_WRAPPER_VALUE = re.compile(r"(-?\d[\d.,:x-]*|0x[\da-f]+|fsr|nis|linear|nearest|pixel|integer|auto|fit|fill|stretch|wayland|sdl|drm|headless|"
                            r"eDP-\d|HDMI-A-\d|DP-\d)$", re.I)
_TUNING = re.compile(r"(PROTON_|DXVK_|VKD3D_|MANGOHUD|RADV_|MESA_|SDL_|LSFG_|GAMESCOPE_|ENABLE_|DISABLE_|VK_|AMD_|__GL|__NV|OBS_VK|"
                     r"WINE_FULLSCREEN_)\w*$|(WINEDLLOVERRIDES|WINEESYNC|WINEFSYNC|WINENTSYNC|WINEDEBUG|LANG|LC_ALL|HOST_LC_ALL|TZ|DRI_PRIME|"
                     r"PULSE_LATENCY_MSEC|SteamDeck|mesa_glthread|vblank_mode)$")
_NAMES_ONE = re.compile(r"(^|_)(\w*ID|GAME\w*|APP\w*|TITLE|ROM|PREFIX|PFX|EXE\w*|LAUNCH\w*|RUN\w*|PROFILE|PATH|DIR|FILE|CMD|COMMAND)(_|$)")
_TUNING_ANYWAY = {"ENABLE_GAMESCOPE_WSI", "SDL_GAMECONTROLLERCONFIG", "PROTON_LOG_DIR", "DXVK_STATE_CACHE_PATH", "DXVK_LOG_PATH",
                  "DXVK_CONFIG_FILE", "MANGOHUD_CONFIGFILE", "VK_ICD_FILENAMES"}
_FLAGS = {"novid", "nosplash", "nointro", "nointros", "skipintro", "skipintros", "nolauncher", "skiplauncher", "nologo", "nostartupmovies",
          "dx9", "dx10", "dx11", "dx12", "d3d9", "d3d11", "d3d12", "vulkan", "opengl", "gl", "glcore", "forced3d11", "forced3d12",
          "forcevulkan", "forceopengl", "forceglcore", "sm4", "sm5", "sm6", "windowed", "window", "fullscreen", "borderless", "noborder",
          "popupwindow", "windowedfullscreen", "screenfullscreen", "high", "nojoy", "nosound", "useallavailablecores", "novsync", "vsync",
          "forcenovsync", "console", "batch", "nogui", "fs", "f"}
# {option: how many numbers it takes at most}
_NUMBERS = {**dict.fromkeys(("w", "h", "width", "height", "resx", "resy", "screenwidth", "screenheight", "screenfullscreen", "screenquality",
                             "refresh", "refreshrate", "freq", "hz", "fps", "fpsmax", "maxfps", "framerate", "threads", "dxlevel", "monitor",
                             "vsync"), 1), "res": 2, "resolution": 2}
_CONFIG_EXT = {"cfg", "ini", "conf", "config", "json", "xml", "log", "txt", "yml", "yaml", "toml", "vdf", "so", "dll"}
_NUMBER = re.compile(r"\d+([.x:]\d+)*$", re.I)


def _names_file(w: str) -> bool:
    """A path, or a file name with an extension, that isn't a settings or log file: what's opened (a ROM, a .jar)."""
    if re.search(r"[\[\]=]", w):  # a setting (-ini:Engine:[/Script/X]:a=0)
        return False
    ext = re.search(r"\.([A-Za-z][A-Za-z0-9]{1,4}|7z)$", w)
    if ext:
        return ext.group(1).lower() not in _CONFIG_EXT
    return "/" in w.strip("/") or "\\" in w


def picks(options: str, target: str = "") -> tuple:
    """(says, unsure): digests of what a shortcut's own arguments (`target`) and its launch options say about the game
    its program opens; "" when nothing.
    - says: the value of an option or a variable that names a game (_SELECTS: --game-id x, --exec "launch X",
      GAME_ID=1), an address (store://...), a file that isn't a settings one, or a plain word right after the program.
      Another one is another game.
    - unsure: everything else that isn't known to say nothing (tuning variables, wrappers, video options). Another one
      may be another game: what depends on which game it is waits until that's confirmed.
    The text is never returned or kept: it may hold the player's own data."""
    if len(options) + len(target) > 8192:
        return _digest([["whole", target, options]]), ""

    def split(t):
        try:
            return shlex.split(t)
        except ValueError:
            return t.split()
    words = split(re.sub(r"%command%(?=[;&|])", "%command% ", options))
    cut = words.index("%command%") if "%command%" in words else 0
    before, args = words[:cut], split(target) + words[cut + ("%command%" in words):]
    says, unsure = [], []

    is_var = re.compile(r"[A-Za-z_]\w*=").match

    def variable(w):
        name, _, value = w.partition("=")
        if re.sub(r"[^a-z0-9]", "", name.lower()) in _SELECTS:
            says.append(["variable", w])
        elif name == "LD_PRELOAD" and all(".so" in x for x in value.split(":") if x):
            pass
        elif not _TUNING.match(name) or (name not in _TUNING_ANYWAY and _NAMES_ONE.search(name.upper())):
            unsure.append(["variable", w])

    def wrapped(k):
        """Past one known wrapper and its known options, from words[k]; None when it isn't one."""
        name = Path(before[k]).name.lower()
        takes = _WRAPPERS.get(name)
        if takes is None:
            return None
        k += 1
        if name == "switcherooctl" and before[k:k + 1] == ["launch"]:
            k += 1
        while k < len(before) and before[k].startswith("-") and before[k] != "--":
            opt, joined, given = before[k].partition("=")
            m = re.match(r"(-n)-?\d+$", opt) if name == "nice" else None
            if m:
                k += 1
            elif opt not in takes or (joined and not takes[opt]):
                return None
            elif not takes[opt]:
                k += 1
            else:
                value = given if joined else (before[k + 1:k + 2] or [""])[0]
                if not _WRAPPER_VALUE.match(value):
                    return None
                k += 1 if joined else 2
        own = takes.get("", 0)
        while own and k < len(before) and re.match(r"(0x)?[\da-f,-]+$", before[k], re.I):
            k, own = k + 1, own - 1
        return k + 1 if before[k:k + 1] == ["--"] else k
    k = 0
    while k < len(before):  # variables and known wrappers; from the first thing that isn't, all of it is unsure
        if is_var(before[k]):
            variable(before[k])
            k += 1
        elif (after := wrapped(k)) is not None and after <= len(before):
            k = after
        else:
            unsure.append(["runs it", *before[k:]])
            break
    # past it: what the program itself gets
    i, first = 0, True
    while i < len(args):
        w, i = args[i], i + 1
        out = re.match(r"(?:\d?>>?(/dev/null|[\w./~-]+\.(?:log|txt)|&\d)?)$", w)  # where the program's text goes
        if out and (out.group(1) or (i < len(args) and re.match(r"(/dev/null|[\w./~-]+\.(?:log|txt)|/tmp/[\w.-]+)$", args[i]))):
            i += not out.group(1)
            continue
        if w[:1] in ";&|#<>" or re.match(r"\d>", w):
            unsure.append(["then", *args[i - 1:]])
            break
        opt = re.match(r"(--?|/|\+)([A-Za-z][\w.-]*)(?:[=:](.*))?$", w, re.S)
        if opt and not (opt.group(1) == "/" and _names_file(w)):
            name, value = re.sub(r"[^a-z0-9]", "", opt.group(2).lower()), opt.group(3)
            if name in _NUMBERS and value is not None and _NUMBER.match(value):
                continue
            if name in _NUMBERS and value is None:
                n = i
                while i - n < _NUMBERS[name] and i < len(args) and _NUMBER.match(args[i]):
                    i += 1
                if i > n:
                    continue
            if name in _FLAGS and value is None:
                continue
            if value is None and i < len(args) and not re.match(r"[-+;&|<>#]|\d>", args[i]) and "://" not in args[i]:
                value, i = args[i], i + 1
            if value and opt.group(1) != "+" and name in _SELECTS:
                says.append([name, value])
            elif value and opt.group(1) != "+" and ("://" in value or re.search(r"game_?id", value, re.I) or _names_file(value)):
                says.append(["opens", value])
            else:
                unsure.append([name, value])
        elif is_var(w):
            variable(w)
        elif "://" in w or _names_file(w):
            says.append(["opens", w])
        elif norm(w) in _SELECTS and i < len(args) and not re.match(r"[-+/;&|<>#]", args[i]):
            says.append([norm(w), args[i]])  # "run Fen", "launch Fen"
            i, first = i + 1, False
        elif first and Path(w).name.lower() in _WRAPPERS:
            pass
        else:
            (says if first else unsure).append(["word", w])
            first = False
    return _digest(says), _digest(unsure)


def _digest(found: list) -> str:
    return hashlib.sha256(json.dumps(found).encode("utf-8", "surrogatepass")).hexdigest()[:24] if found else ""


class Rows(dict):
    """The shortcuts of every account. sure False: some account's file couldn't be read whole, so no identity in them
    can be relied on, nor that nobody else claims something."""
    sure = True


_parsed = (None, [], Rows())  # (stamps, bytes, rows) last worked out; replaced whole, as threads share it


_seen = (None, object())  # (what was last read of them, whole or not, a mark of its own); replaced whole
_SEEN_LOCK = threading.Lock()


def _noted(read: tuple):
    """What has just been read of the shortcuts. Another mark if it isn't what was read the last time, whoever read it: only the last one's kept, and as long as the same is read
    (one that can't be is the same too) the mark is."""
    global _seen
    with _SEEN_LOCK:
        if _seen[0] != read:
            _seen = (read, object())


def _stamp(f: Path) -> tuple:
    """What changes when a file does. Its change time can't be set back by whoever writes it, unlike its date."""
    st = f.stat()
    return str(f), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def written(steam) -> tuple:
    """What changes whenever Steam writes any account's shortcuts.vdf, whatever it says: put as it was, it still has been written. By its stamps and, as two writes may have
    the same ones, by the mark of what's been read: it's read here first, so that what was there already isn't taken for a change. (One put as it was with the same stamps
    and that nobody read meanwhile isn't noticed: nothing was worked out from it.)"""
    shortcuts(steam)
    mark = _seen[1]
    files, sure = _shortcut_files(steam)
    out = [sure]
    for f in files:
        try:
            out.append(_stamp(f))
        except OSError:
            out.append(str(f))
    return (*out, mark)


def _shortcut_files(steam) -> tuple:
    """([every account's shortcuts.vdf], whether all could be looked for)."""
    base, out, sure = Path(steam) / "userdata", [], True
    try:
        accounts = sorted(e.name for e in os.scandir(base) if e.is_dir())
    except FileNotFoundError:
        return [], True
    except OSError:
        return [], False
    for a in accounts:
        f = base / a / "config/shortcuts.vdf"
        try:
            f.stat()
            out.append(f)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError:
            sure = False
    return out, sure


def shortcuts(steam) -> Rows:
    """{app id: {"name", "exe", "picks", "unsure"}} from every account's shortcuts.vdf. exe is None, and conflict set, when
    two accounts disagree on the program or on the game it is told to open.
    When a file can't be read, or isn't whole (cut short, being written), the rows are only good for names (sure False),
    and nothing remembered from before stands in for them. The files are read at every call, since what they say
    authorises writes; only working them out again (most of the cost) is spared, while stamps and bytes are the same."""
    global _parsed
    files, sure = _shortcut_files(steam)
    try:
        key = [_stamp(f) for f in files] if sure else None
    except OSError:
        key = None
    raw, failed = [], False
    for f in files:
        try:
            raw.append(f.read_bytes())
        except OSError:
            raw.append(None)
            failed = True
    known, names = _parsed, [str(f) for f in files]
    if key is not None and not failed and (key, raw) == known[:2]:
        _noted((names, raw, True))
        return known[2]
    rows = Rows()
    for data in (x for x in raw if x is not None):
        top, whole = _vdf(data)
        sure = sure and whole
        top = top.get("shortcuts")
        for s in (top.values() if isinstance(top, dict) else ()):
            if not isinstance(s, dict) or not isinstance(s.get("appid"), int):
                continue
            exe, own = _exe(str(s.get("exe") or ""))
            says, unsure = picks(str(s.get("launchoptions") or ""), own)
            start = _digest([str(s.get("startdir") or "").strip().strip('"').rstrip("/")])
            row = {"name": str(s.get("appname") or "").encode("utf-8", "replace").decode(), "exe": exe or None, "picks": says,
                   "unsure": f"{unsure}.{start}"}
            old = rows.get(s["appid"])
            if old and (old.get("conflict") or (old["exe"], old["picks"]) != (row["exe"], row["picks"])):
                row = {"name": old["name"] or row["name"], "exe": None, "picks": "", "unsure": "", "conflict": True}
            elif old and (old.get("mixed") or old["unsure"] != row["unsure"]):  # maybe two games: only the player knows
                both = sorted({*(old.get("mixed") or [old["unsure"]]), row["unsure"]})
                row.update(mixed=both, unsure="accounts " + _digest(both))
            rows[s["appid"]] = row
    try:
        steady = key is not None and not failed and key == [_stamp(f) for f in files]  # not written while it was read
    except OSError:
        steady = False
    _noted((names, raw, steady))
    rows.sure = sure and steady
    if not steady:
        return rows
    _parsed = (key, raw, rows)
    return rows


def in_steam_library(path) -> bool:
    """In a folder Steam installs its own games in (as written, or once links are followed): another install's."""
    return any(re.search(r"/steamapps/common/", str(p), re.I) for p in (path, Path(path).resolve()))


_folders = {"rows": None, "links": [], "count": {}}


def _program_count(rows: dict) -> dict:
    """{folder: how many shortcuts open a program in it, at any depth}, worked out once per shortcuts file and again
    when a program reached through a link leads elsewhere."""
    if _folders["rows"] is not rows or any(os.path.realpath(p) != real for p, real in _folders["links"]):
        count, links = {}, []
        for r in rows.values():
            if r.get("exe"):
                real = os.path.realpath(r["exe"])
                if real != r["exe"]:
                    links.append((r["exe"], real))
                for d in Path(real).parents:
                    count[d] = count.get(d, 0) + 1
        _folders.update(rows=rows, links=links, count=count)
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


# disks that note by themselves when something of a file or a folder last changed (st_ctime), kept as it's renamed and never as it's copied. On others
# (a card in exFAT, a network folder) it may be the date of its contents, that a copy brings along
KEEPS_CHANGES = {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "bcachefs", "zfs", "tmpfs", "overlay"}


_MOUNTS: dict = {}  # {"at", "rows"}: looked at again after a few seconds


def _keeps_changes(path: Path) -> bool:
    if not _MOUNTS or not 0 <= time.monotonic() - _MOUNTS["at"] < 5:
        try:
            rows = Path("/proc/self/mountinfo").read_text(errors="surrogateescape").splitlines()
        except OSError:
            return sys.platform != "linux"  # (macOS, tests only: its disks do)
        _MOUNTS.update(at=time.monotonic(), rows=rows)
    rows = _MOUNTS["rows"]
    best, kind = -1, None
    for r in rows:
        a, _, b = r.partition(" - ")
        at = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), a.split(" ")[4]) if len(a.split(" ")) > 4 else None
        if at and b and len(at) >= best and Path(path).is_relative_to(at):
            best, kind = len(at), b.split(" ")[0]  # (the last one mounted there)
    return kind in KEEPS_CHANGES


def marks(root, folder=None) -> dict:
    """What says a folder is the same one after being renamed or moved within its drive: the inodes from root down to
    `folder`, and those of what root holds, each with when it was last changed, as the disk notes it ("changed": nobody can set it, a copy has its own,
    and what's inside a renamed folder keeps it). Not the dates of the contents, that a copy may bring along."""
    root, folder = Path(root), Path(folder or root)
    try:
        chain, since, d = [], [], root
        dev = root.stat().st_dev
        for part in ("", *folder.relative_to(root).parts):
            d = d / part
            st = d.stat()
            chain.append(st.st_ino)
            since.append(st.st_ctime_ns)
        held, inside = {}, {}
        for e in sorted(os.scandir(root), key=lambda e: e.name)[:16]:
            try:
                held[e.name], inside[e.name] = e.inode(), e.stat(follow_symlinks=False).st_ctime_ns
            except OSError:  # gone in between
                held.pop(e.name, None)
    except (OSError, ValueError):
        return {}
    return {"dev": dev, "chain": chain, "held": held, **({"changed": {"chain": since, "held": inside}} if _keeps_changes(root.resolve()) else {})}


def _like_marks(was: dict | None, now: dict | None) -> bool:
    """The inodes agree: the way down, and at least half of what it held (the game's updates change some, and so does writing its
    settings). It doesn't show it's the same folder: a disk gives the inodes of what was deleted to what's made afterwards, all of them maybe."""
    if not was or not now or was.get("dev") != now.get("dev") or not was.get("chain") or was["chain"] != now.get("chain"):
        return False
    held = was.get("held") or {}
    return bool(held) and 2 * sum(now["held"].get(n) == i for n, i in held.items()) >= len(held)


def same_marks(was: dict | None, now: dict | None) -> bool:
    """The same folder: its inodes agree, and one of them at least hasn't changed since, by the disk's own word. A folder made later in its place, a
    copy of it with all its dates included, has none. What was noted without that (before it was, or on a disk that doesn't say) shows nothing."""
    if not _like_marks(was, now):
        return False
    a, b = was.get("changed") or {}, now.get("changed") or {}
    pairs = [*zip(a.get("chain") or [], b.get("chain") or []),
             *((x, (b.get("held") or {}).get(n)) for n, x in (a.get("held") or {}).items() if now["held"].get(n) == was["held"].get(n))]
    return any(x is not None and x == y for x, y in pairs)


def still_marks(was: dict | None, now: dict | None) -> bool:
    """In its own place, a folder is the one that was noted, and not another one put there since."""
    if not was or not now or was.get("dev") != now.get("dev") or not was.get("chain") or was["chain"][0] != (now.get("chain") or [None])[0]:
        return False
    return same_marks(was, now) or "changed" not in was or "changed" not in now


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


def folder_of(exe) -> Path:
    """The folder of a program, as its path says: the one it's in, or in Unreal the project's, <Project>/Binaries/Linux."""
    d = Path(exe).parent
    return d.parent.parent if d.name.lower() in ("linux", "win64", "win32", "wingdk") and d.parent.name.lower() == "binaries" else d


def shortcut_dir(appid: int, rows: dict, home) -> str | None:
    """The folder of the program a shortcut opens, when everything says it is that game's own (see the design's
    table), else None: named as the program or the shortcut, with no other game or shortcut in it."""
    exe = (rows.get(appid) or {}).get("exe")
    if not exe or not os.path.isabs(exe) or not program(exe) or in_steam_library(exe):
        return None
    d = folder_of(Path(exe).resolve())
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
