"""SweetSpot — backend.

Recommends and applies, per game, the best configuration for the handheld it runs on (tuned on the ROG Ally X):
Proton, launch options, graphics settings (editing the game's config files,
with a backup) and FPS/TDP limits.
"""
import asyncio
import concurrent.futures
import contextlib
import contextvars
import copy
import hashlib
import inspect
import io
import errno
import functools
import json
import os
import re
import secrets
import shutil
import subprocess
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import sys

import decky

# ----- Privileges. Decky starts the plugin as root ("root" flag) only so it can change the TDP without Power
# Control. First thing: launch the TDP helper (the only code that stays root; it only writes the power limits)
# and drop back to the normal user for everything else: game files, Steam, Claude, gamescope.
_TDP_HELPER = None
PPT_DIR = Path("/sys/class/firmware-attributes/asus-armoury/attributes")


def _tdp_backend():
    """Device TDP backend, read before py_modules is on sys.path (device.py is loaded by path: stdlib only).
    "asus-armoury" if detection fails, so a ROG Ally keeps its helper whatever happens here."""
    try:
        import importlib.util
        path = Path(decky.DECKY_PLUGIN_DIR) / "py_modules/advisor/device.py"
        spec = importlib.util.spec_from_file_location("_sweetspot_device_boot", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.detect()["tdp_backend"]
    except Exception:
        return "asus-armoury"


def _migrate_old_name():
    """The plugin used to be called "Ally Advisor" (ally-advisor folders): copy its data the first time."""
    import shutil as _sh
    for new in (decky.DECKY_PLUGIN_SETTINGS_DIR, decky.DECKY_PLUGIN_RUNTIME_DIR):
        new = Path(new)
        old = new.parent / "ally-advisor"
        if old.is_dir() and old != new and not (new / ".migrado").exists():
            try:
                new.mkdir(parents=True, exist_ok=True)
                _sh.copytree(old, new, dirs_exist_ok=True)
                (new / ".migrado").write_text("ally-advisor")
            except OSError:
                pass


def _drop_root():
    global _TDP_HELPER
    if os.geteuid() != 0:
        return
    import pwd
    import subprocess
    helper = Path(decky.DECKY_PLUGIN_DIR) / "py_modules/advisor/tdp_helper.py"
    # Native TDP: only the asus-armoury backend (ROG Ally / Ally X), and only if its attributes exist
    if (PPT_DIR / "ppt_pl1_spl/current_value").exists() and helper.exists() and _tdp_backend() in ("asus-armoury", None):
        try:
            _TDP_HELPER = subprocess.Popen(
                ["/usr/bin/python3", "-I", str(helper)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, close_fds=True, env={"PATH": "/usr/bin:/bin"})
        except OSError:
            _TDP_HELPER = None
    user = getattr(decky, "DECKY_USER", None) or "deck"
    pw = pwd.getpwnam(user)
    for d in (decky.DECKY_PLUGIN_SETTINGS_DIR, decky.DECKY_PLUGIN_RUNTIME_DIR, decky.DECKY_PLUGIN_LOG_DIR):
        for root, dirs, files in os.walk(d):
            for n in [root] + [os.path.join(root, x) for x in dirs + files]:
                try:
                    os.lchown(n, pw.pw_uid, pw.pw_gid)
                except OSError:
                    pass
    os.setgroups(os.getgrouplist(user, pw.pw_gid))
    os.setresgid(pw.pw_gid, pw.pw_gid, pw.pw_gid)
    os.setresuid(pw.pw_uid, pw.pw_uid, pw.pw_uid)
    os.environ.update(HOME=pw.pw_dir, USER=user, LOGNAME=user, XDG_RUNTIME_DIR=f"/run/user/{pw.pw_uid}")


_migrate_old_name()
_drop_root()

sys.path.insert(0, str(Path(decky.DECKY_PLUGIN_DIR) / "py_modules"))
from advisor import aiprovider, autoprofile, candidates, capabilities, custody, datastore, device, diagnostics, discovery, engines, evidence, filesafe, firstguess, identity, installs, keeper, learn, ludusavi, noted, optimal, outward, performance, prints, proofs, recommendation, rendering, research, sensors, trial, updater  # noqa: E402
from advisor import i18n  # noqa: E402
from advisor.i18n import tr  # noqa: E402
from advisor import powersearch  # noqa: E402

PLUGIN_DIR = Path(decky.DECKY_PLUGIN_DIR)
PROFILES_DIR = PLUGIN_DIR / "profiles"
USER_PROFILES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "profiles"
BACKUP_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "backups"
KEEP_BACKUPS = 5  # recent copies kept besides the oldest one (the player's original settings)
CAPTURES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "captures"
DISCOVERED_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "discovered"
LEARN_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "learn"
APPLIED_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "applied"
PRESETS_SEEN_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "presets_seen"  # what the game writes for each of its presets
SEEN_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "seen"  # values each setting took while playing (its range)
CLOSED_QUIET_S = 5   # the game and its Wine prefix must be gone this long before writing its files
LIMITS_TTL_S = 1     # what the system takes as a power limit is read again after this long
TRIAL_AGAIN_S = 0.2  # before the trial that's judged at a close is read a second time, and the last
QUEUE_POLL_S = 1     # how often a game with something queued is looked for until the watcher (every 5 s) takes it over
QUEUE_QUIET_S = 10   # not seen for this long: closed (as the watcher's grace for Wine to save and exit)
CLOSED_WAIT_S = 30   # how long "Apply" waits for a game that is still closing
OVERRIDES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "overrides"
_PDC_LOCK = threading.RLock()  # the event loop and the watcher's threads both change it
_PDC_DISK = {"safe": False}  # what the file says is known to survive a power cut (not taken for granted at start)
PDC_PENDING = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "pdc_pending.json"  # TDP to save in Power Control
POWER_LOG = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "power_log.json"  # real battery drain per game and profile
# "Research this game" uses this console's Claude Code: only enabled if this file exists
# (created by hand by the owner). The published build doesn't ship it, so it never uses anyone's account.
RESEARCH_LOCAL = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "ia_local"  # development builds' hidden switch: now only migration data
RESEARCH_CONSENT = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "research.json"  # the player's consent (advisor.aiprovider)


def _research_consent() -> dict:
    return aiprovider.migrate(RESEARCH_CONSENT, RESEARCH_LOCAL)


# The provider runs here, not in the loop's shared pool: its thread is tracked until it ends (cancel waits for it)
_RESEARCH_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="sweetspot-research")
# Every change to the player's profiles folder by the research (save, discard, delete) holds this from its first read
# to its last rename: a decision is never taken on what another change has since altered
_PROFILES_LOCK = threading.RLock()
_AI_BACKUP = re.compile(r"^(\d+)\.(\d{8}-\d{6})(?:\.(\d+))?\.bak$")  # 123.20261221-090000[.2].bak


def _research_request(appid: int, name: str) -> dict:
    """The one place the research's request is built (preview and research use it, so they can't differ)."""
    prof = _load_profile(appid)
    spec = (prof or {}).get("capture")
    if not spec:
        return {"ok": False, "code": "no_file", "error": tr("err.noSettingsFileKnown")}
    values = _read_values(appid, spec)
    if not values:
        return {"ok": False, "code": "unreadable", "error": tr("err.cantReadSettings")}
    try:  # the bundled file as shipped: the loaded profile also holds values learned or captured on the device
        shipped = json.loads(f.read_text(encoding="utf-8")) if (f := _bundled_file(appid)) else None
    except (OSError, ValueError):
        shipped = None
    request, labels, removed = research.payload(name, spec.get("engine"), spec["format"], values,
                                                known=research.known_options(shipped))
    return {"ok": True, "request": request, "labels": labels, "removed": removed, "spec": spec, "values": values}


def _is_ai(path: Path):
    """True for an AI proposal, False for the player's own, None if it can't be read (then it is left alone)."""
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("research"))
    except (OSError, ValueError):
        return None


def _profile_backups(appid: int) -> list:
    """This game's earlier profiles, newest first (by the time and counter in their names)."""
    found = []
    for f in USER_PROFILES_DIR.glob(f"{int(appid)}.*.bak"):
        m = _AI_BACKUP.match(f.name)
        if m and int(m.group(1)) == int(appid):
            found.append(((m.group(2), int(m.group(3) or 0)), f))
    return [f for _, f in sorted(found, key=lambda x: x[0], reverse=True)]


def _research_games() -> set:
    ids = set()
    for f in USER_PROFILES_DIR.glob("*"):
        m = re.match(r"^(\d+)\.json$", f.name) or _AI_BACKUP.match(f.name)
        if m and (_is_ai(f) is True):
            ids.add(int(m.group(1)))
    return ids


def _research_store(appid: int, newp: dict) -> None:
    """Save an AI proposal. The profile it replaces is kept as a backup with a name of its own (never overwritten),
    and a failed write leaves the previous profile in place."""
    with _PROFILES_LOCK:
        _research_store_locked(appid, newp)


def _research_store_locked(appid: int, newp: dict) -> None:
    USER_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    f = USER_PROFILES_DIR / f"{appid}.json"
    tmp = f.with_name(f".{appid}.json.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(newp, indent=2, ensure_ascii=False), encoding="utf-8")
    bak = None
    try:
        if f.exists():
            stamp, n = time.strftime("%Y%m%d-%H%M%S"), 0
            bak = USER_PROFILES_DIR / f"{appid}.{stamp}.bak"
            while bak.exists():
                n += 1
                bak = USER_PROFILES_DIR / f"{appid}.{stamp}.{n}.bak"
            try:
                os.link(f, bak)  # a second name: the profile is never missing
            except OSError:
                shutil.copy2(f, bak)
        os.replace(tmp, f)
    except OSError:
        tmp.unlink(missing_ok=True)
        if bak is not None:
            bak.unlink(missing_ok=True)
        raise


def _research_cleanup(appid: int, only_if_ai: bool) -> dict:
    """Remove this game's AI proposal and AI copies. If the current profile is the AI's, the newest profile of the
    player's own takes its place in one rename (no moment without a profile, nothing written). Copies that can't be
    read are left alone. Holds _PROFILES_LOCK from the first read to the last change."""
    with _PROFILES_LOCK:
        return _research_cleanup_locked(appid, only_if_ai)


def _research_cleanup_locked(appid: int, only_if_ai: bool) -> dict:
    f = USER_PROFILES_DIR / f"{int(appid)}.json"
    cur = _is_ai(f) if f.exists() else False
    out = {"removed": False, "restored": False, "error": None}
    if only_if_ai and cur is not True:
        out["error"] = "not_ai"
        return out
    try:
        backups = _profile_backups(appid)
        if cur is True:
            own = next((b for b in backups if _is_ai(b) is False), None)
            if own is not None:
                os.replace(own, f)
                backups.remove(own)
                out["restored"] = True
            else:
                f.unlink()
            out["removed"] = True
        for b in backups:
            if _is_ai(b) is True:
                b.unlink()
                out["removed"] = True
    except OSError as e:
        out["error"] = filesafe._code(e, "write_failed")
        decky.logger.error(f"Research cleanup {appid}: {e}")
    return out
CRASHES = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "crashes.json"  # session history: duration, Proton, crashes
SHORT_S = 60      # shorter than this: "closed right away"
STABLE_S = 600    # 10 min without failures: that Proton version works
SESSIONS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "sessions.json"  # FPS and watts per session and profile
INSTALL_MARK = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "install_mark"  # random (identity.new_mark), only on a console nobody knows; not with the settings: it isn't to go with a copy of them
OPEN_SESSIONS = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "open_sessions.json"  # {app id: whose session is open} (identity.opened): told after a reload
TRIALS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "trials.json"  # controlled trials (block U2.2): one per game
EVIDENCE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "evidence.json"  # what was measured, by how it was played (proofs.py)
TUNE_FILE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "tune.json"  # learned from sessions, per game and goal
MIN_SESSION_S = 300
WARMUP_S = performance.WARMUP_S  # title screen, menus and loading: not representative of the game


def _apu_watts():
    """APU power draw in W (amdgpu); also works while plugged in."""
    return sensors.apu_watts()


def _apu_temp():
    """CPU temperature in °C (k10temp Tctl, amdgpu or Intel coretemp)."""
    return sensors.apu_temp()


def _buildid(appid: int):
    """Installed version (Steam buildid): tells whether an update changed performance."""
    if appid >= 2**31:
        return None
    for lib in _library_paths():
        m = lib / f"steamapps/appmanifest_{appid}.acf"
        try:
            r = re.search(r'"buildid"\s+"(\d+)"', m.read_text(errors="ignore"))
            if r:
                return r.group(1)
        except OSError:
            pass
    return None


# ----- FPS limit via gamescope (Steam's has no effect on this console: Steam doesn't manage its display)
GAMESCOPECTL = shutil.which("gamescopectl") or ("/usr/bin/gamescopectl" if Path("/usr/bin/gamescopectl").exists() else None)
CAP_MARK = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "fps_cap_on"  # we set a limit and it must be removed


def _gamescope_cap(fps: int, quiet: bool = False) -> bool:
    """Set (or clear with 0) the gamescope FPS limit. Affects whatever is on screen."""
    if not GAMESCOPECTL:
        return False
    import subprocess
    try:
        r = subprocess.run([GAMESCOPECTL, "debug_set_fps_limit", str(int(fps))], capture_output=True, timeout=5,
                           env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"})
        ok = r.returncode == 0
    except Exception as e:
        decky.logger.error(f"gamescopectl: {e}")
        return False
    try:
        CAP_MARK.write_text(str(fps)) if fps else CAP_MARK.unlink(missing_ok=True)
    except OSError:
        pass
    if not quiet or not ok:
        decky.logger.info(f"gamescope FPS limit: {fps or 'no limit'} ({'ok' if ok else 'error'})")
    return ok


# ----- Own FPS readings: gamescope per game id (py_modules/advisor/fpsprobe.py, separate process).
# They don't depend on Power Control; Power Control stays as a fallback in the frontend.
FPSPROBE = PLUGIN_DIR / "py_modules/advisor/fpsprobe.py"


def _probe_fps(appid: int, seconds: float) -> dict:
    import subprocess
    py = shutil.which("python3", path="/usr/bin:/bin") or "/usr/bin/python3"
    try:
        r = subprocess.run([py, "-I", str(FPSPROBE), str(int(appid)), str(float(seconds))],
                           capture_output=True, timeout=seconds + 8,
                           env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"})
        if r.returncode:
            return {"error": f"the reader ended with {r.returncode}"}  # (whatever it printed first)
        return json.loads(r.stdout.decode())  # (nothing said isn't a reading without FPS: it fails, as anything that isn't JSON)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ----- Own TDP (only without Power Control). If Power Control is present it owns power: we never write.
NATIVE_TDP = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "native_tdp.json"  # {appid: watts}


def _panel_active() -> bool:
    home = Path(decky.DECKY_USER_HOME) / "homebrew"
    if not (home / "plugins/Panel de Control/plugin.json").exists():
        return False
    try:
        dis = json.loads((home / "settings/loader.json").read_text()).get("disabled_plugins") or []
    except (OSError, ValueError):
        dis = []
    return "Panel de Control" not in dis


# ----- SteamOS Manager: the service Steam itself uses for the power limit (Steam Deck, ROG Ally X on SteamOS). User
# D-Bus, no root. Preferred over SweetSpot's own helper; Power Control (Panel de Control), when on, comes first.
SOM = ("com.steampowered.SteamOSManager1", "/com/steampowered/SteamOSManager1",
       "com.steampowered.SteamOSManager1.TdpLimit1")


def _som(*args, timeout=5) -> str | None:
    exe = shutil.which("busctl")
    if not exe:
        return None
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus")
    try:
        r = subprocess.run([exe, "--user", *args], env=env, capture_output=True, text=True, timeout=timeout)
    except Exception:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _som_get(prop: str = "TdpLimit") -> int | None:
    out = _som("get-property", *SOM, prop)  # "u 13"
    try:
        return int(out.split()[-1]) if out else None
    except ValueError:
        return None


_HELPER_LOCK = threading.Lock()  # one question and its answer
# Whoever changes the console's power limit with the helper, from looking at what's wanted to having noted what was set. Taken first, before any
# other lock, and only in threads: never on the event loop, that would wait for the console
_POWER_LOCK = threading.RLock()
# A game's own limit: the one kept and its session's, together. For a moment only, with nothing of the console's in it; taken before any other but that one
_LIMIT_LOCK = threading.RLock()


def _console_turn(fn):
    """With _POWER_LOCK, all of it."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **k):
        with _POWER_LOCK:
            return fn(*a, **k)
    return wrapper


def _helper(cmd: str) -> dict:
    h = _TDP_HELPER
    if h is None or h.poll() is not None:
        return {"ok": False, "error": "sin ayudante de TDP"}
    try:
        with _HELPER_LOCK:
            h.stdin.write((cmd + "\n").encode())
            h.stdin.flush()
            return json.loads(h.stdout.readline().decode() or "{}")
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def _fps_now(appid: int) -> int | None:
    """The game's FPS limit: one still to be written to its Steam profile, else what the profile holds once
    SweetSpot wrote it (the player may have moved Steam's slider since; 0 there is no limit), else the one saved."""
    last = _get_last(appid) or {}
    pend = last.get("steam_pending") or {}
    if "fps" in pend:  # set with the game closed: written to Steam's profile when it next opens
        return pend["fps"] or None
    if pend.get("off"):  # going back to the shared profile: no limit of SweetSpot's
        return last.get("fps_cap")
    st = last.get("steam") or {}
    if "fps" in st:
        return st["fps"] or None
    return last.get("fps_cap")




def _steam_meant(appid: int, k: str):
    """The value of a Steam profile setting in force or on its way (pending, else confirmed); 0 when off, None when
    Steam's profile has never held it. What a session is played with, for noting changes while it runs."""
    last = _get_last(appid) or {}
    pend = last.get("steam_pending") or {}
    if k in pend:
        return pend[k] or 0
    if pend.get("off"):
        return 0
    st = last.get("steam") or {}
    return (st.get(k) or 0) if k in st else None


def _fps_limit_now(appid: int) -> dict:
    """The game's FPS limit and where it comes from: "confirmed" (Steam's profile holds it, as Steam said),
    "saved" (a non-Steam shortcut: Steam has no per-game profile for it), "unverified" (saved by an older version and
    never handed to Steam), "pending" (waiting for Steam: never the effective value) or "none"."""
    last = _get_last(appid) or {}
    pend = last.get("steam_pending") or {}
    if "fps" in pend or pend.get("off"):
        return {"value": None, "source": "pending"}
    st = last.get("steam") or {}
    if "fps" in st:
        return {"value": st["fps"] or None, "source": "confirmed"}
    cap = last.get("fps_cap")
    if cap:
        return {"value": int(cap), "source": "saved" if int(appid) >= STEAM_SHORTCUT_MIN else "unverified"}
    return {"value": None, "source": "none"}


STEAM_SHORTCUT_MIN = 0x80000000  # non-Steam shortcuts' app ids


def _steam_or_saved(appid: int, backend) -> int | None:
    """The game's own power limit: with SteamOS Manager, what its Steam profile holds once written (the player may
    have moved Steam's slider since), else the one saved."""
    saved = _native_get().get(str(appid))
    if backend == "steamos-manager" and saved:
        last = _get_last(appid) or {}
        pend = last.get("steam_pending") or {}
        if "watts" in pend:  # set with the game closed: written to Steam's profile when it next opens
            return pend["watts"] or None
        st = last.get("steam") or {}
        return (st["watts"] or None) if "watts" in st else saved  # 0 there: Steam's limit switched off
    if backend == "helper" and saved:
        last = _get_last(appid) or {}
        if last.get("native_asked") == int(saved) and last.get("native_written"):
            return int(last["native_written"])  # what the console took of it (25 of 30 W, unplugged): that's what there is
    return saved


def _native_get() -> dict:
    try:
        return json.loads(NATIVE_TDP.read_text())
    except (OSError, ValueError):
        return {}


LIVE_TEMP_C = 94        # the CPU starts throttling around 95-100 °C
LIVE_TEMP_N = 4         # consecutive checks (≈ 2 min) above it
LIVE_BAT_PCT = 20


def _fmt_h(h: float) -> str:
    m = max(0, round(h * 60))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def _played(ses: dict) -> float:
    """Seconds a session has been running, not counting time the device spent asleep
    (Linux's monotonic clock stops during suspend)."""
    return time.monotonic() - ses["m0"]


def _read_unseen(ses: dict) -> bool:
    """Its FPS were read past its menus (readings that count: performance.readings) as nobody could note what it was played with. What's noted later may not be what they're of, so it isn't: the session is an
    observation only, as any without its context (docs/EVIDENCE.md)."""
    return bool(ses.get("unseen")) and bool(performance.readings(ses.get("fps") or [])[0])


def _slept(ses: dict) -> bool:
    """Whether the device was suspended during the session (boot time counts the sleep, monotonic doesn't;
    neither moves when the wall clock is changed). 60 s of slack for clock jitter."""
    return (time.clock_gettime(time.CLOCK_BOOTTIME) - ses["boot0"]) - _played(ses) > 60


def _asleep(ses: dict) -> float:
    """Seconds the device has been suspended since the session was opened."""
    return max(0, time.clock_gettime(time.CLOCK_BOOTTIME) - ses["boot0"] - _played(ses)) if "boot0" in ses else 0


def _live_for(ses: dict, target, cap):
    """The FPS target and limit in force now, for the in-game warning alone, as whoever finds them out tells it: what was read with others says nothing of these, nor does what was
    offered for another target, though it's back at it later. It isn't said again: "warned" stays."""
    was, now = ses.get("live_for"), (target, cap or None)  # (0: no limit either)
    ses["live_for"] = now
    if was and was != now:
        ses["live_fps"] = []
        if was[0] != target:
            ses["live_warn"] = None


def _live_warnings(ses: dict, el: float, fps, temp, bat: dict) -> list:
    """Decide what to warn about from the session so far (el: seconds played). Marks already-sent warnings in the session."""
    warned = ses.setdefault("warned", [])
    out = []
    asleep = _asleep(ses)
    if asleep - ses.get("live_slept", 0) >= performance.SLEEP_JUMP_S:  # as in the session's verdict, the minute after waking up doesn't count. That leaves what was read before too far back to go with what comes
        ses["live_from"] = el + performance.RESUME_S
        ses["hot_n"] = 0  # and the heat of before isn't in a row with what comes
    ses["live_slept"] = asleep
    _live_for(ses, ses.get("target"), ses.get("cap"))
    if el < 180:  # initial loading and menus don't count
        return out
    T = ses.get("target")
    if T and ses.get("cap") and ses["cap"] < T:
        T = None  # the FPS limit is below the target (not optimized): running at the limit is no fault
    if fps and el >= max(WARMUP_S, ses.get("live_from", 0)):  # the same warm-up as every other verdict: loading isn't the game running badly
        ring = ses.setdefault("live_fps", [])
        if el - ses.get("live_at", el) >= performance.LIVE_GAP_S:
            ring.clear()  # the player was away from the game, or it couldn't be read: another stretch
        ses["live_at"] = el
        ring.append(float(fps))
        del ring[:-performance.LIVE_READINGS]
        if "fps" not in warned:
            avg = performance.live_dip(ring, T)  # right now: the session's own verdict comes at its close
            if avg is not None:
                warned.append("fps")
                # What the panel offers while the game stays open: the highest stop below the target it does reach
                lower = max((x for x in FPS_LADDER if x < T and x <= avg), default=None)
                # The stop it only just misses (59.8 → 60): the card says so, or "about 60 FPS, lower to 45" reads wrong
                near = min((x for x in FPS_LADDER if avg < x < T and performance.at_least(avg, performance.READING_PCT, x)), default=None) if lower else None
                ses["live_warn"] = {"kind": "fps", "avg": round(avg, 1), "target": T, "fps": lower, "near": near}
                out.append({"kind": "fps", "title": tr("warn.fps.title", fps=round(avg), target=T),
                            "body": tr("warn.fps.body")})
    if temp is None or el - ses.get("hot_at", el) >= performance.LIVE_GAP_S:
        ses["hot_n"] = 0  # it couldn't be read, or there's a check missing in between: they aren't in a row
    if temp is not None:
        ses["hot_at"] = el
        ses["hot_n"] = ses.get("hot_n", 0) + 1 if temp >= LIVE_TEMP_C else 0
        if ses["hot_n"] >= LIVE_TEMP_N and "temp" not in warned:
            warned.append("temp")
            out.append({"kind": "temp", "title": tr("warn.temp.title", temp=round(temp)),
                        "body": tr("warn.temp.body")})
    pct, wh, watts = (v if evidence._number(v := bat.get(k)) else None for k in ("pct", "now_wh", "power_w"))  # None: not known (0 % is)
    if bat.get("status") == "Discharging" and wh is not None and wh > 0 and watts is not None and watts > 0:
        left = wh / watts
        if pct is not None and 0 <= pct <= LIVE_BAT_PCT and evidence._number(left) and "bat" not in warned:
            warned.append("bat")
            out.append({"kind": "bat", "title": tr("warn.bat.title", pct=round(pct)),
                        "body": tr("warn.bat.body", left=_fmt_h(left))})
    return out


LAB_FILE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "lab.json"  # lab results per game and profile


def _battery() -> dict:
    """Real battery: current capacity (not design capacity), charge and instantaneous draw."""
    return sensors.battery()
HOME = Path(decky.DECKY_USER_HOME)
STEAM = HOME / ".local/share/Steam"

PRESETS = ["bateria", "equilibrado", "rendimiento", "calidad"]
PROTONDB_SUMMARY = "https://www.protondb.com/api/v1/reports/summaries/{appid}.json"
HTTP_TIMEOUT = 8


# ---------------------------------------------------------------- utilities

def _http_bytes(url: str, timeout: float = HTTP_TIMEOUT, limit: int = 32 << 20) -> bytes:
    # Decky ships its own Python without certificates: use the system's.
    ca = next((c for c in ("/etc/ssl/certs/ca-certificates.crt", "/etc/ca-certificates/extracted/tls-ca-bundle.pem")
               if os.path.exists(c)), None)
    ctx = ssl.create_default_context(cafile=ca)
    req = urllib.request.Request(url, headers={"User-Agent": "sweetspot-decky"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response too large")
    return data


def _http_json(url: str):
    return json.loads(_http_bytes(url).decode("utf-8"))


def _library_paths() -> list[Path]:
    """Steam libraries (libraryfolders.vdf)."""
    paths = [STEAM]
    vdf = STEAM / "steamapps/libraryfolders.vdf"
    try:
        for m in re.finditer(r'"path"\s+"([^"]+)"', vdf.read_text(errors="ignore")):
            p = Path(m.group(1))
            if p not in paths:
                paths.append(p)
    except OSError:
        pass
    return paths


def _steam_apps() -> dict:
    """{app id: {"name", "install_dir", "prefix"}} of the installed Steam games."""
    out = {}
    for lib in _library_paths():
        for f in sorted((lib / "steamapps").glob("appmanifest_*.acf")):
            a = f.stem.rpartition("_")[2]
            if a.isdigit() and int(a) not in out:
                out[int(a)] = _manifest_app(lib, int(a), f)
    return out


def _manifest_app(lib: Path, appid: int, manifest: Path) -> dict:
    try:
        txt = manifest.read_text(errors="ignore")
    except OSError:
        txt = ""
    d, n = (re.search(rf'"{k}"\s+"([^"]+)"', txt) for k in ("installdir", "name"))
    return {"name": n.group(1) if n else "", "install_dir": str(lib / "steamapps/common" / d.group(1)) if d else None,
            "prefix": str(lib / f"steamapps/compatdata/{appid}/pfx")}


def _find_app(appid: int) -> dict:
    """Locate a game's install folder (Steam's manifest, or the folder of the program a shortcut opens when it is
    the game's own) and its Proton prefix."""
    for lib in _library_paths():
        manifest = lib / f"steamapps/appmanifest_{appid}.acf"
        if manifest.exists():
            app = _manifest_app(lib, appid, manifest)
            return {"install_dir": app["install_dir"], "prefix": app["prefix"]}
    # Non-Steam games (shortcuts): the prefix lives in the main library
    d = installs.shortcut_dir(appid, installs.shortcuts(STEAM), HOME) if int(appid) >= STEAM_SHORTCUT_MIN else None
    return {"install_dir": d, "prefix": str(STEAM / f"steamapps/compatdata/{appid}/pfx")}


def _app_name(appid: int) -> str:
    """Game name: appmanifest (Steam) or shortcuts.vdf (non-Steam shortcuts)."""
    for lib in _library_paths():
        f = lib / f"steamapps/appmanifest_{appid}.acf"
        if f.exists() and (name := _manifest_app(lib, appid, f)["name"]):
            return name
    return (installs.shortcuts(STEAM).get(int(appid)) or {}).get("name") or ""


_SCANS: dict = {}  # {install folder: (its and its folders' times, installs.scan())}


def _scan(install_dir) -> dict:
    """installs.scan(), kept while the folder's top entries don't change."""
    try:
        top = Path(install_dir)
        def stamp(st):
            return st.st_dev, st.st_ino, st.st_mtime_ns, st.st_ctime_ns
        key = (stamp(top.stat()), tuple(sorted((e.name, stamp(e.stat(follow_symlinks=False)))
                                               for e in os.scandir(top) if e.is_dir(follow_symlinks=False))))
    except (OSError, TypeError):
        return {"platform": None, "names": set(), "unity": []}
    if (hit := _SCANS.get(str(install_dir))) and hit[0] == key:
        return hit[1]
    res = installs.scan(install_dir)
    _SCANS[str(install_dir)] = (key, res)
    return res


def _native_home(appid: int, loc: dict, scan: dict) -> list | None:
    """A native game's own folders in the home folder; None when another install that may be native answers to the
    same names: whose they are can't be told."""
    names = {_app_name(appid), Path(loc["install_dir"]).name if loc["install_dir"] else "", *scan["names"]}
    dirs = installs.native_dirs(HOME, names, scan["unity"])
    # what another install may dispute: the game's own names, and its program's only if a folder was found by it
    mine = installs.identities(names - scan["names"], scan["unity"]) \
        | (installs.identities(names) & installs.identities({d.name for d in dirs}))
    rows = installs.shortcuts(STEAM)
    if not rows.sure:
        return None  # another install's shortcut may be in the file that can't be read
    others = [(a, {r["name"], Path(r["install_dir"] or "").name}, r["install_dir"], None)
              for a, r in _steam_apps().items() if a != int(appid)]
    others += [(a, {r["name"], installs.program_name(Path(r["exe"] or "").name)}, None, r["exe"])
               for a, r in rows.items() if a != int(appid)]
    for a, its, folder, exe in others:
        if exe and loc["install_dir"] and int(appid) < STEAM_SHORTCUT_MIN and installs.inside(exe, loc["install_dir"]):
            continue  # a shortcut to this very install: the shortcut gets nothing, the Steam game keeps its folders
        if dirs and folder:  # (its programs are only looked at when there's a folder to dispute)
            its |= _scan(folder)["names"]
        if installs.identities(its) & mine:
            kind = installs.program(exe) if exe else _scan(folder)["platform"] if folder else None
            if kind != "windows":
                return None
    return dirs


INSTALLS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "installs.json"  # {app id: {"program", "stat", "native", "moving"}}
OTHER_PROGRAMS = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "other_programs"  # what belongs to a program a shortcut opened before
_INSTALLS_LOCK = threading.RLock()
SHORTCUTS_WAIT = 5  # seconds given to a shortcuts file that isn't whole when a game opens or closes


_ONLY_LOOKING = contextvars.ContextVar("only_looking", default=False)  # nothing that looking at a game would note is written (_diagnosis_facts)


_INSTALLS_SAID = contextvars.ContextVar("installs_said", default=None)  # within one diagnosis (_diagnosis_facts) or one list of games (_installs_once): {"text": what it said the last time it was read, "data": worked out}


def _installs_read():
    """What installs.json says now. It's read at every call, a change is seen at once; within one diagnosis or one list of games, that ask tens of times for each game, it's only worked out
    again if it says something else. Whoever takes it may add to it: it's a copy (the rows in it are only looked at). Raises as reading and json do."""
    text, kept = INSTALLS.read_text(), _INSTALLS_SAID.get()
    if kept is None:
        return json.loads(text)
    if kept.get("text") != text:
        kept.update(data=json.loads(text), text=text)
    return dict(kept["data"]) if isinstance(kept["data"], dict) else kept["data"]


@contextlib.contextmanager
def _installs_once():
    """installs.json worked out once in here while it says the same, for whoever is in it, with the threads it waits for, and nobody else: what's noted meanwhile, here or by others, is read as ever (_installs_read)"""
    token = _INSTALLS_SAID.set({})
    try:
        yield
    finally:
        _INSTALLS_SAID.reset(token)


def _install_note(appid: int, **kw) -> dict:
    """What is remembered about an install: the program a shortcut opens, and that a game was played without Proton
    making a prefix. Writes only a change."""
    with _INSTALLS_LOCK:
        try:
            data = _installs_known()
        except OSError:
            if kw:
                raise  # (it isn't an empty one: every other shortcut's would be written over)
            data = {}
        mine = data.get(str(appid))
        mine = mine if isinstance(mine, dict) else {}
        if any(mine.get(k) != v for k, v in kw.items()):
            data[str(appid)] = mine = {**mine, **kw}
            if _ONLY_LOOKING.get():
                return mine
            INSTALLS.parent.mkdir(parents=True, exist_ok=True)
            _write_atomic(INSTALLS, json.dumps(data))
        return mine


BAD_S = 3  # seconds a file that isn't as it's written has to stay the same to be a damaged one
_BAD: dict = {}  # {file: (which one it was, when it was first seen so)}


def _damaged(path: Path, why) -> bool:
    """One that isn't as it's written may be read as it's being written: only if it's still the very same a while later is it a damaged one, and it's set aside whole.
    Raises OSError if that can't be."""
    if _ONLY_LOOKING.get():
        return False
    st = path.stat()
    which = (st.st_ino, st.st_size, st.st_mtime_ns)
    if _BAD.get(str(path), (None,))[0] != which:
        _BAD[str(path)] = which, time.monotonic()
    if time.monotonic() - _BAD[str(path)][1] < BAD_S:
        return False
    _aside(path, why)
    return True


class NotKnown(OSError):
    """Whose a shortcut's data are can't be read now"""


class CopiesNotRead(NotKnown):
    """Only that shortcut's: its note is lost and its copies can't be read"""


def _installs_known() -> dict:
    """installs.json; {} only if there's none. Raises NotKnown (an OSError) if it can't be read now, also one that isn't as it's written, till it's known to be damaged."""
    with _INSTALLS_LOCK:
        try:
            data = _installs_read()
            if not isinstance(data, dict):
                raise ValueError("not a list of installs")
            return data
        except FileNotFoundError:
            return {}
        except ValueError as e:
            try:
                if _damaged(INSTALLS, e):
                    return {}
            except OSError as f:
                raise NotKnown(f.errno, str(f)) from f
            raise NotKnown(errno.EIO, f"{INSTALLS.name} isn't as it's written") from e
        except OSError as e:
            raise NotKnown(e.errno, f"{INSTALLS.name}: {e.strerror}") from e


def _install_known(appid: int) -> dict:
    """_install_note to be sure by: {} only if nothing's noted. Raises as _installs_known."""
    mine = _installs_known().get(str(appid))
    return mine if isinstance(mine, dict) else {}


def _program(appid: int) -> str | None:
    """The program a shortcut opens now; None for a Steam game or when it can't be told."""
    return (installs.shortcuts(STEAM).get(int(appid)) or {}).get("exe") if int(appid) >= STEAM_SHORTCUT_MIN else None


def _program_stat(exe: str) -> list | None:
    try:
        st = os.stat(exe)
        return [st.st_ino, st.st_size, st.st_mtime_ns]  # (a drive's own number may change at each start)
    except OSError:
        return None


NOBODY = {"program": None, "real": None, "picks": "", "conflict": True}  # two accounts disagree: whose it is isn't known


def _who(appid: int) -> dict | None:
    """What a shortcut opens now: {"program": as written, "real": where that leads, "picks": digest of what its options
    say about the game, "unsure": digest of what in them may say it}; NOBODY when two accounts disagree; None for a
    Steam game, a shortcut that isn't there, or while some account's file can't be read whole."""
    rows = installs.shortcuts(STEAM)
    row = rows.get(int(appid)) if int(appid) >= STEAM_SHORTCUT_MIN and rows.sure else None
    if row and row.get("conflict"):
        return dict(NOBODY)
    if not row or not row.get("exe"):
        return None
    return {"program": row["exe"], "real": os.path.realpath(row["exe"]), "picks": row["picks"], "unsure": row["unsure"],
            **({"mixed": True} if row.get("mixed") else {})}


def _tenant(who: dict | None) -> str:
    """One name for each game a shortcut's id has stood for."""
    if not who:
        return ""
    return "\n(accounts disagree)" if who.get("conflict") else "\n".join(who.get(k) or "" for k in ("real", "picks", "unsure"))


def _box(appid: int, tenant: str) -> Path:
    return custody.box_of(OTHER_PROGRAMS, appid, tenant)


def _box_like(appid: int, who: dict) -> dict:
    """The same game with other options that may matter, if it has a box: the newest one's own identity, else who."""
    if (_box(appid, _tenant(who)) / "who.json").exists() or who.get("conflict"):
        return who
    for f in sorted((OTHER_PROGRAMS / str(appid)).glob("*/who.json"), key=lambda x: -x.stat().st_mtime):
        try:
            was = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(was, dict) and (was.get("real"), was.get("picks")) == (who["real"], who["picks"]):
            return {**who, "unsure": was.get("unsure")}
    return who


def _owner(appid: int, note: dict | None = None, sure: bool = False) -> dict:
    """Whose a shortcut's data is: what it opened then (_who) and the program's "stat". If that note is lost, its
    newest copy says it. note: already read. sure: raises an OSError if the note or, with it lost, the copies can't be read now, and never takes that for nobody's
    (one that isn't as it's written is passed over, for an older one). Else it's what's known, that may be nobody, and it never raises for the copies: nothing's to be noted nor filed by it."""
    note = (_install_known if sure else _install_note)(appid) if note is None else note
    if not note.get("program") and not note.get("conflict"):
        try:
            for who in _copies_owners(appid):  # (not by _stamps: whether it says that a folder can't be read depends on Python's version)
                if isinstance(who, dict) and who.get("real"):
                    return {**note, **who}
        except CopiesNotRead:
            if sure:
                raise
    return note


def _copies_owners(appid: int):
    """Whose each copy says the data were, newest first. Raises CopiesNotRead (an OSError) if one can't be read before that's known."""
    copies = BACKUP_DIR / str(appid)
    try:
        for stamp in sorted(os.listdir(copies), reverse=True):
            try:
                its = json.loads((copies / stamp / "manifest.json").read_text())
            except (FileNotFoundError, NotADirectoryError, ValueError):
                continue
            yield its.get("owner") if isinstance(its, dict) else None
    except FileNotFoundError:
        return
    except OSError as e:
        raise CopiesNotRead(e.errno, f"the copies of {appid}: {e.strerror}") from e


def _unknown_owner(appid: int, was: dict | None = None) -> bool:
    """Which game the shortcut stands for can't be told now: some account's file can't be read whole, two accounts
    disagree, the shortcut is gone, or its program is a link that leads nowhere. Nothing is written or offered, and
    only a disagreement makes anything change hands. was: _owner, already read."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return False
    if not installs.shortcuts(STEAM).sure:
        return True
    who, was = _who(appid), _owner(appid) if was is None else was
    if who is None:
        if was.get("real") or was.get("conflict"):
            return True
        try:
            was = _owner(appid, sure=True)
            return bool(was.get("real") or was.get("conflict"))
        except OSError:  # (somebody's or nobody's: it can't be told)
            return True
    # its program isn't there: known only if its data is already tied to that very file (a card taken out)
    return bool(who.get("conflict")) or (not os.path.exists(who["real"]) and was.get("real") != who["real"]
                                         and was.get("program") in (None, who["program"]))


def _unconfirmed(appid: int, was: dict | None = None) -> bool:
    """The shortcut's options changed in a way that may open another game. What it has stays, but whatever depends on
    which game it is waits: until the options are as they were, or the player asks to search again
    (forget_detection), which starts over with the ones it has now. was: _owner, already read."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return False
    who, was = _who(appid), _owner(appid) if was is None else was
    if not who or who.get("conflict"):
        return False
    if who.get("mixed"):  # two accounts with different ones, from the start or not
        return was.get("unsure") != who["unsure"]
    return bool(was.get("real") and was.get("unsure") is not None and was["unsure"] != who["unsure"])


def _not_its_turn(appid: int) -> dict | None:
    """What an action that depends on which game this is answers while that isn't known or confirmed; None: go on."""
    if _unknown_owner(appid):
        why = "err.write.unknownGame" if installs.shortcuts(STEAM).sure else "err.write.shortcutsFile"
        return {"ok": False, "code": "outside", "rolled_back": True, "error": tr(why)}
    if _unconfirmed(appid):
        return {"ok": False, "code": "identity", "rolled_back": True, "error": tr("err.write.identity")}
    return None


def _standing(appid: int, sure: bool = False) -> str:
    """One name for the game that what's kept under this id belongs to now ("" for a Steam game, or nobody yet): it changes only when
    the data changes hands. sure: raises OSError when it can't be read now, that otherwise is "" too."""
    who = _owner(appid, sure=sure) if int(appid) >= STEAM_SHORTCUT_MIN else {}
    return _tenant(who) if who.get("real") or who.get("conflict") else ""


def _session_owner(appid: int) -> str:
    """Whose the data are as a session begins. If it can't be told, a name that's nobody's: what's played is recorded as ever, and nothing of it is noted on whoever's there later."""
    if int(appid) >= STEAM_SHORTCUT_MIN:
        _another_now(appid)  # (a new one, that Steam was still writing when it was looked at: it's noted now)
    try:
        return _standing(appid, sure=True)
    except OSError as e:
        decky.logger.error(f"Whose {appid} is as it's opened: {e}")
        return "\n(not known)"


def _closed_whose(appid: int, ses: dict | None) -> str:
    """Whose the data were as the session that's being closed began; with none, as its close begins. As in _session_owner, a name that's nobody's if it can't be told."""
    if ses and "owner" in ses:
        return ses["owner"]
    try:
        return _whose_record(appid)
    except NotKnown:
        return "\n(not known)"


def _whose(appid: int) -> str:
    """_standing for the panel: it's handed out with a game's data and comes back with what was worked out from them. It says nothing of
    the program, only whether it's still the same one ("" for a Steam game: always)."""
    who = _standing(appid)
    return hashlib.sha256(who.encode("utf-8", "surrogateescape")).hexdigest()[:16] if who else ""


_HANDS: dict = {}  # how many times each shortcut's data has changed hands since the plugin started
_LEFT: dict = {}  # {shortcut: {_whose of what's given way to another one since the plugin started: its _game_of}}
READ_TRIES = 3


def _held(appid: int) -> tuple | None:
    """What stays the same while a shortcut goes on being the same game's, and doesn't come back to what it was if it's another's for a
    while (A → B → A): taken before and after reading in several steps, it says whether all of it was read of one. None: a Steam game."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return None
    program = _owner(appid).get("program")  # (a link on its way may lead elsewhere for a moment too)
    return _HANDS.get(int(appid), 0), _standing(appid), installs.written(STEAM), _links_on(Path(program)) if program else None


def _of_another(appid: int, told: dict | None) -> bool:
    """What the panel says was worked out from another game's data: the shortcut changed hands since it was given them, or it doesn't say
    whose they were."""
    return int(appid) >= STEAM_SHORTCUT_MIN and (told or {}).get("whose") != _whose(appid)


def _changed_since(appid: int, owner: str | None = None) -> dict | None:
    """_not_its_turn, asked again after waiting for something: the shortcut may have become another game's meanwhile,
    and with owner (_standing, from before the wait) its data may already have changed hands."""
    if (no := _not_its_turn(appid)):
        return no
    if _another_now(appid) or (owner is not None and owner != _standing(appid)):
        return {"ok": False, "code": "outside", "rolled_back": True, "error": tr("err.write.outside")}
    return None


def _power_logged() -> dict:
    """What each game was measured to draw, as it's saved; {} only if it never was. Raises OSError if it can't be read now, and ValueError if it isn't as it's written:
    neither is an empty one, and nothing is to be saved over it by that."""
    try:
        text = POWER_LOG.read_text()
    except FileNotFoundError:
        return {}
    log = json.loads(text)
    if not isinstance(log, dict):
        raise ValueError("not a list of games")
    return log


def _power_log_looked() -> dict:
    """_power_logged, with the log's turn. One that isn't as it's written may be an earlier version's process writing it, so ValueError is raised too; only if it's still the very same a while
    later is it a damaged one: it's set aside whole, and there's none."""
    try:
        return _power_logged()
    except ValueError as e:
        if not _damaged(POWER_LOG, e):
            raise
        return {}


def _stores() -> tuple:
    """Everything kept under an app id: ({name: folder with "<app id>.*" files}, [JSON files keyed by app id])."""
    return ({"captures": CAPTURES_DIR, "overrides": OVERRIDES_DIR, "presets_seen": PRESETS_SEEN_DIR, "seen": SEEN_DIR,
             "applied": APPLIED_DIR, "discovered": DISCOVERED_DIR, "learn": LEARN_DIR, "profiles": USER_PROFILES_DIR},
            [SESSIONS, EVIDENCE, TUNE_FILE, LAB_FILE, CRASHES, POWER_LOG, PDC_PENDING, NATIVE_TDP])


# what the panel and the search write on their own, without the player having done anything with the game
_BY_ITSELF = {("discovered", "json"), ("discovered", "baseline.json"), ("learn", "closes"), ("learn", "passive.json"),
              ("learn", "last.json"), ("applied", "last.json"), ("applied", "op.json")}


def _anything_kept(appid: int) -> bool:
    """Something the player did, asked for or taught is kept under this id (not just what a search or a look leaves)."""
    dirs, shared = _stores()
    game = _install_note(appid).get("game")
    if game and any(k == f"{int(appid)}@{game}" for k in trial.Store(TRIALS).load()):
        return True
    if _stamps(appid) or set(_get_last(appid) or {}) - {"panel", "obs_epoch", "obs"}:
        return True
    if any((name, f.name.partition(".")[2]) not in _BY_ITSELF for name, d in dirs.items() for f in d.glob(f"{int(appid)}.*")):
        return True
    for f in shared:
        try:
            if str(int(appid)) in json.loads(f.read_text()):
                return True
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError):
            return True
    return False


def _other_program(appid: int) -> bool:
    """The shortcut stands for another game than the one its data belongs to (or a change of hands was cut short):
    its program leads to another file, its launcher is told to open another game, or two accounts now disagree. Only
    the very same file, by another path or moved within its drive, is still the same install: not one of the same
    name, size or date (two games may ship one engine), nor one in the shortcut's own prefix (it's the shortcut's,
    whatever it opens). Options that only may say so aren't enough (_unconfirmed), unless they are exactly those of a
    game it stood for before.
    Raises OSError if what's noted of it can't be read or written now: it isn't known. (Taken for nobody's, its data would be noted as whoever's there.)"""
    now = _who(appid)
    if not now:
        return False
    was = _owner(appid, sure=True)
    if was.get("moving"):
        return True
    known = bool(was.get("real") or was.get("conflict"))
    if now.get("conflict") or was.get("conflict"):
        return known and bool(now.get("conflict")) != bool(was.get("conflict"))
    if _unknown_owner(appid, was):
        return False
    st = _program_stat(now["real"])
    if known and (was.get("picks") or "") != now["picks"]:
        return True
    if known and was["real"] != now["real"] and (os.path.lexists(was["real"]) or not was.get("stat") or was["stat"] != st):
        return True
    if _unconfirmed(appid, was):
        if (_box(appid, _tenant({**was, "unsure": now["unsure"]})) / "who.json").exists():
            return True
        if now.pop("mixed", None) and not known:
            return False  # nothing is anyone's yet
        if _anything_kept(appid) or _who(appid).get("mixed"):
            now = {**now, "unsure": was["unsure"]}  # (not taken for granted)
        else:
            _set_aside_discovery(appid, "options")  # nothing depends on it: it starts with the options it has
    now.pop("mixed", None)
    if any(was.get(k) != v for k, v in now.items()) or (st and was.get("stat") != st) or not _install_known(appid).get("program"):  # (its note was lost, and only a copy said so)
        _install_note(appid, **now, stat=st or was.get("stat"))
    return False


def _another_now(appid: int) -> bool:
    """_other_program, or it can't be told now: nothing's done by it"""
    try:
        return _other_program(appid)
    except OSError as e:
        decky.logger.error(f"Whose what's kept of {appid} is isn't known now: {e}")
        return True


def _not_its_own(appid: int) -> bool:
    """What's under the shortcut's id isn't, whole, of the game it opens now, and that couldn't be seen to (no room, a file that can't be
    read). A change of hands noted with nothing moved yet, and the shortcut back at the game it had, leaves everything where it was."""
    try:
        if not _other_program(appid):
            return False
    except OSError:  # what's remembered of it couldn't be written: the same one all the same, or one never noted
        try:
            was, now = _owner(appid, sure=True), _who(appid)
        except OSError:
            return True  # nor read: it isn't known
        same = now and (_tenant(now) == _tenant(was) or (now.get("picks") == was.get("picks") and was.get("stat") and _program_stat(now.get("real") or "") == was["stat"]))
        return bool(was.get("real") and not same)
    was, now = _owner(appid), _who(appid)
    moving = was.get("moving")
    return not (moving and not moving.get("in") and now and _tenant(now) == _tenant(was) and not custody.begun(_box(appid, _tenant(was))))


def _claims(appid: int, note: dict, certain: bool = False) -> dict:
    """{file: its fingerprint now} of the settings files the program that is leaving is known to use: those its copies
    name and the one last detected for it, by looking, at close or in Learn. certain: only those that hold what
    SweetSpot knows (the player says the shortcut is another game, or the same one with other options)."""
    if note.get("conflict"):
        return {}
    paths = {e["path"] for stamp in _stamps(appid) for e in _manifest(appid, stamp).get("files") or []}
    paths |= {note["file"]} if note.get("file") else set()
    spec = _found_file(appid) or "{install}"
    paths |= {str(_expand(spec, appid))} if "{install}" not in spec else set()  # ({install} is the new program's now)
    knows = {(x, h) for stamp in _stamps(appid) for x, w in (_manifest(appid, stamp).get("where") or {}).items()
             for h in w.get("sha") or []} if certain else set()
    return {x: sha for x in paths if not _left_by_another(appid, x) and (sha := _sha(Path(x)))
            and (not certain or (x, sha) in knows)}


def _claims_again(appid: int, tenant: str):
    """The game a shortcut stood for has just closed, after the change: what it saved on closing is its own too."""
    f = custody.box_of(OTHER_PROGRAMS, appid, tenant) / "claims.json"
    try:
        custody.write(f, {x: _sha(Path(x)) or sha for x, sha in json.loads(f.read_text()).items()})
    except (OSError, ValueError, AttributeError):
        pass


def _left_by_another(appid: int, path) -> bool:
    """The file is as another program this shortcut opened left it: that program's, until something rewrites it."""
    if int(appid) < STEAM_SHORTCUT_MIN or not (OTHER_PROGRAMS / str(appid)).exists():
        return False
    for f in (OTHER_PROGRAMS / str(appid)).glob("*/claims.json"):
        try:
            sha = json.loads(f.read_text()).get(str(path))
        except (OSError, ValueError, AttributeError):
            continue
        if sha and sha == _sha(Path(path)):
            return True
    return False


def _change_hands(appid: int, fresh: bool = False):
    """Everything kept under a shortcut's id goes into the box of the game it stood for, and what the one it stands for
    now had, if it did before, comes back. Nothing crosses: copies, records, queued changes, captures, edits, learned
    values, history and AI proposals. Finished on the next call if cut short.
    fresh: the player asked to start over with the options it has now.
    Not while another process of the plugin writes its files or recovers them: what that one notes would be the next game's. It isn't waited for (this
    is on the event loop): OSError, with nothing touched, and it's done the next time it's looked at."""
    copies = _journal(appid).parent
    copies.mkdir(parents=True, exist_ok=True)  # (what's locked: two processes may see the change at once)
    try:
        with _POWER_LOG_LOCK, filesafe.turn(copies, wait=0), _power_log_turn(0):  # (this process's own threads take turns by the lock)
            if fresh or _other_program(appid):  # (the other one may have just done it)
                try:
                    _power_log_looked()  # (custody would set it aside at once, and write another one with this game's alone)
                except ValueError as e:
                    raise OSError(errno.EBUSY, f"{POWER_LOG.name} isn't whole now") from e
                _change_hands_in_turn(appid, fresh)
    except filesafe.Failed as f:
        raise OSError(errno.EBUSY, "another process is writing its files") from f


def _change_hands_in_turn(appid: int, fresh: bool):
    with _INSTALLS_LOCK, _PROFILES_LOCK, _TUNE_LOCK, _last_turn(LAST_WAIT_LOOP), _HISTORY_LOCK:
        left, was = _whose(appid), _game_of(_owner(appid))
        try:
            _hand_over(appid, fresh)
        except BaseException:
            was = _owner(appid)
            if (was.get("moving") or {}).get("in") or custody.begun(_box(appid, _tenant(was))):
                _HANDS[int(appid)] = _HANDS.get(int(appid), 0) + 1  # cut short, but not before touching what it has
            raise
        _if_it_can(appid, lambda a: _obs_stale(a, _whose_record(a)))  # (the one that's there now, before anybody else has its turn. It may be an order that made it change hands)
        _HANDS[int(appid)] = _HANDS.get(int(appid), 0) + 1
        _LEFT.setdefault(int(appid), {})[left] = was


def _hand_over(appid: int, fresh: bool):
    """_change_hands, with its locks taken."""
    now, note = _who(appid), _owner(appid, sure=True)  # (not known, it isn't nobody's: they'd be put away as such)
    dirs, shared = _stores()
    copies = BACKUP_DIR / str(appid)
    moving = note.get("moving")
    if not moving:
        moving = {"from": _tenant(note), "to": now if fresh else _box_like(appid, now), "in": False}
        box = _box(appid, moving["from"])
        custody.write(box / "claims.json", _claims(appid, note, fresh))
        custody.write(box / "who.json", {k: note.get(k) for k in ("real", "picks", "unsure", "conflict", "game")})
        _install_note(appid, moving=moving)
    if not moving["in"]:
        decky.logger.info(f"{appid} opens another program: what belongs to the one before is put away")
        if (last := _get_last(appid) or {}).get("gfx_pending"):  # goes on when its game is back
            _write_own(_last_file(appid), json.dumps({**last, "gfx_waits": True}))
        custody.put_away(appid, _box(appid, moving["from"]), dirs, shared, copies)
        moving = {**moving, "in": True}
        _install_note(appid, moving=moving)
    box = _box(appid, _tenant(moving["to"]))
    custody.bring_back(appid, box, dirs, shared, copies)
    try:
        game = json.loads((box / "who.json").read_text()).get("game")
    except (OSError, ValueError, AttributeError):
        game = moving.get("game")
    if game and moving.get("game") != game:  # noted before the box forgets it, in case this is cut short
        moving = {**moving, "game": game}
        _install_note(appid, moving=moving)
    for f in ("claims.json", "who.json"):
        (box / f).unlink(missing_ok=True)  # its own again
    _install_note(appid, **{"conflict": None, **{k: v for k, v in moving["to"].items() if k != "mixed"}}, stat=_program_stat(moving["to"]["real"] or ""), native=False, moving=None, file=None, game=game,
                  roots=None)


# ---- where a file really is: checked before every write

def _roots(appid: int) -> dict:
    loc = _find_app(appid)
    return {"prefix": Path(loc["prefix"]), "install": Path(loc["install_dir"]) if loc["install_dir"] else None}


def _whereabouts(appid: int, path, install: Path | None = None) -> dict | None:
    """Which of this install's folders a file is in and where that leads once links are followed: {"kind": "prefix" |
    "install" | "home", "root", "real", "rel"}. None: in none of them, or a link inside takes it out of it."""
    path = Path(path)
    roots = _roots(appid)
    roots["install"] = install or roots["install"]
    for kind, root in [*roots.items(), ("home", ludusavi.home_folder(path, appid, HOME))]:
        if root and path.is_relative_to(root):
            try:
                real = root.resolve()
                return {"kind": kind, "root": str(root), "real": str(real), "rel": str(path.resolve().relative_to(real))}
            except (OSError, RuntimeError, ValueError):
                return None
    return None


def _anothers(appid: int, root: Path, real: Path, played: bool = False) -> bool:
    """A folder reached through a link is another install's: its prefix, its install folder, or something in them.
    Another shortcut's program in it says so only of the program's own folder, never of a place that holds many
    (the home folder, a card), nor when it's reached through this game's folder (a tool or a mod loader of it), nor
    once Steam has been seen opening this game there."""
    if not installs.shortcuts(STEAM).sure:
        return True  # (nor can it be told that it isn't)
    theirs = {x for a, r in _steam_apps().items() if a != int(appid) for x in (r["install_dir"], r["prefix"]) if x}
    rows = installs.shortcuts(STEAM)
    theirs |= {str(STEAM / f"steamapps/compatdata/{a}/pfx") for a in rows if a != int(appid)}
    for x in theirs - {str(root)}:  # (Steam gives some games one folder on purpose)
        x = Path(x).resolve()
        if x == real or real.is_relative_to(x) or x.is_relative_to(real):
            return True
    if played or str(real) in {(r or {}).get("real") for r in (_install_note(appid).get("roots") or {}).values()}:
        return False
    for a, r in rows.items():
        if a == int(appid) or not r.get("exe") or Path(r["exe"]).is_relative_to(root):
            continue
        d = installs.shortcut_dir(a, rows, HOME)
        if Path(r["exe"]).resolve().parent == real or (d and real.is_relative_to(d)):
            return True
    return False


def _sha(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _plain(root: Path) -> Path:
    """Where a folder's path says it is. The home folder, or a whole Steam library, may itself be behind a link: the
    manifests Steam reads are there too, so its games are the ones they name."""
    m = re.match(r"(.*/steamapps)/((?:common|compatdata)/.+)$", str(root))
    if m:
        return Path(m.group(1)).resolve() / m.group(2)
    try:
        return HOME.resolve() / root.relative_to(HOME)
    except ValueError:
        return root


def _opened_at(appid: int, kind: str, real: Path) -> bool:
    """Steam has been seen opening this game with its folder there: what says that's where it is now, whatever its files hold."""
    was = (_install_note(appid).get("roots") or {}).get(kind) or {}
    return was.get("by") == "session" and was.get("real") == str(real) and installs.still_marks(was.get("marks"), installs.marks(real))


def _trusted_root(appid: int, kind: str, root: Path, real: Path, played: bool = False) -> bool:
    """The game's install folder or prefix leads where it led when it was first seen. If a link takes it elsewhere,
    something must show it's still this game's: the same folder by its inodes. Its name shows nothing, nor do its programs
    (two games may ship one engine), nor what its files hold (another game's may be the same). A session does (played): Steam
    opened the game there, and that's noted ("by"). A place Steam itself names, with no link, needs no proof."""
    if kind == "home":
        return True  # (never through a link: ludusavi.home_folder)
    with _INSTALLS_LOCK:
        notes = _install_note(appid).get("roots") or {}
        was, now = notes.get(kind), {"real": str(real), "marks": installs.marks(real)}
        plain = real == _plain(root)
        if not now["marks"]:
            return plain  # not there (not installed, or its drive isn't mounted)
        steams = plain and (kind == "prefix" or int(appid) < STEAM_SHORTCUT_MIN)
        ok = not was or played or steams or was["real"] == now["real"] or installs.same_marks(was.get("marks"), now["marks"])
        if played or was and was.get("by") == "session" and was["real"] == now["real"] and installs.still_marks(was.get("marks"), now["marks"]):
            now["by"] = "session"
        # (noted again only when it says something else: the game writes in its folder all the time)
        if ok and was != now and not (was and was["real"] == now["real"] and was.get("by") == now.get("by") and installs.same_marks(was.get("marks"), now["marks"])):
            try:
                _install_note(appid, roots={**notes, kind: now})
            except OSError as e:  # a full drive: looking at a game never fails for this
                decky.logger.error(f"Where {appid} is couldn't be noted: {e}")
        return ok


def _disputed_name(appid: int, folder: Path) -> bool:
    """Another install that may be native answers to the name of this folder in the home folder."""
    name = installs.identities({folder.name})
    rows = installs.shortcuts(STEAM)
    if not rows.sure:
        return True
    for a, r in _steam_apps().items():
        if a != int(appid) and r["install_dir"] and name & installs.identities({r["name"], Path(r["install_dir"]).name}) \
                and _scan(r["install_dir"])["platform"] != "windows":
            return True
    return any(a != int(appid) and r.get("exe") and installs.program(r["exe"]) != "windows"
               and name & installs.identities({r["name"], installs.program_name(Path(r["exe"]).name)}) for a, r in rows.items())


def _still_there(was: dict) -> bool:
    """The very file a copy was taken from is where it was, by its own name and through no link (one left in place of a moved folder isn't it)."""
    x = Path(was.get("real") or "/") / (was.get("rel") or "")
    return bool(was.get("real")) and x.is_file() and os.path.realpath(x) == str(x)


def _target_ok(appid: int, path, was: dict | None = None, moved: bool = True, sure: bool = False) -> bool:
    """Writing this file changes this install's own and nobody else's. was: what a copy recorded about it
    (_whereabouts, with "marks", and "sha": what SweetSpot wrote and what the copy holds). It must lead where it led
    then; when the folder leads elsewhere now, the file itself must be shown to be the same one: by the inodes down to
    its folder, unchanged since by the disk's own word; or, copied to another drive, by Steam having opened the game there, with nothing left where it was and the
    file holding what SweetSpot knows. Holding it isn't enough by itself: another game's may be the same. moved False: nowhere but where it led. A name, or the same program, isn't enough to put a copy back.
    sure: raises OSError if whose the data are can't be read now; otherwise it's False."""
    path = Path(path)
    if _unknown_owner(appid) or (_other_program if sure else _another_now)(appid):
        return False
    now = _whereabouts(appid, path)
    if was and was.get("kind") == "install" and (now or {}).get("kind") != "install" and _program(appid) \
            and installs.inside(_program(appid), was["root"]):
        # the shortcut no longer says the folder is its own (renamed, or another shortcut opens it too), but it still
        # opens the program in it, and this is the file it changed there
        now = _whereabouts(appid, path, Path(was["root"]))
    if now is None or _left_by_another(appid, path):
        return False
    if _unconfirmed(appid) and not (was and _sha(path) in (was.get("sha") or [])):
        return False  # only a copy put back over the very file it was taken from needs no confirmation
    root, real = Path(now["root"]), Path(now["real"])
    if real != _plain(root) and _anothers(appid, root, real):
        return False
    if not was:
        return _trusted_root(appid, now["kind"], root, real)
    if any(was.get(k) != now[k] for k in ("kind", "root", "rel")):
        return False
    if now["kind"] == "home" and _disputed_name(appid, root) and _sha(path) not in (was.get("sha") or []):
        return False  # two installs answer to the folder's name, and the file isn't as SweetSpot left it
    if was["real"] == now["real"]:
        return True
    if not moved:
        return False
    return installs.same_marks(was.get("marks"), installs.marks(real, path.resolve().parent)) \
        or _opened_at(appid, now["kind"], real) and not _still_there(was) and _sha(path) in (was.get("sha") or [])


def _copy_where(appid: int, stamp: str) -> dict:
    """{path: what the copy recorded about it}. Copies from before this was recorded: the file must be where its path
    says, with no link inside its folder; and if the folder is behind a link, the link must be older than the copy."""
    man = _manifest(appid, stamp, provisional=True)  # an operation cut short is judged by what it noted, too
    rec = man.get("where") if isinstance(man.get("where"), dict) else {}
    try:
        at = time.mktime(time.strptime(stamp[:15], "%Y%m%d-%H%M%S"))
    except ValueError:
        at = 0
    out = {}
    for e in man.get("files") or []:
        path, w = Path(e["path"]), _whereabouts(appid, e["path"])
        if rec.get(e["path"]):
            out[e["path"]] = rec[e["path"]]
        elif w:
            root = Path(w["root"])
            before = w["real"] == str(_plain(root)) or all(x < at for x in installs.link_times(root))
            out[e["path"]] = {**w, "rel": str(path.relative_to(root)), "real": w["real"] if before else "",
                              "sha": [x for x in (_sha(BACKUP_DIR / str(appid) / stamp / (e.get("backup") or "-")),) if x]}
        else:
            out[e["path"]] = {"kind": "?", "root": "", "real": "", "rel": ""}
    return out


def _root_is_its_own(appid: int, kind: str, root: Path, played: bool) -> bool:
    real = root.resolve()
    return not (real != _plain(root) and _anothers(appid, root, real, played)) and _trusted_root(appid, kind, root, real, played)


def _root_leads(appid: int) -> dict:
    """{"prefix" | "install": [where it leads, the folder that is]}, as it is now: what a session was opened with, and what it's closed with."""
    out = {}
    for k, r in _roots(appid).items():
        try:
            real = r and r.resolve(strict=True)
            st = real and real.stat()
        except (OSError, RuntimeError):
            continue
        if real:
            out[k] = [str(real), st.st_dev, st.st_ino]
    return out


def _search_scope(appid: int, played: bool = False, opened_there: dict | None = None) -> dict:
    """Where this install's settings may be: the same answer when it's looked at, opened, closed, in Learn and before
    writing. opened_there: {folder: where it leads} of a session that has just ended (Steam opened the game there, and closed it there). played: it has just been
    open. Proton always makes a prefix, so a game played without one is native;
    before that, a folder that doesn't say its platform isn't searched (only the places the index names), and
    neither is a Windows game never opened (what its folder has then are the files it ships)."""
    loc = _find_app(appid)
    prefix = Path(loc["prefix"])
    untrusted = {k for k, r in (("prefix", prefix), ("install", Path(loc["install_dir"] or "/nonexistent")))
                 if r.exists() and not _root_is_its_own(appid, k, r, str(r.resolve()) == (opened_there or {}).get(k))}
    if untrusted:  # it leads to a folder nothing shows to be this game's: not looked into until it's played there
        loc = {"install_dir": None if "install" in untrusted else loc["install_dir"],
               "prefix": str(prefix.with_name("pfx-elsewhere")) if "prefix" in untrusted else loc["prefix"]}
        prefix = Path(loc["prefix"])
    scan = _scan(loc["install_dir"]) if loc["install_dir"] else {"platform": None, "names": set(), "unity": []}
    # (a prefix that isn't trusted is still a prefix: the game runs through Proton)
    opened, kind = prefix.exists() or "prefix" in untrusted, scan["platform"]
    if int(appid) >= STEAM_SHORTCUT_MIN and loc["install_dir"]:  # the program it opens decides
        kind = installs.program((installs.shortcuts(STEAM).get(int(appid)) or {}).get("exe") or "")
    # whatever its programs look like: Proton would have made a prefix
    native = kind == "native" or (not opened and bool(loc["install_dir"])
                                  and (played or bool(_install_note(appid).get("native"))))
    # the index's native places also serve a game whose folder doesn't say what it is, never a Windows one
    home = _native_home(appid, loc, scan) if loc["install_dir"] and (native or kind != "windows") else None
    try:
        hints = ludusavi.resolve(prefix, loc["install_dir"], appid, _app_name(appid), home is not None, HOME)
    except Exception as e:
        decky.logger.error(f"Ludusavi {appid}: {e}")
        hints = {"files": [], "patterns": [], "registry": [], "homes": []}
    return {"appid": int(appid), "loc": loc, "prefix": prefix, "install": loc["install_dir"], "native": (home or []) if native else [],
            "is_native": native, "hints": hints, "untrusted": untrusted,
            "search": opened or native or (kind != "windows" and bool(hints["files"]))}


def _discover(sc: dict) -> list:
    return [c for c in discovery.discover(sc["prefix"], sc["install"], sc["hints"], sc["native"])
            if not _left_by_another(sc["appid"], c["path"])]


def _own_file(path: Path, sc: dict) -> bool:
    """The file is this install's, links followed: checked before writing any."""
    return discovery.in_scope(path, sc["prefix"], sc["install"], [*sc["native"], *(sc["hints"].get("homes") or [])])


def _hints(appid: int) -> dict:
    """Settings locations known to Ludusavi/PCGamingWiki."""
    return _search_scope(appid)["hints"]


def _known_locations(appid: int) -> dict:
    """Where the game stores its settings according to PCGamingWiki/Ludusavi, and whether they are readable."""
    loc = _find_app(appid)
    h = _hints(appid)
    prefix = Path(loc["prefix"])
    files = []
    for p in h["files"][:8]:
        try:
            fmt = discovery.detect_format(p, discovery.read_text(p))
        except Exception:
            fmt = None
        files.append({"file": discovery.to_token(p, prefix, loc["install_dir"]), "format": fmt or "binario"})
    return {"source": "PCGamingWiki (Ludusavi)", "version": ludusavi.version(), "files": files,
            "expected": [discovery.to_token(Path(x), prefix, loc["install_dir"]) for x in h["patterns"]],
            "registry": h["registry"]}


def _known_files(appid: int, profile: dict | None) -> dict:
    """_known_locations, for the panel. With a file that this version can't read, that's what there is: one in a format that can't be read, as any other such, if it's there."""
    out = _known_locations(appid)
    if (no := (profile or {}).get("unsupported") or {}).get("file"):
        out["files"] = [{"file": no["where"], "format": "binario"}] if no.get("where") and _expand(no["where"], appid).exists() else []
    return out


def _expand(path: str, appid: int) -> Path:
    loc = _find_app(appid)
    prefix = loc["prefix"]
    repl = {
        "{prefix}": prefix,
        "{user}": f"{prefix}/drive_c/users/steamuser",
        "{install}": loc["install_dir"] or "",
        "{home}": str(HOME),
    }
    for k, v in repl.items():
        path = path.replace(k, v)
    return Path(path)


# ------------------------------------------------------------------ profiles

_ADAPTERS: dict = {"key": None, "rows": []}  # the bundled profiles that offer themselves to shortcuts


def _shortcut_profiles() -> list:
    """[(file, profile)] of the bundled profiles that say which program they are for (docs/design/u4, section 4)."""
    key = [(str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in sorted(PROFILES_DIR.glob("*.json"))]
    if key != _ADAPTERS["key"]:
        rows = []
        for name, _, _ in key:
            try:
                p = json.loads(Path(name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            need = p.get("shortcut") if isinstance(p, dict) else None
            if isinstance(need, dict) and need.get("executable") and need.get("title") and _can_read(p.get("capture")):
                rows.append((Path(name), p))
        _ADAPTERS.update(key=key, rows=rows)
    return _ADAPTERS["rows"]


def _fits_adapter(appid: int, p: dict) -> bool:
    """This shortcut plays the edition the profile was made for: the program and the settings file say so. Its ID
    and its name alone never do."""
    need, spec = p["shortcut"], p["capture"]
    prefix = Path(_find_app(appid)["prefix"])
    if not installs.game_program(appid, installs.shortcuts(STEAM), prefix, need["executable"], need["title"],
                                 p.get("appid")):
        return False
    path = _expand(spec["file"], appid)
    if not path.is_file() or not discovery.in_scope(path, prefix, None) or _left_by_another(appid, path):
        return False
    try:
        text = _own_text(appid, spec["file"])
        now = {k: GETTERS[spec["format"]](text, k) for k in {f["key"] for pr in p["presets"].values()
                                                           for f in pr.get("files") or []}}
    except Exception:  # noqa: BLE001  (not the profile's format)
        return False
    kind = lambda v: (("number" if (x := autoprofile.Val(v)).kind in ("int", "float") else x.kind), x.wrap)  # noqa: E731
    return bool(now) and all(now[f["key"]] is not None and kind(now[f["key"]]) == kind(f["value"])
                             for pr in p["presets"].values() for f in pr.get("files") or [])


def _bundled_file(appid: int) -> Path | None:
    """The bundled profile this install uses: by Steam's ID, which names the edition; for a shortcut, whose ID says
    nothing, the only one its program and settings file fit."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        f = PROFILES_DIR / f"{int(appid)}.json"
        return f if f.exists() else None
    fits = [f for f, p in _shortcut_profiles() if _fits_adapter(appid, p)]
    return fits[0] if len(fits) == 1 else None


def _bundled_checked(appid: int) -> bool:
    """The plugin ships a profile for this game with graphics settings checked in the game's own menu."""
    try:
        f = _bundled_file(appid)
        p = json.loads(f.read_text(encoding="utf-8")) if f else {}
    except (OSError, json.JSONDecodeError):
        return False
    return bool(p.get("adapter_verified") and (p.get("mapping_verified") or p.get("menu_check") or p.get("checked"))
                and any(pr.get("files") for pr in (p.get("presets") or {}).values()))


def _stored_research(appid: int) -> dict | None:
    """The player's AI proposal for this game, as stored: used or not (a checked bundled profile wins over it)."""
    try:
        data = json.loads((USER_PROFILES_DIR / f"{int(appid)}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("research") else None


def _ai_keys(stored: dict | None) -> dict:
    """{preset: setting keys whose value the AI proposed}, for the table's "AI" mark (design 24)."""
    presets = (stored or {}).get("presets")
    return {k: {f["key"] for f in pr["files"] if isinstance(f, dict) and isinstance(f.get("key"), str)}
            for k, pr in (presets.items() if isinstance(presets, dict) else ()) if isinstance(pr, dict) and isinstance(pr.get("files"), list)}


def _knows(fmt) -> bool:
    return isinstance(fmt, str) and fmt in GETTERS and fmt in SETTERS


def _can_read(spec) -> bool:
    """A game's settings file as a profile or a search says it, that this version knows how to read: which file, in a format it knows."""
    return isinstance(spec, dict) and isinstance(spec.get("file"), str) and bool(spec["file"]) and _knows(spec.get("format"))


def _says_keys(spec: dict) -> bool:
    return isinstance(spec.get("keys"), list) and all(isinstance(k, str) for k in spec["keys"])


def _whole_spec(spec: dict) -> dict:
    """With the list of its settings, though it's empty: without it the file can still be read, and what a priority writes of it is said by each one."""
    keys, skip = spec.get("keys"), spec.get("skip")
    if "skip" in spec and not (isinstance(skip, list) and all(isinstance(k, str) for k in skip)):
        spec = {k: v for k, v in spec.items() if k != "skip"}
    return spec if _says_keys(spec) else {**spec, "keys": [k for k in keys if isinstance(k, str)] if isinstance(keys, list) else []}


def _can_write(f) -> bool:
    """One of a priority's settings, whole and in a format this version knows."""
    return isinstance(f, dict) and all(isinstance(f.get(k), str) and f[k] for k in ("file", "key")) and _knows(f.get("format")) and "value" in f \
        and isinstance(f.get("options") or {}, dict) and all(k not in f or isinstance(f[k], str) for k in ("label", "setting"))


def _is_that_file(appid: int, one: str, other: str) -> bool:
    """Two ways of saying a file that are the same one, whatever links or names there are in between."""
    a, b = _expand(one, appid), _expand(other, appid)
    if os.path.realpath(a) == os.path.realpath(b):
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _writable_set(appid: int, files, unread: str | None = None, nowhere: bool = False) -> bool:
    """A set that can be written whole. unread: a file that's there in a format nobody here knows: what's of it isn't written as if it were another. nowhere: there's one, and it
    doesn't say which."""
    return isinstance(files, list) and all(map(_can_write, files)) and not nowhere and not (unread and any(_is_that_file(appid, f["file"], unread) for f in files))


def _only_what_it_can(data: dict) -> dict:
    """A profile without what this version can't read nor write (another version's, or written by hand): its file, and each priority whole, never half of one. They're
    left out as it's read, so nothing further on takes a format it doesn't know, and it's said ("unsupported"): not being able to touch the graphics isn't not having found
    them, and nothing else is looked for in their place. The rest of the game goes on: its measurements, its watts and its FPS. The file itself isn't changed."""
    data.pop("unsupported", None)  # (it's worked out here each time: what a file says of it isn't)
    cap, off = data.get("capture"), set()
    # Not there, or null in a profile that says none, there's no file told. Anything else that isn't one, empty too, is one that can't be read
    bad = cap is not None and not _can_read(cap)
    where = cap["file"] if bad and isinstance(cap, dict) and isinstance(cap.get("file"), str) and cap["file"] else None
    if "presets" in data and not isinstance(data["presets"], dict):
        data["presets"], off = {}, set(PRESETS)  # it says something of them, and nobody knows what: none is filled in by itself. (With no word of them, they are)
    presets = data.get("presets") or {}
    # what goes along, of another shape, is as if it weren't there; but which settings the game's menu hides: not knowing that, none is written
    menus = data.get("menus")
    if "menus" in data and not (isinstance(menus, dict) and all(isinstance(v, dict) for v in menus.values())):
        del data["menus"]
    if not isinstance(data.get("menu_names") or {}, dict):
        del data["menu_names"]
    hidden = data.get("not_in_menu")
    blind = hidden is not None and not (isinstance(hidden, list) and all(isinstance(k, str) for k in hidden))
    if blind:
        del data["not_in_menu"]
        off = set(PRESETS)
    for goal, pr in list(presets.items()):
        if not isinstance(pr, dict):
            del presets[goal]
            off.add(goal)
            continue
        for k, kind in (("settings", dict), ("fitted", list)):
            if k in pr and not isinstance(pr[k], kind):
                del pr[k]
        for k in ("target_fps", "tdp_w"):
            if pr.get(k) is not None and firstguess._n(pr[k]) is None and pr[k] != 0:  # (not a number: as if it didn't say)
                del pr[k]
        if "files" in pr and (blind or not isinstance(pr["files"], list) or pr["files"] and not _writable_set(data["appid"], pr["files"], where, bad and not where)):
            del pr["files"]
            off.add(goal)
    if bad:
        del data["capture"]
    elif cap is not None:
        data["capture"] = _whole_spec(cap)
    if bad or off:
        data["unsupported"] = {"file": bad, "where": where, "goals": sorted(off)}
        if (said := (data["appid"], bad, *sorted(off))) not in _UNSUPPORTED_SAID:  # (its profile is asked for all the time)
            _UNSUPPORTED_SAID.add(said)
            decky.logger.info(f"Settings of {data['appid']} this version can't read or write: file {bad}, priorities {sorted(off)}")
    return data


_UNSUPPORTED_SAID: set = set()


def _read_profile_file(appid: int):
    # User profiles take precedence, except one generated by the research when the plugin ships a checked one:
    # the generated values are partly guessed and cover fewer settings
    for d in (USER_PROFILES_DIR, PROFILES_DIR):
        f = d / f"{appid}.json" if d == USER_PROFILES_DIR else _bundled_file(appid)
        if f and f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    decky.logger.error(f"Invalid profile {f}: not a game's")
                    continue
                if d == USER_PROFILES_DIR and data.get("research") and _bundled_checked(appid):
                    continue
                data["_source"] = "usuario" if d == USER_PROFILES_DIR else "incluido"
                data["appid"] = int(appid)  # one profile may serve several shortcuts: each answers as itself
                return _only_what_it_can(data)
            except (OSError, ValueError) as e:
                decky.logger.error(f"Invalid profile {f}: {e}")
    return None


_OWN_FAILED = contextvars.ContextVar("sweetspot_own_failed", default=None)  # while something's worked out with them (_own_looks): the files of the player's own values that couldn't be read for it


def _own_failed(kind: str):
    if (failed := _OWN_FAILED.get()) is not None:
        failed.add(kind)


@contextlib.contextmanager
def _own_looks(failed: set | None = None):
    """→ the files of the player's own values that couldn't be read by whatever's looked at in it, also on another thread, as it goes (added to those given)."""
    failed, outer = set() if failed is None else failed, _OWN_FAILED.get()
    token = _OWN_FAILED.set(failed)
    try:
        yield failed
    finally:
        _OWN_FAILED.reset(token)
        if outer is not None:
            outer |= failed  # (who looks at more than this has to know too)


def _own_unread(profile: dict | None) -> bool:
    """This very profile was put together without some values the player set or captured, that couldn't be read then or are damaged: that isn't there being none. What it proposes isn't written,
    accepted nor taken for a change."""
    return bool((profile or {}).get("own_unread"))


def _load_captures(appid: int) -> dict:
    """{priority: what the player captured}, as it's kept: one that can't be written now is there too (_load_profile). A file that's read whole and isn't a list of priorities names none."""
    f = CAPTURES_DIR / f"{appid}.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:  # (only this is there being none: exists() says no too when it can't be told)
        return {}
    except (OSError, ValueError):  # (not JSON, or not even text)
        _own_failed("captures")
        return {}
    return d if isinstance(d, dict) else {}


def _found(appid: int):
    """What was found by searching, as it's kept, whatever it says. None: nothing."""
    f = DISCOVERED_DIR / f"{appid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, ValueError):  # (not JSON, or not even text)
        return None


def _found_file(appid: int) -> str | None:
    """Which file it is, though it can't be read."""
    d = _found(appid)
    return d["file"] if isinstance(d, dict) and isinstance(d.get("file"), str) and d["file"] else None


def _load_discovered(appid: int):
    """What was found by searching. None: nothing, or something this version can't read (_found_unread)."""
    d = _found(appid)
    return _whole_spec(d) if _can_read(d) and _says_keys(d) else None


def _found_unread(appid: int) -> bool:
    """A file was found, by another version, and this one can't read it: it's kept as it is, and none is looked for in its place."""
    d = _found(appid)  # (a search always says which settings it found: without them it isn't one of this version's)
    return d is not None and not (_can_read(d) and _says_keys(d))


def _save_discovered(appid: int, cand: dict, method: str) -> dict:
    spec = {"file": cand["file"], "format": cand["format"], "keys": cand["keys"],
            "engine": cand.get("engine"), "method": method, "source": cand.get("source"),
            "detected_at": time.strftime("%Y-%m-%d %H:%M"), "rev": SPEC_REV}
    for k in ("template", "observed"):  # evidence that the file is a copy, or that the game was seen writing it
        if cand.get(k):
            spec[k] = True
    DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    (DISCOVERED_DIR / f"{appid}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False))
    if int(appid) >= STEAM_SHORTCUT_MIN and cand.get("path"):
        _install_note(appid, file=str(cand["path"]))  # its program's, if the shortcut opens another one later
    return spec


def _closes(appid: int) -> int:
    """Times the game was played and closed without its settings file being found."""
    try:
        return int((LEARN_DIR / f"{appid}.closes").read_text())
    except (OSError, ValueError):
        return 0


SPEC_REV = 3  # discoveries saved with the 00B rules (templates by folder, rival copies by evidence) and U4's (saves)


def _seen_in_use(spec: dict) -> bool:
    """The game was seen writing the file (Learn, or a play session), or the player chose it: not a guess."""
    return bool(spec.get("observed")) or spec.get("method") in ("aprendizaje", "manual")


def _set_aside_discovery(appid: int, why: str):
    """A discovery that's no longer believed: moved aside (kept for diagnosis), never deleted. The copies, the record
    of what was applied and the player's captures stay: Restore still goes back."""
    if _ONLY_LOOKING.get():
        return
    stamp = time.strftime("%Y%m%d-%H%M%S")
    aside = DISCOVERED_DIR / "superseded"
    aside.mkdir(parents=True, exist_ok=True)
    for n in (f"{appid}.json", f"{appid}.baseline.json"):
        f = DISCOVERED_DIR / n
        if f.exists():
            os.replace(f, aside / f"{n[:-5]}.{why}-{stamp}.json")


def _drop_wrong_file(appid: int):
    """A file taken by searching is judged again with the current rules: forgotten (set aside) when a search today
    would not take it, so the right one can be found.
    - Any version's guess that is nearly empty of graphics settings, unless SweetSpot wrote to it or the player
      captured from it, or nothing better is found.
    - An earlier version's guess (no SPEC_REV) that is a template or backup copy by its folders, or a copy of
      settings the evidence shows the game doesn't use (another copy is in use).
    What the game was seen using or the player chose, checked profiles and the player's captures are kept."""
    spec = _load_discovered(appid)
    if not spec:
        return
    owner = _standing(appid)

    def aside(why):
        if not _changed_since(appid, owner):  # (the search took a while: it may be another game's by now)
            _set_aside_discovery(appid, why)
    path = _expand(spec["file"], appid)
    sc = _search_scope(appid)
    if sc["untrusted"] or not installs.shortcuts(STEAM).sure:
        return  # its folder leads elsewhere for now: nothing is written there, and what was known isn't forgotten
    if not path.exists() or (not sc["prefix"].exists() and not sc["install"] and not _program(appid)):
        return  # uninstalled, or its drive isn't mounted: nothing to compare with
    if not _own_file(path, sc):  # however it was found: it would never be written
        decky.logger.info(f"Settings file of {appid} set aside (not this install's own): {spec['file']}")
        return aside("not-own")
    if not str(spec.get("method", "")).startswith("auto") or _seen_in_use(spec):
        return
    legacy = spec.get("rev") != SPEC_REV
    if legacy:
        if discovery.save_at(path, sc["prefix"], sc["install"], sc["native"]) and path not in sc["hints"].get("exact", ()):
            decky.logger.info(f"Settings file of {appid} set aside (a saved game): {spec['file']}")
            return aside("save")
        if discovery.template_at(path, sc["prefix"], sc["install"], sc["native"]):
            decky.logger.info(f"Settings file of {appid} set aside (a template or backup copy): {spec['file']}")
            return aside("template")
        found = _discover(sc)
        me = next((c for c in found if c.get("file") == spec["file"]), None)
        if me:
            why = {}
            pick = discovery.in_use(me, found, why)
            if pick is not None and pick is not me and discovery.rivals(me, pick):
                decky.logger.info(f"Settings file of {appid} set aside (another copy is in use): {spec['file']}")
                return aside("unused-copy")
            if why.get("reason"):
                decky.logger.info(f"Settings file of {appid} set aside (copies nothing tells apart): {spec['file']}")
                return aside("ambiguous")
        if _changed_since(appid, owner):
            return
        spec["rev"] = SPEC_REV
        _write_atomic(DISCOVERED_DIR / f"{appid}.json", json.dumps(spec, indent=2, ensure_ascii=False))
    if _applied_file(appid).exists() or not discovery.is_weak(spec) or _load_captures(appid):
        return
    hints, why = sc["hints"], {}
    best, _ = discovery.choose(_discover(sc), hints, _closes(appid), why)
    if (best or {}).get("file") == spec["file"] or not (best or hints["patterns"]) or why.get("reason"):
        return  # (nothing better: an ambiguous search or only templates keep the file it had)
    decky.logger.info(f"Settings file of {appid} dropped: {spec['file']}")
    aside("weak")


def _auto_detect(appid: int):
    """Automatic detection (only if there is no capture spec yet)."""
    if _not_its_turn(appid) or _found_unread(appid):
        return None
    if _another_now(appid):  # (notes whose it is, if nothing did)
        return None
    owner = _standing(appid)
    sc = _search_scope(appid)
    if not sc["search"]:
        return None
    best, _ = discovery.choose(_discover(sc), sc["hints"], _closes(appid))
    if not best or _changed_since(appid, owner):
        return None
    decky.logger.info(f"Detected settings for {appid}: {best['file']} ({best['format']}, {len(best['keys'])} keys)")
    return _save_discovered(appid, best, "auto")


@contextlib.contextmanager
def _if_free(lock):
    """The lock, only if nobody has it: whoever asks may have one that's taken after it, and can't wait. → whether it was taken"""
    got = lock.acquire(blocking=False)
    try:
        yield got
    finally:
        if got:
            lock.release()


def _first_copy(appid: int, path: Path) -> tuple:
    """(what a settings file was before the first Optimize, from its copy, whether that one's confirmed); (None, True): it hasn't had any.
    One not confirmed yet is of an Optimize under way, or cut short: the file may hold what it writes."""
    root, pending = BACKUP_DIR / str(appid), None
    for stamp in sorted(p.name for p in root.glob("*") if p.is_dir()) if root.exists() else []:
        man = _manifest(appid, stamp, provisional=True)
        if (man.get("kind") or "optimize") != "optimize":  # a copy taken before a restore may hold optimized values
            continue
        hit = next((e for e in man.get("files") or [] if e["path"] == str(path) and e.get("backup")), None)
        if hit and (root / stamp / "manifest.json").exists():
            return root / stamp / hit["backup"], True
        pending = pending or (hit and root / stamp / hit["backup"])
    return pending, not pending


def _links_on(path: Path) -> list | None:
    """Every link followed to get to a file, each as the disk has it: one that's been taken away and put back isn't the same, though it leads
    to the same place. None: it can't be told."""
    out, todo, at = [], list(path.parts[1:]), Path(path.anchor)
    try:
        while todo:
            x = todo.pop(0)
            if x == "..":
                at = at.parent
                continue
            st = os.lstat(at / x)
            if not os.path.islink(at / x):
                at = at / x
                continue
            to = os.readlink(at / x)
            out.append((str(at / x), to, st.st_dev, st.st_ino, st.st_ctime_ns))
            if len(out) > 40:
                return None
            todo = [p for p in Path(to).parts if p != "/"] + todo
            at = Path("/") if os.path.isabs(to) else at
    except OSError:
        return None
    return out


def _noted(appid: int) -> dict:
    """_owner without waiting for anybody: INSTALLS is put in place whole, and whoever reads a game's settings may have a lock that's taken
    after _INSTALLS_LOCK."""
    try:
        note = (_installs_read() or {}).get(str(appid))
    except (OSError, ValueError, AttributeError):
        note = None
    return _owner(appid, note if isinstance(note, dict) else {})


def _its_place(appid: int, token: str, path: Path, note: dict) -> tuple:
    """(where a settings file really is, links followed, whether that's known to be its own). (None, False): it's somewhere else than this
    very install, by what's noted of it (a shortcut's program, where a link was seen to lead) and not by where a link leads as this is
    asked. It has to be that very folder, for another's may hold it. token: as the file is said; path: already expanded."""
    try:
        real = path.resolve()

        def leads(there: Path, kind: str) -> tuple:
            """No link, or one that leads where it was seen to (_trusted_root). Never seen: it can't be told"""
            was = ((note.get("roots") or {}).get(kind) or {}).get("real")
            plain = there.resolve() == _plain(there)
            return plain or not was or was == str(there.resolve()), plain or bool(was)
        sure = True
        if token.startswith("{install}/"):
            there = Path(str(path)[:-len(token[len("{install}"):])])
            if int(appid) < STEAM_SHORTCUT_MIN:
                mine, sure = leads(there, "install")
            else:  # (nothing noted yet: the one it opens)
                exe, sure = note.get("real") or (_who(appid) or {}).get("real"), bool(note.get("real"))
                mine = bool(exe) and there.resolve() == installs.folder_of(exe)
        elif token.startswith(("{prefix}/", "{user}/")):
            there = _roots(appid)["prefix"]
            mine, sure = leads(there, "prefix")
        elif token.startswith("{home}/"):
            there = ludusavi.home_folder(path, appid, HOME)  # (its own folder there, that's never a link; what it's in may be)
            mine = there is not None
        else:
            return real, False
        return (real, sure) if mine and real.is_relative_to(there.resolve()) else (None, False)
    except (OSError, RuntimeError, ValueError):
        return None, False


def _its_text(appid: int, token: str, instead=None) -> tuple | None:
    """What a game's settings file says: (its text, where it is, what was read in its place, whether it's known to be its own, the links on
    its way as they were); no text: there's none. None: what's there, or what was opened, isn't that install's, or it changed as it was read. It's to be read again, and
    nothing of it told. instead: gives a copy of it, or None. Waits for nobody and has no lock."""
    note = _noted(appid)
    path = _expand(token, appid)
    links = _links_on(path)
    place, sure = _its_place(appid, token, path, note)
    if place is None:
        return None
    copy, opened = instead(path) if instead else None, []
    if not (copy or place).exists():
        return None if copy else (None, path, None, sure, links)
    try:
        text = _read_raw(copy or place, opened)
    except FileNotFoundError:
        return None  # it's just gone (an Optimize undone takes its copy with it)
    if not copy and opened != [str(place)] or _links_on(path) != links or _noted(appid) != note:
        return None
    return text, path, copy, sure, links


class _NotItsOwn(OSError):
    """What's where a game's file should be isn't that install's now."""


def _own_text(appid: int, token: str, raw: bool = False) -> str | None:
    """What a settings file says, for whoever shows it, compares it or goes by it: always by here (_its_text). None: there's none. Raises
    _NotItsOwn, an OSError like any file that can't be read. raw: with its line endings as they are."""
    for _ in range(READ_TRIES):
        if (got := _its_text(appid, token)) is not None:
            return got[0] if raw or got[0] is None else got[0].replace("\r\n", "\n")
    raise _NotItsOwn(f"{token} of {appid} isn't in its own place now")


def _baseline(appid: int, spec: dict) -> dict:
    """The game's original values (before any change of ours), saved once: as this game's, only if it's known to have been the one there
    from before they're read until they're written, and with no Optimize in between. Never waiting for a change of hands (_commit reads
    them with _LAST_LOCK, that it takes after _INSTALLS_LOCK), nor holding it up while they're read: if any of it isn't known, they
    aren't saved, and the next one that reads them does it. {}: they couldn't be read from its own file; another's are never told."""
    f = DISCOVERED_DIR / f"{appid}.baseline.json"

    def kept() -> dict | None:
        try:
            data = json.loads(f.read_text())
            return data["values"] if data.get("file") == spec["file"] and set(spec["keys"]) <= set(data["values"]) else None
        except (OSError, ValueError, KeyError):
            return None

    def its_own() -> bool:
        return int(appid) < STEAM_SHORTCUT_MIN or not (_not_its_turn(appid) or _not_its_own(appid))
    getter = GETTERS[spec["format"]]
    for _ in range(READ_TRIES):  # (again, from its copy, if it's optimized meanwhile)
        if (have := kept()) is not None:
            return have
        with _if_free(_INSTALLS_LOCK) as known:
            known = known and its_own()
            held = _held(appid) if known else None
        got = _its_text(appid, spec["file"], lambda path: _first_copy(appid, path)[0])
        if got is None:
            continue
        text, path, copy, sure, links = got
        if text is None:
            return {}
        text, values = text.replace("\r\n", "\n"), {}
        for k in spec["keys"]:
            try:
                values[k] = getter(text, k)
            except Exception:
                values[k] = None
        if _links_on(path) != links:
            continue  # it led somewhere else for all of the read, and doesn't any more
        if not known or not sure or _ONLY_LOOKING.get():
            return values
        with _if_free(_INSTALLS_LOCK) as free:
            if not free:
                return values
            if held != _held(appid):
                continue  # another game's by now, maybe
            if not its_own():
                return values
            if (have := kept()) is not None:  # somebody else has kept them, and theirs may be from before
                return have
            if _first_copy(appid, path) == (copy, True):
                DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"file": spec["file"], "values": values}, ensure_ascii=False))
                return values
            if copy and not _first_copy(appid, path)[1]:
                return values  # (an Optimize is under way, and these are from its copy)
    decky.logger.warning(f"Original values {appid}: its own file can't be read now")
    return {}


def _second_places(files: list) -> dict:
    """{the second place where Unreal keeps a quality group (CustomScalabilityGroupSettings): the entry of the group's own (sg.*)}, by _gkey.
    They go by the label both have, in one file, and only when it says which: not with none, nor with one that several share."""
    own, second = {}, {}
    for f in files or []:
        lab, key = f.get("label"), str(f.get("key"))
        if not isinstance(lab, str) or not lab.strip():
            continue
        side = second if "CustomScalabilityGroupSettings" in key else own if key.rpartition("/")[2].startswith("sg.") else None
        if side is not None:
            side.setdefault((f.get("file"), lab), {})[_gkey(f)] = f
    return {c: next(iter(own[at].values())) for at, cs in second.items() for c in cs if len(cs) == 1 and len(own.get(at) or ()) == 1}


def _unreal_optimal(appid: int, spec: dict, data: dict, pr: dict, preset: str):
    """Unreal games whose quality groups' values are known (the game's own presets or a checked profile): each
    group takes the optimal value for the goal, the same one the panel's "Optimal" column shows (advisor/optimal.py),
    so a goal never comes out below a lower one. Its mirror in CustomScalabilityGroupSettings follows."""
    try:
        cur = _read_values(appid, spec)
        scales = _scales(appid, spec, cur, data)
    except Exception as e:
        decky.logger.error(f"Unreal optimal {appid}: {e}")
        return
    moved = {}
    for f in pr.get("files") or []:
        sc = scales.get(f["key"])
        if "CustomScalabilityGroupSettings" in f["key"] or not sc or sc.get("source") not in ("presets", "profile"):
            continue
        name = autoprofile._base_name(spec["format"], f["key"])
        val, _ = optimal.optimal(f["key"], name or f["key"], sc, cur.get(f["key"]), preset)
        n = optimal._num(val) if val is not None else None
        if n is not None:
            n = int(n) if float(n).is_integer() else n  # quality levels are whole; a learned scale may not be
            f["value"] = n
            moved[_gkey(f)] = n
    pairs = _second_places(pr.get("files"))
    for f in pr.get("files") or []:
        if (group := pairs.get(_gkey(f))) and _gkey(group) in moved:
            f["value"] = moved[_gkey(group)]


# what an Unreal goal takes from how the game's file is right now (its window, its resolution), not from the recommendation
UE_FITTED = ("FullscreenMode", "LastConfirmedFullscreenMode", "PreferredFullscreenMode", "ResolutionSizeX", "ResolutionSizeY",
             "LastUserConfirmedResolutionSizeX", "LastUserConfirmedResolutionSizeY", "DesiredScreenWidth", "DesiredScreenHeight",
             "sg.ResolutionQuality", "ResolutionQuality")


# What's worked out of a priority as it's loaded: never what a file says of it
_WORKED_OUT = ("captured_at", "captured_count", "like", "like_why", "overridden", "fitted", "target_user", "tdp_profile", "tdp_tuned", "tdp_new", "tdp_estimate", "tdp_first", "tdp_before")


def _its_own_word(data: dict, disc: dict | None) -> None:
    """Takes out of a profile what only SweetSpot can say, that its file may say too: that a priority was captured by the player (CAPTURES_DIR does), that its values were worked
    out from the game's own file (_load_profile does), that the file was seen in use (disc, what was found here, does), or that it's Unreal's (_truly_unreal does). Those let graphics nobody checked be written.
    A proposal of the research is kept as one: it's a profile of the player's, and each setting is of the file it was asked about."""
    cap, presets = data.get("capture"), data.get("presets")
    if data.get("adapter_verified") is not True:
        if "adapter_verified" in data:
            data["adapter_verified"] = False
        if isinstance(cap, dict):
            ours = disc if isinstance(disc, dict) and all(disc.get(k) == cap.get(k) for k in ("file", "format")) else {}
            cap = data["capture"] = {k: v for k, v in cap.items() if k != "observed" and (k, v) not in (("method", "aprendizaje"), ("method", "manual"), ("engine", "Unreal Engine"))}
            cap.update({k: ours[k] for k in ("method", "observed") if ours.get(k)})
    for pr in presets.values() if isinstance(presets, dict) else ():
        if isinstance(pr, dict):
            for k in _WORKED_OUT:
                pr.pop(k, None)
            for f in pr["files"] if isinstance(pr.get("files"), list) else ():
                if isinstance(f, dict):
                    f.pop("tuned_new", None)
            if "engine_auto" in pr and not _proposed(data, pr):
                del pr["engine_auto"]


def _truly_unreal(appid: int, spec: dict | None, data: dict, own: bool) -> dict | None:
    """What's known of the settings file, once it's told whether it's Unreal's: that adds settings to it, and neither its name (what a search goes by) nor a profile's word is enough. It's in
    its place, and there's a setting of Unreal's in it; not there yet, its place has to do, for nothing's written till it is. own: it's the profile that says which file it is, so it may be
    Unreal's though nobody said. A checked profile that says its engine is believed."""
    if not spec or spec.get("format") != "ini":
        return spec
    spec = {k: v for k, v in spec.items() if k != "unreal"}
    checked, said = bool(data.get("adapter_verified")), engines.is_unreal(spec)
    if checked and spec.get("engine") == "Unreal Engine":
        return spec
    there = engines.unreal_place(spec.get("file"))
    if not said and not (there and own and not checked):
        return spec
    try:
        text = _own_text(appid, spec["file"], raw=True)
        inside = engines.unreal_inside(text) if text is not None else said
    except _NotItsOwn:
        return {**spec, "keys": []}  # it can't be told now, nor which settings it has: nothing's proposed for it, as Unreal's or any other
    except (OSError, ValueError):
        inside = False
    if there and inside:
        return spec if said else {**spec, "engine": "Unreal Engine"}
    return {**{k: v for k, v in spec.items() if (k, v) != ("engine", "Unreal Engine")}, "unreal": False} if said else spec


def _proposed(data: dict, pr: dict) -> bool:
    """A priority as the research leaves it (research.to_profile)."""
    cap, files = data.get("capture"), pr.get("files")
    return bool(data.get("_source") == "usuario" and data.get("research") and pr["engine_auto"] == "IA" and isinstance(cap, dict) and isinstance(cap.get("keys"), list)
                and isinstance(files, list) and files and all(isinstance(f, dict) and not f.get("create") and f.get("key") in cap["keys"]
                                                             and all(f.get(k) == cap.get(k) for k in ("file", "format")) for f in files))


def _load_profile(appid: int):
    """Game profile with the user's captured settings merged in. It says itself whether the player's own values could be read as it was put together (_own_unread)."""
    with _own_looks() as failed:
        data = _put_together(appid)
    if data is not None:
        data.pop("own_unread", None)  # (whatever a file says of it)
        if failed:
            data["own_unread"] = sorted(failed)
    return data


def _put_together(appid: int):
    data = _read_profile_file(appid)
    disc, unread = _load_discovered(appid), _found_unread(appid)
    if not data and not disc and not unread:
        return None
    if not data:
        data = {"appid": appid, "presets": {}, "_source": "auto"}
    if unread and not data.get("capture") and not (data.get("unsupported") or {}).get("file"):
        # (a profile that doesn't say its file, and the one that was found can't be read: what's of it isn't written either)
        where, goals = _found_file(appid), set((data.get("unsupported") or {}).get("goals") or [])
        for goal, pr in (data.get("presets") or {}).items():
            if pr.get("files") and not _writable_set(appid, pr["files"], where, not where):
                del pr["files"]
                goals.add(goal)
        data["unsupported"] = {"file": True, "where": where, "goals": sorted(goals)}
    off = set((data.get("unsupported") or {}).get("goals") or [])  # these aren't filled in with anything else
    refs = {g: _reference(data, g) for g in optimal.GOALS}  # as its file says it, before anything below fills it in
    _its_own_word(data, disc)
    said = {g for g in optimal.GOALS if ((data.get("presets") or {}).get(g) or {}).get("files")}
    if disc and not data.get("capture") and not (data.get("unsupported") or {}).get("file"):
        data["capture"] = disc
    spec = _truly_unreal(appid, data.get("capture"), data, data.get("capture") is not disc)
    if spec is not None:
        data["capture"] = spec
    if engines.is_unreal(spec) and spec["keys"]:  # (without them nobody says which section is the game's)
        try:  # borderless window: the game ignores the resolution keys (see engines.unreal_files)
            if not data.get("adapter_verified"):  # the section, and what else the game has, are the ones its file says, not a profile that names them
                has = _read_values(appid, spec, True)
                spec = {**spec, "keys": [k for k in spec["keys"] if has.get(k) is not None]}
            sec = engines.unreal_settings_section(spec["keys"])
            want = [f"{sec}/{n}" for n in ("FullscreenMode", "ResolutionSizeX", "ResolutionSizeY")] \
                + ["ScalabilityGroups/sg.ResolutionQuality"]
            now = {k.rpartition("/")[2]: v for k, v in _read_values(appid, {**spec, "keys": want}, True).items()}
            borderless = now.get("FullscreenMode") is not None and str(now["FullscreenMode"]).strip() == "1"
        except _NotItsOwn:  # which settings it has isn't known: none is proposed
            now, borderless, off = {}, False, {*off, *PRESETS}
        except Exception:
            now, borderless = {}, False
        for preset in PRESETS:
            pr = data.setdefault("presets", {}).setdefault(preset, {})
            if pr.get("files") or preset in off:
                continue
            cur = engines.curated_cfg(preset, pr)  # the bundled profile wins if it describes the levels
            cfg = cur or engines.fit_current(preset, engines.UE_PRESETS[preset], now, borderless)
            pr["files"] = engines.unreal_files(spec, preset, cfg, borderless)
            pr["fitted"] = list(UE_FITTED)
            if cur:
                pr["engine_auto"] = tr("engine.unrealCurated")
                pr["settings"] = {**engines.unreal_display(preset, cfg, spec.get("keys") or (), borderless),
                                  **{k: v for k, v in (pr.get("settings") or {}).items()
                                     if k.lower() not in engines._CURATED_GROUP and k != "Display Resolution"}}
                pr.setdefault("resolution", "{}x{}".format(*cfg["res"]))
            else:
                pr["settings"] = engines.unreal_display(preset, cfg, spec.get("keys") or (), borderless)
                pr["engine_auto"] = "Unreal Engine"
                pr["summary"] = tr(f"summary.unreal.{preset}", **engines.res_vars())
                pr["target_fps"] = cfg["fps"] or pr.get("target_fps") or 90
                pr["resolution"] = "{}x{}".format(*cfg["res"])
            if borderless:  # renders at the screen's resolution; the upscaler's mode sets the internal one
                pr["resolution"] = "{}x{}".format(*device.detect()["res_native"])
            pr.setdefault("tdp_w", device.detect()["tdp_defaults"][preset])
            _unreal_optimal(appid, spec, data, pr, preset)
    elif spec and spec["keys"] and spec.get("format") in GETTERS:
        try:
            base = _baseline(appid, spec)
        except Exception as e:
            decky.logger.error(f"Original values {appid}: {e}")
            base = {}
        for preset in PRESETS:
            pr = data.setdefault("presets", {}).setdefault(preset, {})
            if pr.get("files") or preset in off:
                continue
            hidden = set(data.get("not_in_menu") or [])
            files, settings = autoprofile.build(spec, {k: v for k, v in base.items() if k not in hidden}, preset,
                                                _load_seen(appid),
                                                _scales(appid, spec, base, data))
            if not files:
                continue
            curated = pr.get("settings") or {}
            pr["files"] = files
            pr["settings"] = {**settings, **{k: v for k, v in curated.items() if k not in settings}}
            pr["engine_auto"] = "Automático"
            changed = {fl["label"] for fl in files if str(fl["value"]) != str(base.get(fl["key"]))}
            for k, v in autoprofile.summarize(settings, preset, changed).items():
                if v is not None:
                    pr.setdefault(k, v)
            pr.setdefault("tdp_w", device.detect()["tdp_defaults"][preset])
    skip = set((disc or {}).get("skip", []))
    if skip:
        for pr in (data.get("presets") or {}).values():
            if pr.get("files") and not pr.get("captured_at"):
                pr["files"] = [f for f in pr["files"] if f["key"] not in skip]
    _fit_device(data)
    # The game's FPS target rules over a profile's own (USER_JOURNEY.md, "FPS target and priority"); the starting
    # watts follow it from the FPS they go with (plan block 05)
    own, dev = _fps_user(appid), device.detect()
    for goal in optimal.GOALS:
        pr = (data.get("presets") or {}).get(goal)
        if pr is None:
            continue
        fps, about = _game_fps(appid, goal), (_goal_fps(goal), dev["tdp_defaults"].get(goal), refs[goal])
        pr["target_fps"], pr["target_user"] = fps, own is not None
        if pr.get("tdp_w") or refs[goal]:
            first = firstguess.watts(dev, *about, fps)
            pr["tdp_w"], pr["tdp_first"], pr["tdp_before"] = first.pop("watts"), first, firstguess.before(dev, *about, fps)
    data["menus"] = _menus(data)  # what each value is called, to read the file by: whatever is written or left out below
    _leave_generated(appid, data)
    _start_lighter(appid, data, refs, said)
    no = data.get("unsupported") or {}
    for preset, cap in _load_captures(appid).items():
        pr = data.setdefault("presets", {}).setdefault(preset, {})
        pr.pop("like", None)
        files = cap.get("files") if isinstance(cap, dict) else None
        if not files or not _writable_set(appid, files, no.get("where"), bool(no.get("file")) and not no.get("where")):
            pr.pop("files", None)  # the player's own, that can't be written now: kept, and no other in its place
            no = {"file": False, "where": None, **no, "goals": sorted({*(no.get("goals") or []), preset})}
            continue
        if preset in (no.get("goals") or []):
            no = {**no, "goals": [g for g in no["goals"] if g != preset]}  # (it has the player's now, that can be)
        pr["files"] = files
        pr["captured_at"] = cap.get("captured_at")
        pr["captured_count"] = len(files)
    data.pop("unsupported", None)
    if no.get("file") or no.get("goals"):
        data["unsupported"] = no
    for preset, ov in _load_overrides(appid).items():
        pr = (data.get("presets") or {}).get(preset)
        if not pr or not pr.get("files"):
            continue
        n = 0
        for f in pr["files"]:
            if f["key"] in ov:
                f["value"] = ov[f["key"]]
                pr.setdefault("settings", {})[f.get("setting") or f.get("label") or f["key"]] = _value_text(f, ov[f["key"]])
                n += 1
        pr["overridden"] = n
    _apply_tune(appid, data)
    return data


def _fit_device(data: dict):
    """A bundled profile tuned on another handheld: keep its watts and FPS targets within what this one can do."""
    dev = device.detect()
    if not data.get("device") or data["device"] == dev["id"]:
        return
    for pr in (data.get("presets") or {}).values():
        if pr.get("tdp_w") is not None:
            pr["tdp_w"] = device.clamp_tdp(pr["tdp_w"], dev)
        if pr.get("target_fps") and int(pr["target_fps"]) > dev["max_hz"]:
            pr["target_fps"] = dev["max_hz"]


def _is_res_label(label: str) -> bool:
    """«Resolución», «Resolución (ancho)»… but not «Resolución de sombras»."""
    return label.startswith("Resolución") and not label.startswith("Resolución de")


def _is_render_scale(f: dict, label: str) -> bool:
    """A resolution entry that's a share of it (Unreal's sg.ResolutionQuality, a render scale), not a width, a height nor a flag."""
    name = re.sub(r"[\s_\-.]", "", autoprofile._base_name(f.get("format") or "", str(f["key"])) or str(f["key"])).lower()
    n = autoprofile.Val(f.get("value")).num
    return (n is None or n < 360) and ("interna" in label or n is not None and bool(autoprofile.SCALE_KEY.search(name) or "resolutionquality" in name))


def _axis(f: dict) -> tuple:
    """("x" | "y" | None, what it's the width or the height of): two keys of one place that only differ in that are one size. None: its
    name doesn't say. Unity's names carry a hash of their own, and the registry's a path: neither is part of the name."""
    fmt, key = f.get("format") or "", str(f["key"])
    own = (autoprofile._base_name(fmt, key) if fmt == "reg" else "") or discovery.key_name(fmt, key)
    name = re.sub(r"[\s_\-.]", "", re.sub(r"_h\d+$", "", own)).lower()
    place = (f.get("file"), key.rpartition("|" if fmt == "reg" else "/")[0] if fmt in ("ini", "reg") else "")
    m = re.search(r"width|height|horizontal|vertical", name) or re.search(r"(?<=size)[xy]$|(?<=resolution)[xy]$|(?<=res)[xywh]$", name)
    if m:
        return "x" if m[0] in ("width", "horizontal", "x", "w") else "y", (*place, name[:m.start()] + "#" + name[m.end():])
    return ("x", (*place, "defaultres#")) if name.endswith("defaultres") else (None, name)  # Valve's: its height is defaultresheight


def _sizes_text(items: list, aside: list) -> tuple:
    """(now, new) of a resolution row, from [(entry, the file's value)]: "1920×1080", each size once. Half a size that isn't written
    but is known (aside: the game sets it) stays as it is on both sides; one nobody says is "—", never taken from another. What isn't
    known to be a width nor a height is said by its name."""
    def said(v):
        n = autoprofile.Val(v).num if v is not None else None
        return "—" if v is None else f"{n:g}" if n is not None else str(v).strip('"')
    sizes, rest = {}, ([], [])
    for f, now, new in [*((f, n, f["value"]) for f, n in items), *((f, n, n) for f, n in aside)]:
        axis, of = _axis(f)
        if axis:
            while axis in sizes.get(of, {}):
                of = (of, "again")  # said twice: neither is lost, nor lends its other half
            sizes.setdefault(of, {}).setdefault(axis, (now, new, any(f is x for x, _ in items)))
        elif any(f is x for x, _ in items):
            whole = re.fullmatch(r"\s*(\d+)\s*[x×*,]\s*(\d+)\s*", said(new))
            for out, v in zip(rest, (now, new)):
                m = re.fullmatch(r"\s*(\d+)\s*[x×*,]\s*(\d+)\s*", said(v))
                out.append(f"{m[1]}×{m[2]}" if m else said(v) if whole else f"{discovery.key_name(f.get('format') or '', str(f['key']))}: {said(v)}")
    texts = ([], [])
    for pair in sizes.values():
        if not any(x[2] for x in pair.values()):
            continue  # the game's, whole
        for i, out in enumerate(texts):
            x, y = (said(pair[a][i]) if a in pair else "—" for a in "xy")
            out.append("—" if x == y == "—" else f"{x}×{y}")
    return tuple(" / ".join(dict.fromkeys([*a, *b])) for a, b in zip(texts, rest))


def _share_text(f: dict, v, among: list) -> str:
    """How much is drawn, as a percentage: said as one, or as a fraction (0.67, when any of its row's is). A small whole number may be
    a menu's position: as it is."""
    n = autoprofile.Val(v).num
    if n is None or str(v).strip('"') in (f.get("options") or {}):
        return _value_text(f, v)
    if n <= 1 and any((x := autoprofile.Val(w).num) is not None and 0 < x < 1 for w in among):
        n *= 100
    elif n < 10:
        return f"{n:g}"
    return f"{round(n, 1):g} %"


def _opposite(f: dict, v, g: dict, w) -> bool:
    """Two switches that say the same with opposite values: DisableBlur=1 and MotionBlur=0."""
    a, b = optimal._num(v), optimal._num(w)
    names = [optimal.is_reversed(str(x["key"]).rpartition("/")[2]) for x in (f, g)]
    return a in (0, 1) and b in (0, 1) and a != b and names[0] != names[1]


def _diff_rows(appid: int, pr: dict, ai: set | None = None) -> list:
    """Per setting: current in-game value → profile value (like the GeForce Now view). ai: the keys whose value
    the AI proposed; a row made of them is marked (the player's own captured settings never are)."""
    texts, groups = {}, {}
    game_sets = set((_get_last(appid) or {}).get("game_sets") or [])
    for f in pr.get("files") or []:
        f = {**f, "_gk": _gkey(f)}
        path = _expand(f["file"], appid)
        if path not in texts:
            try:
                texts[path] = _own_text(appid, f["file"])
            except OSError:
                texts[path] = None
        try:
            now = GETTERS[f["format"]](texts[path], f["key"]) if texts[path] is not None else None
        except Exception:
            now = None
        label = f.get("setting") or f.get("label") or f["key"]
        if _is_res_label(label):
            # how much of it is drawn is another setting, with its own row: a percentage is no width nor height
            label = "Resolución interna" if _is_render_scale(f, label) else "Resolución"
            f = {**f, "label": label}
            if str(f["key"]).endswith("sg.ResolutionQuality") and (n := autoprofile.Val(now).num if now is not None else None) is not None and n <= 10:
                now = 100  # Unreal's "not set": all of it (engines.fit_current)
        groups.setdefault(label, []).append((f, now))
    rows = []
    for label, items in groups.items():
        # what the game sets by itself isn't written: it says nothing of the row, unless there's nothing else in it
        theirs = all(f["_gk"] in game_sets for f, _ in items)
        aside = [] if theirs else [x for x in items if x[0]["_gk"] in game_sets]
        items = items if theirs else [x for x in items if x[0]["_gk"] not in game_sets]
        if label == "Resolución":
            # each width with its own height, by the key they share; compared one by one, like any other
            now_t, new_t = _sizes_text(items, aside)
            changed = any(n is None or not _same(n, f["value"]) for f, n in items)
        else:
            def said(vals):
                """One text for a row of several keys: the value they share, or each one in turn when they aren't the same."""
                out = []
                for f, v in vals:
                    twin = next((i for i, (h, w) in enumerate(out) if None not in (v, w) and _opposite(f, v, h, w)), None)
                    if twin is not None:  # said by the one that means what it says
                        if optimal.is_reversed(str(out[twin][0]["key"]).rpartition("/")[2]):
                            out[twin] = (f, v)
                    elif not any(v is None and w is None or None not in (v, w) and _same_value(v, w) for _, w in out):
                        out.append((f, v))
                among = [x for f, n in items for x in (n, f["value"]) if x is not None]
                texts = list(dict.fromkeys("—" if v is None else _share_text(f, v, among) if label == "Resolución interna" else _value_text(f, v) for f, v in out))
                return " / ".join(texts) if texts != ["—"] else None
            now_t, new_t = said([(f, n) for f, n in items]), said([(f, f["value"]) for f, _ in items])
            changed = any(n is None or not _same(n, f["value"]) for f, n in items)
        # (by file and key: one key may be in two files)
        what = {"keys": list(dict.fromkeys(f["key"] for f, _ in items)), "values": {} if theirs else {f["_gk"]: f["value"] for f, _ in items}}
        if theirs:
            rows.append({"label": label, "now": now_t or "—", "new": now_t or "—", "changed": False, "game": True, **what})
            continue
        rows.append({"label": label, "now": now_t or "—", "new": new_t or "—", "changed": changed,
                     **what, "tuned": any(f.get("tuned_new") for f, _ in items),  # just learned from sessions
                     "ai": bool(ai) and not pr.get("captured_at") and all(f["key"] in ai for f, _ in items)})
    # The game's own words for settings and values, when the profile has them (checked in its Spanish menu)
    names = ((_read_profile_file(appid) or {}).get("menu_names") or {}) if i18n.get_lang() == "es" else {}
    if names:
        for r in rows:
            r["label"] = names.get(r["label"], r["label"])
            r["now"], r["new"] = (" / ".join(names.get(x, x) for x in ([r[k]] if r[k] in names else r[k].split(" / "))) for k in ("now", "new"))
    covered = set(groups) | {f.get("label") for f in pr.get("files") or []}
    for label, val in (pr.get("settings") or {}).items():
        if label not in covered and not _is_res_label(label):
            rows.append({"label": label, "now": "—", "new": str(val), "changed": False, "manual": True})
    rows.sort(key=lambda r: (r.get("manual", False), not r["changed"]))
    return rows


def _load_overrides(appid: int) -> dict:
    try:
        d = json.loads((OVERRIDES_DIR / f"{appid}.json").read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        d = None
    if not isinstance(d, dict):
        _own_failed("overrides")
        return {}
    return d


def _change_own(path: Path, change):
    """A file of values the player set or captured (one per game), changed and saved in one go. Raises OSError when it can't be read now or can't be saved: what there is stays, in its
    place. A damaged one is copied whole before it's written over."""
    found: dict = {}
    data = _to_change(path, found)
    was = json.dumps(data)
    change(data)
    if "why" not in found and json.dumps(data) == was:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if "why" in found:
        _keep_copy(to := _aside_name(path), found["raw"])
        decky.logger.error(f"{path.name} can't be read ({found['why']}): kept in {to.name}")
    _write_own(path, json.dumps(data, indent=2, ensure_ascii=False))


FPS_LABEL = re.compile(r"fps|fotogramas", re.I)
TOGGLE_LABEL = re.compile(r"vsync|sincroniz|trazado|rayos|desenfoque|profundidad|grano|aberraci|destello|"
                          r"viñet|efectos? ligeros|low ?fx|distorsi|reflejos en pantalla|ssr|sombras nocturnas|"
                          r"optimizaci|límite de fps|lentes", re.I)


def _is_toggle(entry: dict, values: list) -> bool:
    nums = {autoprofile.Val(x).num for x in values}
    return bool(TOGGLE_LABEL.search(entry.get("label", ""))) and nums <= {0, 1}


def _value_text(entry: dict, value) -> str:
    v = autoprofile.Val(value)
    opts = entry.get("options") or {}
    rawk = str(value).strip('"')
    if rawk in opts:
        return opts[rawk]
    if v.num is not None and v.kind != "float" and str(int(v.num)) in opts:
        return opts[str(int(v.num))]
    if FPS_LABEL.search(entry.get("label", "")) and v.numeric and (v.num == 0 or v.num >= 20):
        return "Sin límite" if not v.num else str(int(v.num))
    if _is_toggle(entry, [value]) and v.num in (0, 1):
        return "Sí" if v.num else "No"
    if v.kind == "other":
        return str(value).strip('"')
    if "Resolución interna" in entry.get("label", "") and v.num is not None:
        return f"{v.num:g} %"
    if v.kind == "float":
        return str(v.num)
    return v.text(v.num)


def _editor_rows(appid: int, preset: str) -> list:
    """Raises OSError while the player's own values can't be told: the editor says it couldn't read them, and asks again (src/index.tsx), instead of showing others as if they had set none."""
    with _own_looks() as failed:
        ov = _load_overrides(appid).get(preset, {})
        profile = _load_profile(appid) or {}
    if failed:
        raise OSError("the player's own values can't be read")
    presets = profile.get("presets") or {}
    pr = presets.get(preset) or {}
    spec = profile.get("capture")
    base = {}
    if spec and spec.get("format") in GETTERS:
        try:
            base = _baseline(appid, spec)
        except Exception:
            base = {}
    rows, seen = [], set()
    for f in pr.get("files") or []:
        key = f["key"]
        if key in seen or f.get("editable") is False or _is_res_label(f.get("label") or ""):
            continue
        seen.add(key)
        known = [x["value"] for p in presets.values() for x in (p.get("files") or []) if x["key"] == key]
        if base.get(key) is not None:
            known.append(base[key])
        cur = autoprofile.Val(f["value"])
        nums = {autoprofile.Val(k).num for k in known if autoprofile.Val(k).num is not None}
        opts = f.get("options") or {}
        if opts:
            levels = None
            options = [{"value": (cur.make(int(k)) if re.fullmatch(r"\d+", k) else cur.wrap.format(k)
                                  if cur.wrap != "dword" else k), "text": t} for k, t in opts.items()]
        elif cur.kind in ("bool", "boolw", "onoff") or (cur.numeric and _is_toggle(f, known + [f["value"]])):
            levels = [0, 1]
        elif cur.kind == "word":
            hi, lo = max(nums | {cur.num}), min(nums | {cur.num})
            levels = sorted({n for n in range(lo, hi + 1) if n in (0, 2, 3, 4, 6, 7)} | nums | {cur.num})
        elif cur.numeric and FPS_LABEL.search(f.get("label", "")) and cur.num >= 20:
            levels = sorted({30, 40, 45, 60, 90, 120} | {int(n) for n in nums} | {int(cur.num)})
        elif cur.kind in ("int", "dword") and 0 <= cur.num <= 10:
            # Up to two levels above the known ones: if the game doesn't have them, it reverts them and it shows
            levels = list(range(0, min(int(max(nums | {cur.num})) + 2, 10) + 1))
        else:
            levels = None
        if opts:
            pass
        elif levels is None:
            values = list(dict.fromkeys(json.dumps(k) for k in known))
            options = [{"value": json.loads(v), "text": _value_text(f, json.loads(v))} for v in values]
        else:
            options = [{"value": cur.make(n), "text": _value_text(f, cur.make(n))} for n in levels]
        rows.append({"key": key, "label": f.get("label") or key, "value": f["value"], "options": options,
                     "changed": key in ov})
    return rows



# ---------------------------------------------------------------- adapters
# Each change: {"file": "{user}/AppData/...", "format": "ini|kv|json|xml_attr",
#               "key": "...", "value": ...}
#   ini      key = "Section/Key"    (line-based editing, keeps comments)
#   kv       key = "Key"            ("Key = value" or "Key value" lines)
#   json     key = "a.b.c"          (dotted path)
#   xml_attr key = "Tag@attribute"  (first match)
#   vdf, options: see advisor/discovery.py

def _as_written(old: str, value) -> str:
    """The new value with the quotes the file has around the old one: Diablo IV (Key "1") drops a bare 1 and puts its
    own default back."""
    old, new = old.strip(), str(value)
    if len(old) > 1 and old[0] == old[-1] == '"' and not new.startswith('"'):
        return f'"{new}"'
    return new


def _set_ini(text: str, key: str, value) -> str:
    section, _, name = key.rpartition("/")
    lines = text.splitlines()
    cur = ""
    sec_end = None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            if cur == section and sec_end is None:
                sec_end = i
            cur = s[1:-1]
            continue
        if cur == section and re.match(rf"^\s*{re.escape(name)}\s*=", line):
            lines[i] = f"{name}={_as_written(line.partition('=')[2], value)}"
            return "\n".join(lines) + "\n"
    new = f"{name}={value}"
    if section and cur != section and sec_end is None:
        # section does not exist
        if not any(l.strip() == f"[{section}]" for l in lines):
            lines += ["", f"[{section}]", new]
            return "\n".join(lines) + "\n"
    insert_at = sec_end if sec_end is not None else len(lines)
    lines.insert(insert_at, new)
    return "\n".join(lines) + "\n"


def _set_kv(text: str, key: str, value) -> str:
    pat = re.compile(rf"^(\s*{re.escape(key)}\s*)(=\s*|\s+)(.*)$", re.M)
    if pat.search(text):
        def rep(m):
            old = m.group(3)
            pad = len(old) - len(old.rstrip())  # some games pad with spaces to a fixed width
            new = _as_written(old, value)
            new = new.ljust(len(old)) if pad else new
            return f"{m.group(1)}{m.group(2)}{new}"
        return pat.sub(rep, text, count=1)
    return text.rstrip("\n") + f"\n{key} = {value}\n"


def _set_json(text: str, key: str, value) -> str:
    data = json.loads(text) if text.strip() else {}
    node = data
    parts = key.split(".")
    for p in parts[:-1]:
        node = node.setdefault(p, {})
    node[parts[-1]] = value
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _xml_attr_pattern(key: str):
    """key = "Tag@attribute" or "Tag[filter=value]@attribute" (e.g. option[id=ShadowQuality]@value)."""
    tag, _, attr = key.partition("@")
    flt = ""
    m = re.fullmatch(r"([^\[]+)\[([^=\]]+)=([^\]]*)\]", tag)
    if m:
        tag = m.group(1)
        flt = rf'(?=[^>]*\b{re.escape(m.group(2))}\s*=\s*"{re.escape(m.group(3))}")'
    return re.compile(rf'(<{re.escape(tag)}\b{flt}[^>]*?\b{re.escape(attr)}\s*=\s*")([^"]*)(")')


def _set_xml_attr(text: str, key: str, value) -> str:
    pat = _xml_attr_pattern(key)
    if not pat.search(text):
        raise ValueError(tr("err.keyNotFound", key=key))
    return pat.sub(lambda m: f"{m.group(1)}{value}{m.group(3)}", text, count=1)


def _get_xml_attr(text: str, key: str):
    m = _xml_attr_pattern(key).search(text)
    return m.group(2) if m else None


def _get_kv(text: str, key: str):
    m = re.search(rf"^\s*{re.escape(key)}(?:\s*=\s*|\s+)(.*)$", text, re.M)
    return m.group(1).strip() if m else None


def _get_ini(text: str, key: str):
    section, _, name = key.rpartition("/")
    cur = ""
    for line in text.splitlines():
        st = line.strip()
        if st.startswith("[") and st.endswith("]"):
            cur = st[1:-1]
        elif cur == section:
            m = re.match(rf"^\s*{re.escape(name)}\s*=(.*)$", line)
            if m:
                return m.group(1).strip()
    return None


def _get_json(text: str, key: str):
    node = json.loads(text)
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _get_xml_elem(text: str, key: str):
    m = re.search(rf"<{re.escape(key)}>([^<>\n]*)</{re.escape(key)}>", text)
    return m.group(1) if m else None


def _set_xml_elem(text: str, key: str, value) -> str:
    pat = re.compile(rf"(<{re.escape(key)}>)([^<>\n]*)(</{re.escape(key)}>)")
    if not pat.search(text):
        raise ValueError(tr("err.keyNotFound", key=key))
    return pat.sub(lambda m: f"{m.group(1)}{value}{m.group(3)}", text, count=1)


GETTERS = {"kv": _get_kv, "ini": _get_ini, "json": _get_json, "xml_elem": _get_xml_elem, "xml_attr": _get_xml_attr,
           "reg": discovery.get_reg, "vdf": discovery.get_vdf, "options": discovery.get_option}


def _read_raw(path: Path, opened: list | None = None) -> str:
    """Read without translating line endings. opened: gets where the file that's been opened really is, whatever its path leads to now."""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        if opened is not None:
            try:
                opened.append(os.readlink(f"/proc/self/fd/{f.fileno()}"))
            except OSError:
                pass  # (it can't be told)
        return f.read()


SETTERS = {"ini": _set_ini, "kv": _set_kv, "json": _set_json, "xml_attr": _set_xml_attr,
           "xml_elem": _set_xml_elem, "reg": discovery.set_reg, "vdf": discovery.set_vdf,
           "options": discovery.set_option}


def _env_is(env: list, appid: int) -> bool:
    """A process's environment says it is this game's: by Steam's id, a shortcut's 64-bit one (a native shortcut has
    no prefix to be known by), or its Wine prefix."""
    pfx = f"/compatdata/{appid}".encode()
    return f"SteamAppId={appid}".encode() in env or f"SteamGameId={int(appid) << 32 | 0x02000000}".encode() in env \
        or any(e.startswith((b"STEAM_COMPAT_DATA_PATH=", b"WINEPREFIX=")) and pfx in e for e in env)


def _game_running(appid: int) -> bool:
    """Some process of the game or its Wine prefix is still alive."""
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if _env_is(env, appid):
                return True
        except OSError:
            continue
    return False


STALE_CHECK_S = 60  # how often a backend checks whether a newer one runs next to it


def _proc_start(pid) -> int:
    """When a process started (clock ticks since boot)."""
    return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])


def _newer_backends() -> list:
    """Other processes running this backend (same command line and user) that started after this one. Decky can
    lose track of one (two installs at once) and start another next to it: the old one would keep watching games
    and writing the same files (notices twice, saved data racing). Decky titles each plugin's process
    "Name (path/main.py)": the same command line means the same plugin."""
    try:
        me, mine = Path("/proc/self/cmdline").read_bytes(), _proc_start("self")
    except (OSError, ValueError, IndexError):
        return []
    uid, out = os.getuid(), []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit() or int(p.name) == os.getpid():
            continue
        try:
            if p.stat().st_uid == uid and (p / "cmdline").read_bytes() == me and _proc_start(p.name) > mine:
                out.append(int(p.name))
        except (OSError, ValueError, IndexError):
            continue
    return out


def _last_file(appid: int) -> Path:
    return APPLIED_DIR / f"{appid}.last.json"


def _get_last(appid: int):
    """Only to be looked at: what's to be written again goes by _change_last, that tells one that can't be read from none."""
    try:
        d = json.loads(_last_file(appid).read_text())
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


_LAST_LOCK = threading.RLock()  # the watcher's threads and the event loop both update these files
LAST_WAIT = 5  # seconds a thread waits for another process that's changing a game's record: it takes a few thousandths
LAST_WAIT_LOOP = 0.5  # and the event loop, or whoever has other locks taken
_LAST_HELD = [0]  # how many times who has _LAST_LOCK has the turn


@contextlib.contextmanager
def _last_turn(wait: float | None = None):
    """Whoever reads a game's record (last.json) to write it again, one at a time: this process's threads (_LAST_LOCK) and other processes of the plugin. It's the lock on their folder, taken after any other of files' and let go with its
    process. Again by who has it: it goes on having it. Raises OSError (EBUSY) if it doesn't come, with nothing read nor written. Between one try and the next nothing's held, so that nobody waits here for who's waiting.
    Inside, nothing that takes long, awaits, or takes a lock that goes before _LAST_LOCK (_change_hands_in_turn has them in order)."""
    if wait is None:
        try:
            asyncio.get_running_loop()
            wait = LAST_WAIT_LOOP
        except RuntimeError:
            wait = LAST_WAIT
    until = time.monotonic() + wait
    while True:
        with contextlib.ExitStack() as held:
            held.enter_context(_LAST_LOCK)
            if not _LAST_HELD[0]:
                APPLIED_DIR.mkdir(parents=True, exist_ok=True)
                try:
                    held.enter_context(filesafe.turn(APPLIED_DIR, wait=0))
                except filesafe.Failed as e:
                    if time.monotonic() >= until:
                        raise OSError(errno.EBUSY, "another process is changing the games' records") from e
                    held.close()
                    time.sleep(0.01)
                    continue
            _LAST_HELD[0] += 1
            try:
                yield
            finally:
                _LAST_HELD[0] -= 1
            return


def _launch_copy(appid: int) -> dict | None:
    """The game's launch options from before SweetSpot's first ones, and which copy it is: another that says the same isn't it."""
    try:
        with (BACKUP_DIR / str(appid) / "launch_original.txt").open(newline="") as f:
            st = os.fstat(f.fileno())
            return {"text": f.read(), "id": f"{st.st_ino}-{st.st_mtime_ns}"}
    except FileNotFoundError:
        return None


def _write_own(path: Path, text: str):
    """_write_atomic, with a temporary file of this process's own, that's gone if it can't be written. (Its name isn't one of the game's: a change of hands doesn't take it along.)"""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _whose_record(appid: int, settled: bool = False) -> str:
    """_standing, to be sure by and with no lock taken (_INSTALLS_LOCK goes before the records' turn): "" for a Steam game, with nothing read, or for a shortcut that's nobody's yet, and nothing says otherwise.
    Raises NotKnown if it can't be told now: what's noted of it, or the copies that say it when that's lost, can't be read or isn't as it's written.
    settled: nor halfway from one game to another, told by the very same reading."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return ""

    def read(path: Path):
        """None: there isn't one"""
        try:
            data = json.loads(path.read_text())
        except (FileNotFoundError, NotADirectoryError):
            return None
        except ValueError as e:
            raise NotKnown(errno.EIO, f"{path.name} isn't as it's written") from e
        except OSError as e:
            raise NotKnown(e.errno, f"{path.name}: {e.strerror}") from e
        if not isinstance(data, dict):
            raise NotKnown(errno.EIO, f"{path.name} isn't as it's written")
        return data
    who = (read(INSTALLS) or {}).get(str(appid), {})
    if not isinstance(who, dict):
        raise NotKnown(errno.EIO, f"{INSTALLS.name} says nothing understood of {appid}")
    if settled and who.get("moving"):
        raise NotKnown(errno.EAGAIN, "its data are changing hands")
    if not who.get("program") and not who.get("conflict"):  # (_owner's, where what can't be read isn't passed over)
        copies = BACKUP_DIR / str(appid)
        try:
            stamps = sorted(os.listdir(copies), reverse=True)
        except FileNotFoundError:
            stamps = []
        except OSError as e:
            raise NotKnown(e.errno, f"the copies of {appid}: {e.strerror}") from e
        for stamp in stamps:
            its = (read(copies / stamp / "manifest.json") or {}).get("owner")
            if isinstance(its, dict) and its.get("real"):
                who = {**who, **its}
                break
    if not (who.get("real") or who.get("conflict")):
        return ""
    return _tenant(who)  # (halfway from one game to another it's still the one before: what's written then, custody puts aside)


def _for_whom(appid: int) -> str:
    """Whose record is to be changed: the game an order was given for, inside it, or who it is now. Asked before working out what's to be written, if that's of the game."""
    return _MEANT_FOR.get() if _ORDERED.get() == int(appid) else _whose_record(appid)


class _ChangedHands(Exception):
    """The record is another game's by now."""


_LAST_FOR: dict = {}  # {(thread, app id): whose record it has the turn for, once looked at}: it doesn't change hands till it's let go


@contextlib.contextmanager
def _record_turn(appid: int, whose: str | None = None, wait: float | None = None):
    """_last_turn, for this game's record: whose it has to be (_for_whom, if it isn't said) is looked at inside, and also when it was nobody's. It's another's: _ChangedHands, or _AnothersGame inside an order. Raises NotKnown if it can't be told, before or then. What's changed of it inside isn't
    asked again: whatever is noted there is noted whole."""
    who = threading.get_ident(), int(appid)
    if whose is None:
        whose = _LAST_FOR[who] if who in _LAST_FOR else _for_whom(appid)
    with _last_turn(wait):
        if _LAST_FOR.get(who) == whose:
            yield
            return
        if _whose_record(appid) != whose:
            if _ORDERED.get() == int(appid):
                raise _AnothersGame
            decky.logger.info(f"Record of {appid}: it's another game's by now, left as it is")
            raise _ChangedHands
        before = _LAST_FOR.get(who)
        _LAST_FOR[who] = whose
        try:
            yield
        finally:
            if before is None:
                del _LAST_FOR[who]
            else:
                _LAST_FOR[who] = before


def _change_last(appid: int, fn, whose: str | None = None):
    """fn(the game's record, as it is by then) changes it in place, in its turn: whatever others have written since is still there. → what fn answers. fn only looks at it: it takes no lock, and what else it needs is worked out before.
    A shortcut that became another game's as it waited: it was for the one before, so fn isn't asked and nothing's written (None; inside an order, _AnothersGame). whose: _for_whom, from before working out what's to be written. Raises OSError if its turn doesn't come, whose it is can't be told, or it can't be read or written: it's as it was.
    A damaged one is kept under another name first (_to_change)."""
    try:
        with _record_turn(appid, whose):
            data = _to_change(_last_file(appid))
            was = json.dumps(data)
            out = fn(data)
            if (text := json.dumps(data)) != was:
                _write_own(_last_file(appid), text)
            return out
    except _ChangedHands:
        return None


def _read_whole(path: Path) -> dict:
    """{}: there's none. Raises OSError if it can't be read whole: it isn't as if there were none."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise OSError(errno.EIO, f"{path.name} isn't whole") from e
    if not isinstance(data, dict):
        raise OSError(errno.EIO, f"{path.name} isn't as it's written")
    return data


def _its_marks(marks: dict, appid: int) -> dict:
    its = marks.get(str(appid)) or {}
    if not isinstance(its, dict):
        raise OSError(errno.EIO, f"{NOTICES.name} says nothing understood of {appid}")
    return its


def _change_notices(fn):
    """Every write of notices.json, that's all the games' together: fn(everybody's marks, as they are by then) changes them in place, in the records' turn. → what fn answers.
    Raises OSError, with nothing written, if the turn doesn't come or they can't be read whole: they're never taken for none, that'd lose everybody's and tell again what's told once. Off the event loop: it may have to wait."""
    with _last_turn():
        marks = _read_whole(NOTICES)
        was = json.dumps(marks)
        out = fn(marks)
        if (text := json.dumps(marks)) != was:
            _write_own(NOTICES, text)
        return out


def _if_it_can(appid: int, fn, *x):
    """What's noted once something's done, and that doesn't undo it nor makes it a failure if it can't be written now: it's logged. → what fn answers, or None."""
    try:
        return fn(appid, *x)
    except OSError as e:
        decky.logger.error(f"Record of {appid}, not noted: {e}")
        return None


def _set_last(appid: int, **kw):
    _change_last(appid, lambda data: data.update(kw))


# ------------------------------------------------ situation (battery / plugged in / TV)
SITU_DEFAULT = {"bateria": "equilibrado", "enchufado": "calidad", "tv": "calidad"}


def _timeline(appid: int, sessions: list, sids: list) -> list:
    """Recorded sessions + unexpected crashes, newest first. sids: whose each one is (evidence.sids)."""
    items = []
    for r, sid in zip(sessions, sids):
        if not isinstance(r, dict):
            continue
        it = dict(identity.bare(r), kind="ses", sid=sid)
        # what Measure shows per session (block U2.1): each use with its reason, and the target reached apart
        try:
            it["ev"] = evidence.assess(r)
        except Exception:  # noqa: BLE001  (an unreadable row from an older version)
            it.pop("ev", None)
        goal = _rec_goal(r)
        it["gk"] = goal  # the priority it counts at in Measure's summary (None: attributed to none)
        it["tgt"] = None if r.get("mixed") else _rec_target(r, goal)
        it["perf"] = performance.verdict(r, it["tgt"])
        it["low"] = evidence.lows(r)
        it["reached"] = None if r.get("warm") else evidence.held(r, it["tgt"])  # smoothness included (block 01)
        it["legacy"] = "ctx0" not in r  # recorded before U2: no context saved with it
        fv = (it.get("ev") or {}).get("fps") or {}
        if it["legacy"] and it.get("ev"):
            if fv.get("why") == "no_target" and it["tgt"]:
                # an older session counts in Measure's summary at its priority's automatic target (_session_group):
                # its detail says the same, and that the target was attributed, not recorded
                it["ev"]["fps"] = {"ok": True, "why": None, "attributed": True}
            # not "no target" nor "few readings": what it was played with, and how many readings, weren't saved then
            old = {"no_target"} | ({"coverage"} if r.get("apu_n") is None else set())
            for use in ("power", "graphics"):
                if (it["ev"].get(use) or {}).get("why") in old:
                    it["ev"][use] = {**it["ev"][use], "why": "changed:unknown"}
        items.append(it)
    try:
        cr = (json.loads(CRASHES.read_text()).get(str(appid)) or {}).get("history") or []
    except Exception:
        cr = []
    items += [{"kind": "crash", "at": c["at"], "min": round(c["dur"] / 60, 1), "tool": c.get("tool"),
               "reasons": c["reasons"]} for c in cr if c.get("reasons")]
    items.sort(key=lambda r: r["at"], reverse=True)
    return items[:12]


def _wavg(rows: list, key: str) -> float | None:
    """Minutes-weighted average of one metric over the sessions that have it (each with its own minutes); None when
    none has it, never zero."""
    have = [r for r in rows if isinstance(r.get(key), (int, float)) and isinstance(r.get("min"), (int, float))
            and r["min"] > 0]
    m = sum(r["min"] for r in have)
    return round(sum(r[key] * r["min"] for r in have) / m, 1) if m else None


def _drawn(rows: list) -> list:
    """The sessions whose FPS go together in one figure: the ones shown with generated frames among them (or maybe) aren't averaged
    with the others. With none but those, they're what there is to show."""
    return [r for r in rows if not evidence.generated(r)] or rows


def _rec_goal(r: dict) -> str | None:
    """The priority a session was played at: recorded since U2 (None when it changed mid-game: ambiguous, never
    attributed); for older sessions, what Optimize applied, or its graphics preset."""
    if "goal" in r:
        return optimal.GOAL_OF_PRESET.get(r["goal"], r["goal"]) if r["goal"] else None
    g = r.get("opt") or r.get("preset")
    return optimal.GOAL_OF_PRESET.get(g) if g else None


def _rec_target(r: dict, goal: str | None) -> int | None:
    """The FPS target it was played at: recorded (None when it changed mid-game); older sessions without one count
    at their priority's automatic target."""
    if "target" in r and (r["target"] or "goal" in r):  # since U2 a None target means it changed mid-game
        try:
            return int(r["target"]) if r["target"] else None
        except (TypeError, ValueError):
            return None
    return _goal_fps(goal) if goal else None  # older sessions without one (or 0): the priority's automatic target


def _session_group(sessions: list, goal: str, fps: int) -> dict:
    """The sessions played at a priority and FPS target (older ones without a target count at the priority's
    automatic FPS): minutes-weighted averages and each session's FPS, oldest first (the last 8)."""
    rows = _group_rows(sessions, goal, fps)
    drawn = _drawn(rows)
    m = sum(r["min"] for r in rows)
    on_bat = [r for r in rows if r.get("bat") is not None and r["min"] >= 5]
    mb = sum(r["min"] for r in on_bat)
    return {"n": len(rows), "min": m,
            # measured battery use, whole device (screen included): % per hour over the sessions played on battery
            "pct_h": round(sum(r["bat"] for r in on_bat) * 60 / mb, 1) if mb and sum(r["bat"] for r in on_bat) > 0 else None,
            "fps": _wavg(drawn, "fps"),
            "w": _wavg(rows, "w"),  # APU watts over the sessions that measured them (FPS-only ones have none)
            "rows": [{"at": r["at"], "fps": r["fps"]} for r in sorted(drawn, key=lambda r: r["at"])[-8:]],
            # block U2.1: who enters each average and the target reached, counted apart from a valid measurement
            "n_w": sum(1 for r in rows if isinstance(r.get("w"), (int, float))),
            "n_cmp": sum(1 for r in rows if _power_ok(r)),
            "reached": sum(1 for r in rows if evidence.held(r, int(fps))),
            "states": {s: sum(1 for r in rows if performance.verdict(r, int(fps))["state"] == s) for s in performance.STATES},
            "reach_pct": evidence.REACHED_PCT,
            # block 01: what they say together about holding the target, smoothness included (docs/EVIDENCE.md)
            "perf": _group_perf(rows, int(fps)),
            "n_hist": sum(1 for r in sessions if isinstance(r, dict) and (r.get("mixed") or r.get("warm")))}


def _group_perf(rows: list, fps: int) -> dict:
    """The verdict of the sessions played just as the latest one that has a verdict (same graphics, power limit, build,
    plugged or not): sessions played another way don't confirm it."""
    got = [(evidence.same_config(r), performance.verdict(r, fps)) for r in rows]
    got = [(k, v) for k, v in got if v.get("state") != "unknown"]
    if got and got[-1][0] is not None and not evidence.certain(got[-1][0]):
        s = performance.summary([v for k, v in got if k == got[-1][0]])  # grouped, and not proven to be alike
        return {**s, "state": "met" if s["state"] == "verified" else s["state"], "resolution": None}
    if got and got[-1][0] is None:
        got = got[-1:]  # not known how it was played: it's only itself
    return performance.summary([v for k, v in got if k == got[-1][0]] if got else [])


def _group_rows(sessions: list, goal: str, fps: int) -> list:
    """The sessions played at a priority and FPS target, oldest first (mixed ones belong to none, and one that ended in
    its warm-up has no figure of the game to add)."""
    return [r for r in sessions if isinstance(r, dict) and r.get("min") and not r.get("mixed") and not r.get("warm")
            and _rec_goal(r) == goal and _rec_target(r, goal) == int(fps)]


def _power_ok(r: dict) -> bool:
    try:
        return bool(evidence.power_ok(r)[0])
    except Exception:  # noqa: BLE001
        return False


def _live_stats(ses: dict) -> dict:
    """The session being played so far: median FPS, its low (10th percentile), watts and temperature."""
    smp = [x for x in ses.get("fps") or [] if x[3] >= WARMUP_S] or ses.get("fps") or []
    out: dict = {"fps": None, "low": None, "w": None, "temp": None, "tmax": None}
    if smp:
        avgs, lows = sorted(x[0] for x in smp), sorted(x[1] for x in smp)
        out["fps"] = round(avgs[len(avgs) // 2], 1)
        out["low"] = min(lows[len(lows) // 10], out["fps"])
    if ses.get("apu_n"):
        out["w"] = round(ses["apu_s"] / ses["apu_n"], 1)
    t = _apu_temp()
    out["temp"] = round(t) if t else None
    if ses.get("t_max") or out["temp"]:
        out["tmax"] = round(max(ses.get("t_max") or 0, t or 0))  # the reading now counts too: max never below it
    return out


def _regression(sessions: list, goal: str | None = None, fps: int | None = None):
    """FPS before and after the game's latest update, in the same conditions (block U2.1). The two latest builds
    are found over all the game's sessions first; then only sessions of both builds at the same priority and FPS
    target and in the same known context (evidence.regression_key: FPS limit, power source and limit, plugged,
    graphics, console, screen and resolution; nothing changed or pending mid-game) are compared, ≥10 min on each side.
    Otherwise it abstains (None).
    With goal and fps, only that view. W only when both sides measured them. "preset" keeps the old field name and
    holds the priority. An observation: it says nothing about the cause."""
    builds = []
    for r in reversed(sessions):  # the two latest distinct builds, newest last
        b_ = r.get("build") if isinstance(r, dict) and isinstance(r.get("at"), str) else False
        if b_ is not None and not isinstance(b_, str):
            return None  # a damaged one in between: which are the two latest isn't known
        if b_ and b_ not in builds:
            builds.insert(0, b_)
        if len(builds) == 2:
            break
    if len(builds) < 2:
        return None
    sides: dict = {}
    for r in sessions:
        if not isinstance(r, dict) or r.get("build") not in builds or not isinstance(r.get("fps"), (int, float)):
            continue
        k = evidence.regression_key(r)
        if k is None:
            continue
        g = _rec_goal(r)
        t_ = _rec_target(r, g) if g else None
        if g not in optimal.GOAL_OF_PRESET.values() or not t_ or (goal and fps and (g != goal or t_ != int(fps))):
            continue
        if any("goal" in c and optimal.GOAL_OF_PRESET.get(c["goal"], c["goal"]) != g or "target" in c and c["target"] != t_ for c in (r.get("ctx0"), r.get("ctx1")) if c):
            continue  # its context says another priority or target than the session does, or that it isn't known
        sides.setdefault((g, t_, k), ([], []))[builds.index(r["build"])].append(evidence.legible({"at": "", **r}))  # (its watts, only if they're any)
    for (g, t_, _k), (r0, r1) in sides.items():
        m0, m1 = sum(r.get("min") or 0 for r in r0), sum(r.get("min") or 0 for r in r1)
        if m0 < 10 or m1 < 10:
            continue
        f0, f1 = _wavg(r0, "fps"), _wavg(r1, "fps")
        w0, w1 = _wavg(r0, "w"), _wavg(r1, "w")
        if f0 and f1 is not None and f1 < f0 * 0.9:
            both = w0 is not None and w1 is not None
            return {"preset": g, "goal": g, "target": t_, "fps_before": round(f0, 1), "fps_after": round(f1, 1),
                    "w_before": round(w0, 1) if both else None, "w_after": round(w1, 1) if both else None,
                    "build": builds[1]}
    return None


DRM = Path("/sys/class/drm")


def _screen_now() -> str | None:
    """The screen it's played on: "own", or "external" when one is connected. None: the system doesn't say."""
    own = None
    for c in DRM.glob("card*-*"):
        if "Writeback" in c.name:
            continue
        try:
            if (c / "status").read_text().strip() != "connected":
                continue
        except OSError:
            continue
        if "eDP" not in c.name and "DSI" not in c.name:
            return "external"
        own = "own"
    return own


_SIZE_NAMES = {**dict.fromkeys(("resolutionsizex", "resolutionwidth", "screenwidth"), "x"),
               **dict.fromkeys(("resolutionsizey", "resolutionheight", "screenheight"), "y")}
_WINDOW_NAMES = ("fullscreenmode", "windowmode", "displaymode", "screenmode")  # how the game's window is


def _own_size(name: str, value) -> bool:
    """With this window setting the game is drawn at the resolution it asks for. False: borderless (it follows the desktop), or
    a value that doesn't say which. Unreal's: 0 exclusive, 1 borderless, 2 a window."""
    v = re.sub(r"[^a-z0-9]", "", str(value).lower())
    if name.startswith("borderless"):
        return v in ("0", "false", "no", "off")
    return v in (("0", "2") if name == "fullscreenmode" else ()) or v in ("fullscreen", "exclusive", "exclusivefullscreen", "windowed")


def _resolution(pairs: list) -> list | None:
    """[width, height] that settings ask for ([(name, value)], every one in the file), or None when it can't be told for sure:
    a value that isn't a whole plain number, two that differ, or a window that may not use them."""
    got = {"x": set(), "y": set()}
    for name, value in pairs:
        name = re.sub(r"[^a-z0-9]", "", str(name).rpartition("/")[2].lower())
        if name in _SIZE_NAMES:
            v = str(value).strip()
            got[_SIZE_NAMES[name]].add(int(v) if re.fullmatch(r"[1-9][0-9]{2,4}", v) and 200 <= int(v) <= 16000 else None)
        elif (name in _WINDOW_NAMES or name.startswith("borderless")) and not _own_size(name, value):
            return None
    return [*got["x"], *got["y"]] if all(len(v) == 1 and None not in v for v in got.values()) else None


def _said(fmt: str, text: str) -> list:
    """[(name, value)] of every setting a file has, as text, whatever section or branch it's in."""
    if fmt == "json":
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if data is not None:
            out, todo = [], [data]
            while todo:
                x = todo.pop()
                for k, v in x.items() if isinstance(x, dict) else [("", v) for v in x] if isinstance(x, list) else []:
                    todo.append(v) if isinstance(v, (dict, list)) else out.append((k, json.dumps(v) if not isinstance(v, str) else v))
            return out
    if fmt in ("xml_elem", "xml_attr"):
        text = re.sub(r"(?s)<!--.*?-->", "", text)
        out = re.findall(r"<([A-Za-z_][\w.\-]*)[^<>]*>([^<>]*)</\1\s*>", text)
        for tag, attrs in re.findall(r"<([A-Za-z_][\w.\-]*)((?:\s+[\w:.\-]+\s*=\s*\"[^\"]*\")+)\s*/?>", text):
            at = dict(re.findall(r'([\w:.\-]+)\s*=\s*"([^"]*)"', attrs))
            out += list(at.items())
            if "value" in at:  # <option id="ScreenWidth" value="1920"/>, <ScreenWidth value="1920"/>
                out.append((at.get("id") or at.get("name") or at.get("key") or tag, at["value"]))
        return out
    if fmt == "vdf":
        return re.findall(r'(?m)^\s*"([^"]+)"\s+"([^"]*)"', text)
    rows = re.findall(r'(?m)^[ \t]*"?([A-Za-z_][\w.\- ]*?)"?[ \t]*[=:][ \t]*(.*?)[ \t]*$', text)
    if fmt == "kv":
        rows += re.findall(r"(?m)^[ \t]*([A-Za-z_][\w.\-]*)[ \t]+([^=:\s].*?)[ \t]*$", text)
    return [(k, v.removesuffix(",").rstrip().removeprefix('"').removesuffix('"')) for k, v in rows]


def _size_set(appid: int, spec: dict | None = None, files: list | None = None) -> list | None:
    """The resolution the game's own settings ask for. files: a goal's entries, as they'd be once Optimize writes them: they're
    written on a copy of the text as Optimize does, and read as the file is. Never worked out from the screen. None: not known
    (_resolution, or the file doesn't say it by a known name)."""
    known = _read_profile_file(appid) or {}
    spec = spec or known.get("capture") or (None if (known.get("unsupported") or {}).get("file") else _load_discovered(appid)) or {}
    if not spec.get("file"):
        return None
    path, fmt = _expand(spec["file"], appid), spec.get("format")
    try:
        text = _own_text(appid, spec["file"]) or ""
    except _NotItsOwn:
        return None
    for f in files or []:
        names = [re.sub(r"[^a-z0-9]", "", x.lower()) for x in re.split(r"[/.@=\[\]]", str(f.get("key")))]
        if any(n in _SIZE_NAMES or n in _WINDOW_NAMES or n.startswith("borderless") for n in names) and \
                (f.get("file") in (None, spec["file"]) or _expand(f["file"], appid) == path):
            text = SETTERS[f.get("format") or fmt](text, f["key"], f.get("value"))
    return _resolution(_said(fmt, text))


def _version_now(appid: int) -> str | None:
    """The game's version: Steam's build, or for a shortcut the program it opens as it is. None: not known."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return _buildid(appid)
    try:
        if (real := (_who(appid) or {}).get("real")) and (st := _program_stat(real)):
            return hashlib.sha256(json.dumps([str(real), *st[1:]]).encode()).hexdigest()[:16]
    except Exception as e:  # noqa: BLE001
        decky.logger.info(f"Program of {appid}: {e}")
    return None


def _where_now(appid: int) -> dict:
    """The console, the screen and the resolution a session is played on (block 03). What isn't known is None."""
    size = None
    try:
        size = _size_set(appid)
    except Exception as e:  # noqa: BLE001
        decky.logger.info(f"Resolution of {appid}: {e}")
    return {"device": device.detect()["id"], "screen": _here()["screen"], "size": size}


def _situation() -> str:
    """tv if an external display is connected; enchufado if on AC power; otherwise bateria."""
    if _screen_now() == "external":
        return "tv"
    for ps in Path("/sys/class/power_supply").glob("*"):
        try:
            if (ps / "type").read_text().strip() == "Mains" and (ps / "online").read_text().strip() == "1":
                return "enchufado"
        except OSError:
            pass
    return "bateria"


def _suggest(appid: int, profile) -> dict:
    """Suggestion (never applied automatically) if the applied profile doesn't fit the current situation."""
    now = _situation()
    last = _get_last(appid) or {}
    prefs = last.get("situ") or {}
    out = {"situation": now, "prefs": prefs, "suggest": None}
    cur = last.get("preset")
    if not cur:
        return out
    want = prefs.get(now)
    if want is None:
        # no learned preference: only suggest if the current profile was chosen in another situation
        if last.get("situation") in (None, now):
            return out
        want = SITU_DEFAULT[now]
    has = bool((((profile or {}).get("presets") or {}).get(want) or {}).get("files"))
    if want != cur and has:
        out["suggest"] = want
    return out


def _capture_info(profile):
    cap = (profile or {}).get("capture")
    if not cap:
        return None
    return {"file": cap.get("file"), "format": cap.get("format"), "engine": cap.get("engine"),
            "method": cap.get("method", "perfil"), "count": len(cap.get("keys", []))}


# Processes that only show up when a game crashes (Unreal crash reporter, Wine debugger…)
# Value: i18n key of the reason (translated when the crash is recorded)
CRASH_PROCS = {
    "crashreportclient": "crash.unrealReport",
    "winedbg": "crash.wineDebugger",
    "werfault": "crash.windowsReport",
    "crashsender": "crash.gameReport",
    "bugsplat": "crash.gameReport",
}


def _env_appids(env: list) -> set:
    """The games a process belongs to, by its environment."""
    found = set()
    for e in env:
        if e.startswith(b"STEAM_COMPAT_DATA_PATH="):
            m = re.search(rb"/compatdata/(\d+)/?$", e)
            if m and int(m.group(1)) > 0:  # compatdata/0: Steam's own setup when it starts, not a game
                found.add(int(m.group(1)))
        elif e.startswith(b"SteamAppId="):
            v = e.split(b"=", 1)[1]
            if v.isdigit() and int(v) > 0:
                found.add(int(v))
        elif e.startswith(b"SteamGameId="):  # a shortcut's 64-bit id: a native one has no prefix to be known by
            v = e.split(b"=", 1)[1]
            if v.isdigit() and int(v) & 0xFFFFFFFF == 0x02000000 and STEAM_SHORTCUT_MIN <= int(v) >> 32 < 1 << 32:
                found.add(int(v) >> 32)
    return found


def _running_appids(marks: dict | None = None, starts: dict | None = None) -> set:
    """AppIDs of running games (Steam and non-Steam), from their processes' environment.
    If `marks` is given, records per game any open crash-reporter processes; and in `starts`, when its oldest one started."""
    ids = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            continue
        found = _env_appids(env)
        ids |= found
        if starts is not None and found:
            try:
                at = _proc_start(pid)
                starts.update({a: min(at, starts.get(a, at)) for a in found})
            except (OSError, ValueError, IndexError):
                pass
        if marks is not None and found:
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    exe = f.read().split(b"\0")[0].decode(errors="ignore").replace("\\", "/").rsplit("/", 1)[-1].lower()
            except OSError:
                continue
            for k in CRASH_PROCS:
                if exe.startswith(k):
                    for a in found:
                        marks.setdefault(a, set()).add(k)
    return ids


def _engine_crash(appid: int, since: float) -> str | None:
    """Look for crash signs in the Unity/Unreal logs written during the session."""
    try:
        loc = _find_app(appid)
    except Exception:
        return None
    pfx = Path(loc.get("prefix") or "/nonexistent") / "drive_c/users/steamuser"
    inst = Path(loc.get("install_dir") or "/nonexistent")
    checks = [
        (list(pfx.glob("AppData/LocalLow/*/*/Player.log")), ("Crash!!!", "Received signal SIGSEGV", "Unhandled exception"),
         tr("crash.unityLog")),
        (list(pfx.glob("AppData/Local/*/Saved/Logs/*.log")) + list(inst.glob("*/Saved/Logs/*.log")),
         ("=== Critical error: ===", "Fatal error!", "LowLevelFatalError"), tr("crash.unrealLog")),
    ]
    for files, needles, why in checks:
        for f in files:
            try:
                if f.stat().st_mtime < since:
                    continue
                with open(f, "rb") as h:
                    h.seek(max(0, f.stat().st_size - 200_000))
                    tail = h.read().decode(errors="ignore")
            except OSError:
                continue
            if any(n in tail for n in needles):
                return why
    for d in list(pfx.glob("AppData/Local/*/Saved/Crashes/*")) + list(inst.glob("*/Saved/Crashes/*")):
        try:
            if d.stat().st_mtime >= since:
                return tr("crash.unrealCrashDir")
        except OSError:
            pass
    return None


def _read_values(appid: int, spec: dict, strict: bool = False) -> dict:
    """What the game's file says now. {}: there's none, or what's there isn't this install's (strict: that raises)."""
    try:
        text = _own_text(appid, spec["file"])
    except _NotItsOwn:
        if strict:
            raise
        return {}
    if text is None:
        return {}
    get = GETTERS[spec["format"]]
    out = {}
    for k in spec["keys"]:
        try:
            v = get(text, k)
        except Exception:
            v = None
        if v is not None:
            out[k] = v
    return out


def _same(a, b) -> bool:
    a, b = str(a).strip().strip('"'), str(b).strip().strip('"')
    if a == b:
        return True
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return a.lower() == b.lower()


def _check_values(appid: int, changes: list) -> dict:
    reverted = []
    texts = {}
    for c in changes:
        path = _expand(c["file"], appid)
        if path not in texts:
            texts[path] = _own_text(appid, c["file"]) or ""
        try:
            cur = GETTERS[c["format"]](texts[path], c["key"])
        except Exception:
            cur = None
        if cur is None or not _same(cur, c["value"]):
            reverted.append({"key": c["key"], "label": c.get("label") or c["key"], "applied": c["value"], "now": cur})
    return {"total": len(changes), "reverted": reverted}


def _applied_file(appid: int) -> Path:
    """What SweetSpot wrote for a game: {preset, at (epoch), changes, known}. Kept until restore or the next
    apply. known: {key: value} differences already reported to the player (not reported again)."""
    return APPLIED_DIR / f"{appid}.json"


def _get_applied(appid: int):
    try:
        rec = json.loads(_applied_file(appid).read_text())
        if not isinstance(rec, dict):
            return None
        rec.setdefault("at", 0)
        rec.setdefault("known", {})
        return rec
    except (OSError, ValueError):
        return None


def _same_applied(a, b) -> bool:
    """Is it the same application, as it was written? By everything it says but what the checks note in it: `at` alone doesn't tell (one rebuilt has 0, and the clock can be put back)."""
    a, b = ({k: v for k, v in (x or {}).items() if k not in ("known", "migrated")} for x in (a, b))
    return bool(a) and a == b


def _applied_when(rec: dict) -> float | None:
    """What tells an application from another one. None: it can't be told (rebuilt, or it isn't said)."""
    at = rec.get("at")
    return at if isinstance(at, (int, float)) and not isinstance(at, bool) and at > 0 else None


def _save_applied(appid: int, rec: dict):
    """(The tests'. The plugin writes it in the records' turn, by _write_own.)"""
    APPLIED_DIR.mkdir(parents=True, exist_ok=True)
    _write_atomic(_applied_file(appid), json.dumps(rec))


def _write_atomic(path: Path, text: str):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


_POWER_LOG_LOCK = threading.RLock()  # what's measured, in memory and saved, against a shortcut's change of hands. Taken before any other
POWER_LOG_WAIT = 0.5  # seconds a save waits for another process: it's left for the next one


def _power_log_turn(wait: float):
    """The same among processes: whoever saves the log or changes hands (its entries go with each game). Not the file, that's another one each time: its folder."""
    POWER_LOG.parent.mkdir(parents=True, exist_ok=True)
    return filesafe.turn(POWER_LOG.parent, wait=wait)


def _write_power_log(log: dict):
    """The file is another one or none: whoever reads it meanwhile (another process of the plugin, a shortcut's change of hands) finds it whole, and a save that's
    cut short leaves it as it was. Its temporary file is this process's own: _write_atomic's and custody's have one name, whoever writes. It doesn't join
    what two processes measure at once: the last one to save is who's kept."""
    tmp = POWER_LOG.with_name(f"{POWER_LOG.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(log))
        os.replace(tmp, POWER_LOG)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _gkey(c: dict) -> str:
    """A written setting's identity: file and key (two files may share a key name)."""
    return f"{c['file']}::{c['key']}"


def _known_changes(rec: dict) -> list:
    """What was written, of what this version can read back. The rest (another version's) can't be told to have changed, nor not to: it's left out, and stays in the record."""
    return [c for c in rec.get("changes") or [] if _can_write(c)]


def _compare_applied(appid: int, rec: dict) -> list:
    """Every setting SweetSpot wrote (except those the game sets itself) against its file, by meaning."""
    game_sets = set((_get_last(appid) or {}).get("game_sets") or [])
    changes = [c for c in _known_changes(rec) if _gkey(c) not in game_sets]
    texts = {}

    def read(c):
        path = _expand(c["file"], appid)
        if path not in texts:
            texts[path] = _own_text(appid, c["file"])
        return GETTERS[c["format"]](texts[path], c["key"]) if texts[path] is not None else None

    rows = keeper.compare(changes, read, _same)
    for r, c in zip(rows, changes):
        r["gkey"] = _gkey(c)
    return rows


_REG_HEAD = re.compile(r"^\[(.+?)\]\s+(\d+)\s*$", re.M)


def _write_times(appid: int, rec: dict) -> dict:
    """When each written place was last written: {place: epoch}. For files, their modification time; for the
    Wine registry, the timestamp Wine keeps on each section, because wineserver rewrites user.reg all the time
    (and only flushes it every ~30 s), so the file's own time says nothing about the game."""
    out, regs = {}, {}
    for c in _known_changes(rec):
        path = _expand(c["file"], appid)
        if c["format"] == "reg":
            sec = c["key"].partition("|")[0]
            if path not in regs:
                try:
                    regs[path] = {m.group(1): int(m.group(2)) for m in _REG_HEAD.finditer(_own_text(appid, c["file"], raw=True) or "")}
                except OSError:
                    regs[path] = {}
            out[f"{path}|{sec}"] = regs[path].get(sec)
        elif str(path) not in out:
            try:
                out[str(path)] = path.stat().st_mtime
            except OSError:
                out[str(path)] = None
    return out


def _place(appid: int, c: dict) -> str:
    path = _expand(c["file"], appid)
    return f"{path}|{c['key'].partition('|')[0]}" if c["format"] == "reg" else str(path)


def _game_t0(appid: int):
    """Start time (epoch) of the game's oldest running process, or None."""
    target = f"SteamAppId={appid}".encode()
    gid = f"SteamGameId={int(appid) << 32 | 0x02000000}".encode()
    pfx = f"/compatdata/{appid}/".encode()
    try:
        boot = time.time() - float(open("/proc/uptime").read().split()[0])
        hz = os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError):
        return None
    best = None
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if target not in env and gid not in env and not any(e.startswith(b"STEAM_COMPAT_DATA_PATH=") and pfx in e + b"/"
                                             for e in env):
                continue
            with open(f"/proc/{pid}/stat") as f:
                start = boot + int(f.read().rsplit(")", 1)[1].split()[19]) / hz
        except (OSError, ValueError, IndexError):
            continue
        best = start if best is None else min(best, start)
    return best


# Display and frame-rate settings: not graphics quality, so never "don't know how to optimize yet"
NOT_QUALITY = re.compile(r"resolution|screen|width|height|size_?[xy]$|frame_?rate|fps|dynamic|async|refresh|"
                         r"fullscreen|window", re.I)


def _preset_key(spec: dict) -> str | None:
    """The game's own preset setting (Low / Medium / High / Custom), if its file has one."""
    for k in spec.get("keys") or []:
        if optimal.is_preset_key(autoprofile._base_name(spec["format"], k)):
            return k
    return None


def _load_preset_snapshots(appid: int) -> dict:
    try:
        return json.loads((PRESETS_SEEN_DIR / f"{appid}.json").read_text())
    except (OSError, ValueError):
        return {}


def _record_preset_snapshot(appid: int, spec: dict, values: dict) -> bool:
    """When the file holds one of the game's own presets (not Custom), keep what the game wrote for it: two of them
    give each setting's order and ends (optimal.scale_from_presets). True if something new was kept."""
    pk = _preset_key(spec)
    word = optimal._word(values.get(pk)) if pk else None
    if not word or word == "off":
        return False
    snaps = _load_preset_snapshots(appid)
    snap = {k: v for k, v in values.items() if k != pk and v is not None}
    if snaps.get(word) == snap:
        return False
    snaps[word] = snap
    PRESETS_SEEN_DIR.mkdir(parents=True, exist_ok=True)
    _write_atomic(PRESETS_SEEN_DIR / f"{appid}.json", json.dumps(snaps, ensure_ascii=False))
    decky.logger.info(f"Graphics {appid}: learned what the game writes for its preset {word}")
    return True


def _scales(appid: int, spec: dict, current: dict, profile: dict | None = None) -> dict:
    """{key: scale} for every setting whose values and order are known (see advisor/optimal.py), strongest source
    last: what the value says, then the game's own presets, then a checked profile's option lists."""
    out = {}
    engine = "Unreal" if engines.is_unreal(spec) else spec.get("engine")
    for k, v in current.items():
        sc = optimal.scale_from_value(k, v, engine)
        if sc:
            out[k] = sc
    if spec.get("format") == "options":
        try:
            lists = discovery.option_lists(_own_text(appid, spec["file"], raw=True) or "")
        except (OSError, ValueError):
            lists = {}
        out.update({k: optimal.scale_from_list(v) for k, v in lists.items() if k in current})
    out.update(optimal.scale_from_presets(_load_preset_snapshots(appid)))
    for k, v in current.items():
        sc = optimal.scale_from_catalogue(appid, discovery.key_name(spec["format"], k), v)
        if sc:
            out[k] = sc
    if profile and (profile.get("checked") or profile.get("adapter_verified")):
        for pr in (profile.get("presets") or {}).values():
            if not _allowed(profile, pr):
                continue  # what couldn't be written from here isn't by way of the values worked out of it
            for f in pr.get("files") or []:
                sc = optimal.scale_from_options(f.get("options") or {})
                if sc and f.get("key") in current:
                    out[f["key"]] = sc
    return out


# ----- "Learn this game": the game writes its own presets. For each quality word (Low, Medium, High) SweetSpot
# writes only the game's preset setting, opens the game through Steam, lets it load, closes it through Steam and
# reads what the game saved: every setting at that preset's value. Afterwards the file is put back byte for byte.
LEARN_WORDS = ("low", "medium", "high")
LEARN_SETTLE_S = (90, 180)  # time to let the game load before closing it; the second try waits longer
LEARN_START_TIMEOUT_S = 180
LEARN_CLOSE_TIMEOUT_S = 120
PRESET_ORDER = ("bateria", "equilibrado", "rendimiento", "calidad")
LAUNCH_NOTICE_S = 8  # the game's own splash screens take the first seconds
POWER_BASE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "power_base.json"  # limit from before SweetSpot changed it
UPDATER_FILE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "updater.json"  # updates: on/off, skipped version, pending install
MEASURE_SEEN = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "measure_seen.json"  # which metrics this device's sessions gave
NOTICES = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "notices.json"  # which first-launch / first-close notices were shown
LEARN_QUIT_TIMEOUT_S = 75  # after Alt+F4 (it includes the 10 s the watcher waits for Wine to finish)


def _game_display(appid: int) -> tuple | None:
    """The X display the game draws on (gamescope's own, :1 on SteamOS), from one of its processes."""
    fallback = None
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            continue
        if any(e in (f"SteamAppId={appid}".encode(), f"STEAM_COMPAT_APP_ID={appid}".encode()) for e in env):
            d = next((e[8:].decode() for e in env if e.startswith(b"DISPLAY=")), None)
            if not d:
                continue
            xa = next((e[12:].decode() for e in env if e.startswith(b"XAUTHORITY=")), None)
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    exe = f.read().split(b"\0")[0].decode(errors="ignore").lower()
            except OSError:
                exe = ""
            # The game's own Windows process, not Steam's launch wrappers (they may carry Steam's display)
            if exe.endswith(".exe") and not re.search(r"(steam|explorer|services|winedevice|plugplay|rpcss|"
                                                      r"tabtip|wineboot|conhost)\.exe$", exe):
                return d, xa
            fallback = fallback or (d, xa)
    return fallback


def _ask_game_to_quit(appid: int) -> bool:
    """Alt+F4 to the game, which Wine turns into a window close: the game quits by itself and saves its settings
    (Steam's own close can end it before it saves). False if it can't be sent."""
    found = _game_display(appid)
    exe = shutil.which("xdotool")
    if not found or not exe:
        return False
    try:
        env = {**os.environ, "DISPLAY": found[0]}
        if found[1]:
            env["XAUTHORITY"] = found[1]
        env.pop("LD_LIBRARY_PATH", None)
        return subprocess.run([exe, "key", "alt+F4"], env=env, timeout=10, capture_output=True).returncode == 0
    except Exception:
        return False


def _cloud_synced(appid: int, path: Path) -> bool:
    """Whether Steam Cloud keeps this file for the game (it's listed in the game's remotecache.vdf)."""
    for rc in (HOME / ".local/share/Steam/userdata").glob(f"*/{appid}/remotecache.vdf"):
        try:
            text = rc.read_text(errors="ignore").replace("\\", "/").lower()
        except OSError:
            continue
        if re.search(r'"[^"\n]*' + re.escape(path.parent.name.lower()) + "/" + re.escape(path.name.lower()) + '"', text):
            return True
    return False


def _learn_plan(appid: int) -> dict:
    """Whether the game can be learned this way and with which words, in the game's own spelling."""
    if _not_its_turn(appid):
        return {"ok": False, "reason": "no_file"}
    profile = _load_profile(appid) or {}
    spec = profile.get("capture")
    if not spec or spec.get("format") not in SETTERS or spec["format"] == "reg":
        return {"ok": False, "reason": "format"}
    pk = _preset_key(spec)
    if not pk:
        return {"ok": False, "reason": "no_preset"}
    path = _expand(spec["file"], appid)
    if not path.exists():
        return {"ok": False, "reason": "no_file"}
    if not _own_file(path, _search_scope(appid)):
        return {"ok": False, "reason": "no_file"}  # shared with another install, or reached through a link
    if _cloud_synced(appid, path):
        return {"ok": False, "reason": "cloud"}  # Steam would upload each learning run's file
    cur = _read_values(appid, spec).get(pk)
    seen = [str(v) for v in (_load_seen(appid).get(pk) or [])] + ([str(cur)] if cur is not None else [])
    if not any(optimal._word(v) or optimal.is_custom(v) for v in seen):
        return {"ok": False, "reason": "preset_not_words"}  # a number index: its order isn't known
    sample = next((s.strip('"') for s in seen if optimal._word(s) or optimal.is_custom(s)), "Custom")
    def spell(w):
        if optimal.split_level(sample)[0]:
            return optimal._word_value(sample, optimal.WORD_RANK[w])
        return w.upper() if sample.isupper() else w if sample.islower() else w.capitalize()
    snaps = _load_preset_snapshots(appid)
    words = [spell(w) for w in LEARN_WORDS if w not in snaps]
    return {"ok": True, "spec": spec, "pk": pk, "path": str(path), "words": words, "quoted": str(cur).startswith('"')}


def _graphics_manual(appid: int, profile: dict | None) -> bool:
    """The game's settings are found, but SweetSpot can neither optimize them nor learn how: set in its own menu."""
    if not (profile or {}).get("capture") or any(p.get("files") for p in (profile.get("presets") or {}).values()):
        return False
    try:
        plan = _learn_plan(appid)
    except Exception as e:
        decky.logger.error(f"Learning plan {appid}: {e}")
        return False
    return not (plan["ok"] and plan["words"])


def _gfx_gave_up(appid: int, profile: dict | None) -> bool:
    """No settings found and playing again won't change it: the game's files are there but can't be read, or it was
    already played and closed several times."""
    if (profile or {}).get("capture"):
        return False
    if ((profile or {}).get("unsupported") or {}).get("file"):
        return True  # it was found, and this version can't read it
    return _closes(appid) >= discovery.WAIT_CLOSES or any(
        discovery.settings_like(p) for p in _hints(appid)["files"])


def _learn_backup(appid: int, path: Path, token: str | None = None):
    """The player's file as it was before the first run. token: as the file is said (_own_text): only the game's very own is taken."""
    LEARN_DIR.mkdir(parents=True, exist_ok=True)
    mark = LEARN_DIR / f"{appid}.orig.json"
    if mark.exists() and json.loads(mark.read_text()).get("path") != str(path):
        raise OSError("another file's original is still waiting to be put back")
    if not mark.exists():  # never overwrite the user's original with a learning run's file
        text = _own_text(appid, token, raw=True) if token else None
        raw, st, where = text.encode("utf-8", "surrogateescape") if text is not None else path.read_bytes(), path.stat(), _whereabouts(appid, path)
        if token and (text is None or st.st_size != len(raw) or not _target_ok(appid, path, where)):
            raise OSError("the game's own file can't be read now")
        _write_atomic(mark, json.dumps({"path": str(path), "where": where, "hex": raw.hex(), "mtime": st.st_mtime,
                                        "mode": st.st_mode & 0o7777, "at": time.time()}))


def _learn_stale_mark(appid: int, path: Path):
    """A backup left by a run that couldn't restore. If the game was played after that run, the file is the user's
    again: the old backup is dropped instead of bringing back older settings."""
    mark = LEARN_DIR / f"{appid}.orig.json"
    if not mark.exists():
        return
    orig = json.loads(mark.read_text())
    if orig.get("where") and not _target_ok(appid, path, orig["where"]):
        raise OSError("the file it was taken from isn't what its path leads to now")  # (nor does the date of another one say anything)
    if path.exists() and path.stat().st_mtime > orig.get("at", 0) + 3600:
        decky.logger.info(f"Learning {appid}: dropping an old backup, the game was played since")
        filesafe.sweep(orig.get("temps"))
        mark.unlink()
    elif not _learn_restore(appid):
        raise OSError("the original of an earlier run couldn't be put back")


def _learn_write(appid: int, path: Path, spec: dict, pk: str, word: str, quoted: bool):
    orig = json.loads((LEARN_DIR / f"{appid}.orig.json").read_text())
    dest = Path(filesafe.landings([path])[path])  # before it's checked, and what's written
    if not _target_ok(appid, path) or orig.get("where") and not _target_ok(appid, path, orig["where"]):
        raise OSError(f"{path.name}: outside the game's folder")
    raw = bytes.fromhex(orig["hex"]).decode("utf-8", errors="surrogateescape")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = SETTERS[spec["format"]](raw.replace("\r\n", "\n"), pk, f'"{word}"' if quoted else word)
    # (a link goes on being one; and its temporary file is noted with the original, to be known if this is cut short)
    filesafe.put_one(dest, (text.replace("\n", nl) if nl != "\n" else text).encode("utf-8", errors="surrogateescape"), lambda own: _learn_note(appid, own))


def _learn_note(appid: int, own: dict):
    mark = LEARN_DIR / f"{appid}.orig.json"
    orig = json.loads(mark.read_text())
    _write_atomic(mark, json.dumps({**orig, "temps": {**filesafe._idents(orig.get("temps")), **own}}))


def _learn_restore(appid: int) -> bool:
    """The user's file exactly as it was before learning (bytes and modification time)."""
    mark = LEARN_DIR / f"{appid}.orig.json"
    if not mark.exists():
        return True
    orig = json.loads(mark.read_text())
    path = Path(orig["path"])
    dest = Path(filesafe.landings([path])[path])
    if not _target_ok(appid, path, orig.get("where")):
        decky.logger.error(f"Learning {appid}: the original isn't put back, its folder isn't this install's now")
        return False
    data = bytes.fromhex(orig["hex"])
    path = dest  # (it leads where it led: that's what was just checked)
    filesafe.sweep(orig.get("temps"))
    filesafe.put_one(path, data, lambda own: _learn_note(appid, own), orig.get("mode"), must=False)
    try:
        os.utime(path, (orig["mtime"], orig["mtime"]))
    except OSError:
        pass
    ok = path.read_bytes() == data
    if ok:
        mark.unlink()
    decky.logger.info(f"Learning {appid}: original file restored" if ok else f"Learning {appid}: RESTORE FAILED")
    return ok


def _learn_keep(appid: int, spec: dict, pk: str, word: str, before: dict, after: dict) -> bool:
    """The game expanded the preset: its settings changed from the original. Kept as that preset's snapshot."""
    if optimal._word(after.get(pk)) != optimal._word(word):
        return False  # the game didn't accept the word (wrote another value)
    if not any(k != pk and after.get(k) is not None and not _same(after.get(k), before.get(k)) for k in after):
        return False
    snaps = _load_preset_snapshots(appid)
    snaps[optimal._word(word)] = {k: v for k, v in after.items() if k != pk and v is not None}
    PRESETS_SEEN_DIR.mkdir(parents=True, exist_ok=True)
    _write_atomic(PRESETS_SEEN_DIR / f"{appid}.json", json.dumps(snaps, ensure_ascii=False))
    return True


def _has_goals(appid: int) -> bool:
    """The game has a profile with goals SweetSpot can write."""
    presets = (_load_profile(appid) or {}).get("presets") or {}
    return any(p.get("files") for p in presets.values() if isinstance(p, dict))


def _optimized_preset(appid: int, first: str | None = None) -> tuple:
    """(goal, checkable): the goal the game's file is optimized for, like the panel decides it (every setting
    SweetSpot writes for that goal is in the file), the given goal first (two goals can share every value), then the
    last applied one; checkable is False when no goal has settings that can be checked in the file."""
    presets = (_load_profile(appid) or {}).get("presets") or {}
    last = first or (_get_last(appid) or {}).get("preset")
    checkable = False
    for k in [last] + [x for x in PRESET_ORDER if x != last]:
        pr = presets.get(k) if k else None
        if not pr or not pr.get("files") or pr.get("captured_at"):
            continue
        rows = [r for r in _diff_rows(appid, pr) if not r.get("manual")]
        if rows:
            checkable = True
            if not any(r.get("changed") for r in rows):
                return k, True
    return None, checkable


def _load_seen(appid: int) -> dict:
    try:
        return json.loads((SEEN_DIR / f"{appid}.json").read_text())
    except (OSError, ValueError):
        return {}


def _save_seen(appid: int, seen: dict):
    SEEN_DIR.mkdir(parents=True, exist_ok=True)
    _write_atomic(SEEN_DIR / f"{appid}.json", json.dumps(seen, ensure_ascii=False))


def _mark_confirmed(appid: int, places, whose: str | None = None):
    """The game was seen writing these files (or registry sections) while running: it uses them."""
    files = {p.rsplit("|", 1)[0] if "|" in p and not Path(p).exists() else p for p in places}

    def add(last):
        conf = set(last.get("confirmed") or [])
        if files - conf:
            last["confirmed"] = sorted(conf | files)
            return True
    if files <= set((_get_last(appid) or {}).get("confirmed") or []) or not _change_last(appid, add, whose):
        return
    decky.logger.info(f"Graphics {appid}: the game writes {', '.join(Path(f).name for f in files)} (confirmed)")


def _migrate_applied():
    """Before v0.2 the record of what was written was deleted after the first close. Rebuild it from the profile
    for games that still have a preset applied, so every close is checked from now on. Whatever differs today
    is taken as known (nothing tracked who changed it), so it raises no warning.
    One that can't be seen to for now (another process has the records, or whose it is can't be read) is left for the next start, once the rest are done: it raises,
    and datastore.migrate tries the step again, from the same copy. Not one that isn't as it's written: that won't change by itself, and every later step would wait."""
    later = busy = 0
    for lf in APPLIED_DIR.glob("*.last.json"):
        try:
            appid = int(lf.name.split(".")[0])
        except ValueError:
            continue
        try:  # one game's broken files must not block the migration of the rest
            if not (_get_last(appid) or {}).get("preset") or _applied_file(appid).exists():
                continue  # nothing to rebuild, whosever it is
            whose = _whose_record(appid)
            preset = (_get_last(appid) or {}).get("preset")  # (that one's)
            if not preset or _applied_file(appid).exists():
                continue
            files = (((_load_profile(appid) or {}).get("presets") or {}).get(preset) or {}).get("files") or []
            if not files:
                continue
            rec = {"preset": preset, "at": 0, "migrated": True, "known": {},
                   "changes": [{**{k: c[k] for k in ("file", "format", "key", "value")},
                                "label": c.get("setting") or c.get("label") or c["key"]} for c in files]}
            rec["known"] = {r["gkey"]: str(r["now"]) for r in _compare_applied(appid, rec) if not r["kept"]}
            with _record_turn(appid, whose, 0 if busy else None):  # (it was waited for once: the plugin is starting)
                if _to_change(_last_file(appid)).get("preset") != preset or _applied_file(appid).exists():
                    continue  # restored, or applied, meanwhile
                _write_own(_applied_file(appid), json.dumps(rec))
            decky.logger.info(f"Rebuilt the applied record of {appid} ({preset}, {len(files)} settings, "
                              f"{len(rec['known'])} already different)")
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Rebuilding the applied record of {appid}: {e}")
            busy += isinstance(e, OSError) and e.errno == errno.EBUSY
            later += _for_now(e)
    if later:
        raise OSError(errno.EAGAIN, f"{later} of the applied records couldn't be looked at now")


def _for_now(e: Exception) -> bool:
    """It may well be otherwise in a while: another process has the records, or whose they are couldn't be read. Not that it isn't as it's written, nor that what's there isn't a file, or isn't to be read by the plugin."""
    if isinstance(e, NotKnown):
        return isinstance(e.__cause__, OSError) and e.errno not in (errno.EACCES, errno.EPERM, errno.EISDIR, errno.ENOTDIR, errno.ELOOP, errno.ENAMETOOLONG)
    return isinstance(e, OSError) and e.errno == errno.EBUSY


# Data migrations, oldest first: DATA_STEPS[0] brings the data to version 1 (see advisor/datastore.py).
# Append new steps at the end; never reorder or remove one. Each must be safe to run twice.
DATA_STEPS = [
    _migrate_applied,  # v1: rebuild the applied records deleted before v0.2
]


def _plugin_version() -> str:
    try:
        return json.loads((PLUGIN_DIR / "package.json").read_text()).get("version") or "?"
    except (OSError, ValueError):
        return "?"


def _migrate_data() -> int:
    return datastore.migrate(Path(decky.DECKY_PLUGIN_SETTINGS_DIR), Path(decky.DECKY_PLUGIN_RUNTIME_DIR),
                             DATA_STEPS, _plugin_version(), decky.logger.info)


# -------------------------------------------------------------------- plugin

def _stamps(appid: int) -> list:
    """A game's settings copies, oldest first (the oldest holds the settings from before SweetSpot)."""
    root = BACKUP_DIR / str(appid)
    return sorted(p.name for p in root.glob("*") if (p / "manifest.json").exists()) if root.exists() else []


def _manifest(appid: int, stamp: str, provisional: bool = False) -> dict:
    """provisional: also one not confirmed yet, that an operation cut short left (never one to choose for Restore)."""
    d = BACKUP_DIR / str(appid) / stamp
    try:
        return json.loads((filesafe._manifest_of(d) if provisional else d / "manifest.json").read_text())
    except (OSError, ValueError):
        return {}


def _snapshot(appid: int, paths, kind: str, preset: str | None = None, lands: dict | None = None, was: dict | None = None) -> str:
    """Copy the game's settings files before SweetSpot changes them. kind: "optimize" or "restore". lands, was: as filesafe.backup."""
    stamp = max([time.strftime("%Y%m%d-%H%M%S"), *(x[:15] for x in _stamps(appid))])  # never sorts before an older copy
    root = BACKUP_DIR / str(appid)
    taken = [int(p.name[16:]) for p in root.glob(stamp + "-*") if p.name[16:].isdigit()] if root.exists() else []
    stamp = f"{stamp}-{max(taken, default=-1) + 1:02d}"
    where = {}
    for p in paths:
        new = paths[p] if isinstance(paths, dict) else None
        wrote = hashlib.sha256(new).hexdigest() if isinstance(new, (bytes, bytearray)) else _sha(new) if new else None
        w, at = _whereabouts(appid, p) or {}, Path((lands or {}).get(Path(p)) or Path(p).resolve())
        if w:
            if Path(w["real"]) / w["rel"] != at.resolve():
                raise filesafe.Failed("outside", "a path leads elsewhere since it was checked")
            w["marks"] = installs.marks(w["real"], at.parent)
        where[str(p)] = {**w, "sha": [x for x in (wrote, _sha(at)) if x]}
    filesafe.backup(root / stamp, list(paths), {"preset": preset, "kind": kind, "where": where,
                                             "owner": _who(appid)}, lands, was)  # Failed: nothing left
    return stamp


def _prune_backups(appid: int, protect: str | None = None):
    """Keep the oldest copy (the original settings), the KEEP_BACKUPS most recent ones and `protect`; and those from before a write left halfway."""
    stamps, needed = _stamps(appid), {x["copy"] for x in _op_half(appid).values()}
    for stamp in stamps[1:-KEEP_BACKUPS] if len(stamps) > KEEP_BACKUPS + 1 else []:
        if stamp == protect or stamp in needed:
            continue
        shutil.rmtree(BACKUP_DIR / str(appid) / stamp, ignore_errors=True)


def _prune_of(appid: int, owner: str):
    """The same from a thread: the copies are still those of owner's (_standing) up to the last one deleted. Two games may have one of the
    same name."""
    with _INSTALLS_LOCK:
        if owner == _standing(appid):
            _prune_backups(appid)


def _copy_ok(appid: int, stamp: str) -> bool:
    """A copy can be put back: it lists files, its saved files are there and the game's folders still exist."""
    files = _manifest(appid, stamp).get("files") or []
    return bool(files) and all(
        (BACKUP_DIR / str(appid) / stamp / e["backup"]).exists() and Path(e["path"]).parent.is_dir()
        if e.get("existed") else True for e in files)


def _same_as_copy(appid: int, stamp: str, paths) -> bool:
    """The game's files are exactly the ones in this copy (a new copy would be a duplicate)."""
    files = _manifest(appid, stamp).get("files") or []
    if {e["path"] for e in files} != {str(p) for p in paths}:
        return False
    for e in files:
        path = Path(e["path"])
        if not e.get("existed"):
            if path.exists():
                return False
        elif not path.exists() or path.read_bytes() != (BACKUP_DIR / str(appid) / stamp / e["backup"]).read_bytes():
            return False
    return True


def _journal(appid: int) -> Path:
    """The record of a write in progress on the game's files (advisor/filesafe.py)."""
    return BACKUP_DIR / str(appid) / "journal.json"


def _elsewhere_now(appid: int, where: dict) -> str:
    """Why a copy isn't put back, to be said: its folder leads to another place that nothing shows to be the game's, a link inside it does, or neither."""
    for p, was in where.items():
        now, root = _whereabouts(appid, p), was.get("root")
        if root and was.get("real") and os.path.realpath(root) != was["real"]:
            return "err.restore.other" if _opened_at(appid, was.get("kind"), Path(os.path.realpath(root))) else "err.restore.moved"
        if was.get("rel") and (now or {}).get("rel") != was["rel"]:
            return "err.restore.turned"
    return "err.write.outside"


def _parted(files: list, where: dict) -> bool:
    """Two of an operation's paths were one file when its copy was taken, and they don't lead to one now (a link was redirected, or leads
    nowhere): which of them is still the game's isn't known, and neither is touched."""
    was: dict = {}
    for p in files:
        w = where.get(p) or {}
        if w.get("real"):
            was.setdefault((w["real"], w.get("rel")), []).append(p)
    return any(len(ps) > 1 and [len(g) for g in filesafe.one_file(ps)] != [len(ps)] for ps in was.values())


def _wait_is_over(appid: int) -> bool:
    """Whoever waits for another process's write gives up: the game was opened meanwhile (its files aren't touched while it runs), or the shortcut is another's
    (and its change of hands, with whoever watches the games, waits for this). So it does if that can't be told."""
    try:
        return _other_program(appid) or _game_running(appid)
    except OSError as e:
        decky.logger.error(f"Whether to go on waiting for {appid}'s files: {e}")
        return True


def _recover(appid: int) -> dict | None:
    """Finish an operation on the game's files that was interrupted: its files go back to the copy taken before it,
    and that copy goes too if it was taken for it (it would only be a duplicate). Call with the game closed.
    Another process of the plugin may be writing them right now: that isn't an interrupted write, and it's let end first (Failed "busy": it doesn't)."""
    if not _journal(appid).parent.is_dir():
        return None  # nothing was ever written
    with filesafe.turn(_journal(appid).parent, stop=lambda: _wait_is_over(appid)):
        return _recover_in_turn(appid)


def _recover_in_turn(appid: int) -> dict | None:
    found = []
    folder = _journal(appid).parent
    _say_unsaid(appid)
    for j in [_journal(appid), *sorted(folder.glob("journal.waiting-*.json"))] if folder.exists() else []:
        try:
            data = json.loads(j.read_text())
            where = _copy_where(appid, Path(data["copy"]).name)
        except (OSError, ValueError, KeyError, TypeError):
            continue  # nothing there, or not as written: filesafe's own verdict
        try:
            # (a file whose folder is gone, on a card not mounted yet, is only waited for: filesafe writes none there)
            # (and nobody asked for this: it's never taken to a new place, moved or not. The copy stays, for Restore)
            if all(not Path(p).parent.is_dir() or _target_ok(appid, p, where.get(p), moved=False, sure=True) for p in data["files"]) and not _parted(data["files"], where):
                continue
            another = _not_its_turn(appid) or _other_program(appid)
        except NotKnown as e:  # neither undone nor given up: it's looked at again
            raise filesafe.Failed("busy", f"left for later: {e}") from e
        except (OSError, ValueError, KeyError, TypeError):
            continue  # (filesafe's own verdict)
        if another:  # it waits, as it is, for its own game and until it's known that this is it
            return {"rolled_back": False, "waiting": True, "clean": False, "own_copy": False, "copy": None}
        decky.logger.error(f"Interrupted write of {appid} left as it is: its folder isn't this install's now")
        filesafe.sweep(data.get("temps"))
        filesafe.set_aside(j, "outside")
        filesafe.promote(folder / Path(data["copy"]).name)
        _op_noted(appid, "graphics", "interrupted")  # (not as _left_halfway: that file isn't this game's any more, and nothing here could ever settle it)
        found.append({"rolled_back": False, "waiting": False, "clean": False, "own_copy": False, "copy": None})
    # (the records go back too, in their turn: not while the watcher, or another process, updates them)
    pending = [filesafe.recover(_journal(appid), _last_turn), *filesafe.recover_waiting(_journal(appid).parent, _last_turn)]
    for r in pending:
        if not r:
            continue
        decky.logger.info(f"Interrupted write of {appid}: {r}")
        _not_undone(appid, r)
        if r["clean"] and r["own_copy"] and r["copy"]:  # every file as in the copy: it would only be a duplicate
            shutil.rmtree(r["copy"], ignore_errors=True)
        found.append(r)
    for d in filesafe.orphans(_journal(appid).parent):  # stopped before its journal: no file was touched
        decky.logger.info(f"Unconfirmed copy of {appid} removed: {d.name}")
        shutil.rmtree(d, ignore_errors=True)
    # what the game's next operation needs to know: something couldn't be undone (a journal set aside as failed);
    # one waiting for a card or an uninstalled game's folder doesn't block it
    return next((r for r in found if not r["rolled_back"] and not r["waiting"]), found[0] if found else None)


def _records(appid: int) -> dict:
    """The game's records an Optimize or a Restore updates, as they are now: {path: bytes or None (absent)}.
    Raises filesafe.Failed when one can't be read (it couldn't be put back if the operation had to be undone)."""
    out = {}
    for f in (_applied_file(appid), _last_file(appid)):
        try:
            out[f] = f.read_bytes()
        except FileNotFoundError:
            out[f] = None
        except OSError as e:
            raise filesafe.Failed("write_failed", f"{f.name}: {e}")
    return out


RECORD_TRIES = 3  # times an operation's records are worked out again because others wrote them meanwhile, before it's done with the turn held


def _commit(appid: int, targets: dict, kind: str, preset: str | None = None, copy: str | None = None,
            record=None, where: dict | None = None, lapsed=None, was: dict | None = None, keys: dict | None = None) -> str:
    """One operation on the game's files, all or nothing: a copy of them (or with copy, an existing one that already
    holds them), the write, its records (record() → {path: new content (a dict) or None to remove}, journaled before
    they're written), then the copy confirmed and the journal gone.
    lapsed(quick): what was accepted no longer stands (raises Failed "lapsed", nothing written). Asked once the copy is
    made and, quick (the player's choices only: no other lock taken), with the records' lock held until the files are
    written: a choice changes either before, and it's seen, or once they're written.
    was: what each file held as what's to be written was worked out (filesafe.backup).
    keys: {path: the settings being written in it}, for if it's left halfway (_op_half).
    The journal holds the records as they were: if record() fails, or anything stops before the end, recovery puts
    back files and records alike. → the copy's stamp. Raises filesafe.Failed (rolled_back False: something may hold
    the new contents or a record couldn't go back; the copy is listed for Restore)."""
    lands = filesafe.landings(targets)  # before it's checked: what's checked is what's written, and nothing a link is made to lead to later

    def its() -> str:
        try:
            return _whose_record(appid)
        except NotKnown as e:  # (nothing's wrong with the files: it's to be tried again)
            raise filesafe.Failed("busy", str(e)) from e
    whose = _operated_for(appid)
    whose = its() if whose is None else whose

    def ours():  # (both games of a shortcut may keep their settings in the same place)
        return its() == whose and all(_target_ok(appid, p, (where or {}).get(str(p))) for p in targets)
    if not ours():
        raise filesafe.Failed("outside", "not this install's file")
    filesafe.preflight(targets)
    folder = _journal(appid).parent
    with contextlib.ExitStack() as held:  # until it's recorded or undone: another process of the plugin would take it for one cut short
        try:
            folder.mkdir(parents=True, exist_ok=True)
            held.enter_context(filesafe.turn(folder, stop=lambda: _wait_is_over(appid)))
        except OSError as e:
            raise filesafe.Failed("backup_failed", str(e)) from e
        return _commit_in_turn(appid, targets, kind, preset, copy, record, lapsed, was, lands, ours, keys)


def _commit_in_turn(appid: int, targets: dict, kind: str, preset, copy, record, lapsed, was, lands: dict, ours, keys: dict | None = None) -> str:
    before = _records(appid)
    own = copy is None
    stamp = _snapshot(appid, targets, kind, preset, lands, was) if own else copy
    bdir = BACKUP_DIR / str(appid) / stamp
    journal = _journal(appid)
    try:
        if not ours():  # the copy took a while, and the shortcut became another game's (from here on it can't: _change_hands waits for this turn)
            raise filesafe.Failed("outside", "not this install's file any more")
    except filesafe.Failed:
        if own:
            shutil.rmtree(bdir, ignore_errors=True)
        raise
    try:
        if lapsed and lapsed(False):
            raise filesafe.Failed("lapsed", "no longer what was accepted")
        with _LAST_LOCK if lapsed else contextlib.nullcontext():
            if lapsed and lapsed(True):
                raise filesafe.Failed("lapsed", "no longer what was accepted")
            filesafe.commit(targets, bdir, journal, own_copy=own, meta={str(k): v for k, v in before.items()},
                            finish=False, real=lands, keys=keys)
    except (filesafe.Failed, OSError) as f:
        if not isinstance(f, filesafe.Failed):  # not filesafe's own verdict: the files may have changed
            f = filesafe.Failed("partial", str(f), rolled_back=False)
        if own and f.rolled_back:
            shutil.rmtree(bdir, ignore_errors=True)  # nothing changed: the copy would be the next Restore's target
        elif not f.rolled_back:
            filesafe.promote(bdir)  # the files may hold the new contents: the copy is listed, Restore goes back
            if not journal.exists():  # (it won't be tried again: something else took a file's place meanwhile)
                _left_halfway(appid, {str(p): stamp for p in targets}, keys)
        raise f
    code, noted = "write_failed", True
    try:
        if record:
            def worked_out() -> tuple:  # (what they'd go back to: others may have written them since the copy was made)
                then = _records(appid)
                return then, {Path(k): (None if v is None else json.dumps(v).encode()) for k, v in record().items()}

            def journaled():
                filesafe.recorded(journal, {str(k): v for k, v in new.items()}, {str(k): v for k, v in then.items()})
            noted = False
            for again in range(RECORD_TRIES + 1):
                with _last_turn():
                    then, new = worked_out()
                if again < RECORD_TRIES:
                    journaled()  # (with nothing held: a slow disk would keep everybody else waiting)
                with _last_turn():  # written over just what they were worked out from, with no other update in between
                    if again == RECORD_TRIES:  # (somebody writes them all the time)
                        then, new = worked_out()
                        journaled()
                    elif _records(appid) != then:
                        continue
                    noted = True
                    for f, data in new.items():
                        if data is None:
                            f.unlink(missing_ok=True)
                        else:
                            f.parent.mkdir(parents=True, exist_ok=True)
                            _write_own(f, data.decode())
                break
        if filesafe.done(bdir, journal):
            return stamp
        why = "the copy or the journal couldn't be recorded"
    except Exception as e:  # noqa: BLE001
        why = f"recording: {e}"
        if isinstance(e, OSError) and e.errno == errno.EBUSY:
            code = "busy"  # (another process had the records, and nothing failed: it's to be tried again)
        if not noted:
            filesafe.unrecorded(journal)  # (what it was about to write isn't there: the records are left alone, with no turn to wait for)
    decky.logger.error(f"Operation on {appid} undone ({why})")
    r = filesafe.recover(journal, _last_turn) or {}
    if r:
        _not_undone(appid, r)
    if r.get("clean"):
        if own:
            shutil.rmtree(bdir, ignore_errors=True)
        raise filesafe.Failed(code, why)
    filesafe.promote(bdir)
    raise filesafe.Failed("partial", f"{why}; not everything could be put back", rolled_back=False)


def _failed(f: "filesafe.Failed") -> dict:
    decky.logger.error(f"Writing settings failed: {f}")
    return {"ok": False, "code": f.code, "rolled_back": f.rolled_back, "error": tr(f"err.write.{f.code}")}


_IN_OPERATION = contextvars.ContextVar("sweetspot_operation", default=False)  # inside a game's file operation
_QUEUED = contextvars.ContextVar("sweetspot_queued", default=None)  # the goal a queued operation writes
_REPLACES = contextvars.ContextVar("sweetspot_replaces", default=None)  # the request (_queue_id) that was waiting as an operation was asked for: an Optimize written now takes its place
_MEANT_FOR = contextvars.ContextVar("sweetspot_meant_for", default=None)  # _standing when a queued operation was started, or of the view an order was given on
_ORDERED = contextvars.ContextVar("sweetspot_ordered", default=None)  # the game an order of the panel's is about, inside it (Plugin.order)

_OPERATED = contextvars.ContextVar("sweetspot_operated", default=None)  # (app id, whose its data were) as an operation on its files began (_never_raises)


def _operated_for(appid: int) -> str | None:
    """Whose the data were as the operation on this game's files began; None: outside one."""
    of = _OPERATED.get()
    return of[1] if of and of[0] == int(appid) else None


# What the player asks for on a game's view, and how each is kept to that game until it's done (Plugin.order):
#   "now"   everything it does, in one go: nothing gets in between
#   "held"  it waits for other threads: a shortcut's file lock, that a change of hands waits for, is held all along
#   "own"   it takes that lock itself, or goes on by itself afterwards, and looks at whose it is by its own
ORDERS = {**dict.fromkeys(("view_stands", "set_game_goal", "set_fps_target", "set_fps_cap", "set_override", "clear_overrides", "clear_capture", "set_tdp_pending", "asked_stands", "tdp_pending_done", "panel_intent", "panel_left",
                           "record_apply", "dismiss_live", "save_launch_original", "launch_original", "drop_launch_original", "learn_cancel", "presets_cancel"), "now"),
          **dict.fromkeys(("capture_preset", "learn_start", "learn_finish", "set_native_tdp", "discard_research", "trial_prepare", "trial_set_limit", "trial_cancel", "trial_retry", "trial_keep"), "held"),
          **dict.fromkeys(("apply_graphics", "graphics_as_asked", "restore_last", "restore_backup", "queue_graphics", "forget_detection", "learn_presets", "research_game", "cancel_research"), "own")}


class _AnothersGame(Exception):
    """What was ordered was for the game the shortcut opened before."""


def _ordered_for(appid: int):
    """Inside an order: raises if its game isn't the one that what's kept under this id belongs to by now."""
    if _ORDERED.get() == int(appid) and _MEANT_FOR.get() != _standing(appid):
        raise _AnothersGame


def _game_of(who: dict | None) -> tuple | None:
    """The program, and what its options are known to say of the game; None: it isn't known. (Other options may be the same game's.)"""
    return (who["real"], who.get("picks") or "") if who and who.get("real") and not who.get("conflict") else None


def _why_refused(appid: int, whose: str | None) -> str:
    """Why an order given on the view of `whose` isn't followed: "changed", the shortcut opens another game now, and that's been seen; or
    "unknown", for anything short of it."""
    try:
        now, was = _who(appid), _owner(appid)
        if not whose or not now or now.get("conflict") or _unknown_owner(appid):
            return "unknown"
        if whose == _whose(appid):  # its data couldn't be put away yet
            theirs = _game_of(was) if _other_program(appid) else None
        else:
            theirs = _LEFT.get(int(appid), {}).get(whose)
        return "changed" if theirs and theirs != _game_of(now) else "unknown"
    except OSError:
        return "unknown"


def _on_its_own():
    """A task that an order starts goes on after it: by its own checks, not by the order's."""
    _ORDERED.set(None)
    _MEANT_FOR.set(None)
    _IN_OPERATION.set(False)


def _settled(fn):
    """A Decky method about one game: first, what is kept under its id belongs to the program it opens now."""
    import functools

    @functools.wraps(fn)
    async def wrapper(self, appid, *a, **k):
        await self._settle_first(appid)
        _ordered_for(appid)
        return await fn(self, appid, *a, **k)
    return wrapper


def _never_raises(fn):
    """A Decky method that touches the game's files: one at a time per game (an Optimize queued at close and one from
    the panel share the game's journal), and {ok: False, code: "unexpected"} instead of raising."""
    import functools

    @functools.wraps(fn)
    async def wrapper(self, appid, *a, **k):
        locks = self.__dict__.setdefault("_file_locks", {})
        replaces = _REPLACES.set(None)
        try:
            with contextlib.suppress(OSError, ValueError):  # (it can't be told: whichever waits as this is written isn't known to be the one there was)
                _REPLACES.set(_waiting(int(appid)))  # (before its turn, that may take a while)
            async with locks.setdefault(int(appid), asyncio.Lock()):
                try:
                    self._settle_install(appid)
                    whose = _whose_record(appid)
                except Exception as e:  # noqa: BLE001  (nothing is written for the wrong program)
                    decky.logger.exception(f"{fn.__name__} {appid}, whose it is: {e}")
                    return {"ok": False, "code": "unexpected", "unsettled": True, "rolled_back": True, "error": tr("err.write.unexpected")}
                if _MEANT_FOR.get() not in (None, _standing(appid)):  # its turn came when it was another game's
                    return {"ok": False, "code": "outside", "rolled_back": True, "error": tr("err.write.outside")}
                token, of = _IN_OPERATION.set(True), _OPERATED.set((int(appid), whose))
                try:
                    return await fn(self, appid, *a, **k)
                finally:
                    _IN_OPERATION.reset(token)
                    _OPERATED.reset(of)
        except Exception as e:  # noqa: BLE001
            decky.logger.exception(f"{fn.__name__} {appid}: {e}")
            return {"ok": False, "code": "unexpected", "error": tr("err.write.unexpected")}
        finally:
            _REPLACES.reset(replaces)
    return wrapper


def _backup_list(appid: int) -> list:
    """The copies for the panel, newest first; none while whose they are can't be told."""
    if _unknown_owner(appid):
        return []
    stamps = _stamps(appid)
    out = []
    for stamp in reversed(stamps):
        m = _manifest(appid, stamp)
        try:
            at = time.mktime(time.strptime(stamp[:15], "%Y%m%d-%H%M%S"))
        except ValueError:
            at = None
        out.append({"stamp": stamp, "at": at, "kind": m.get("kind") or "optimize", "preset": m.get("preset"),
                    "original": stamp == stamps[0]})
    return out


def _optimal_table(appid: int, goal: str, learned: bool = True) -> dict:
    """The reference: where each kind of setting should be for a priority (advisor/optimal.py), with its scale under "scales". Learning
    moves settings along them, starting from what Optimize writes, and caps Balanced with Quality's. It isn't what's proposed: a
    checked profile, a capture, an edit or another priority's graphics may say otherwise (_effective_table). It includes what was
    learned from sessions (tune.json); rows it just changed carry "new"."""
    profile = _load_profile(appid) or {}
    spec = profile.get("capture")
    if not spec or spec.get("format") not in GETTERS:
        return {"ok": False, "rows": [], "unknown": []}
    current = _read_values(appid, spec)
    scales = _scales(appid, spec, current, profile)
    capped = [k for k, sc in scales.items() if sc.get("cap")]
    if capped:  # "never raised" is about the player's own values, not those of the last Optimize
        base = _baseline(appid, spec)
        scales.update({k: {**scales[k], "from": base[k]} for k in capped if base.get(k) is not None})
    pk = _preset_key(spec)
    names = [(k, n) for k in spec.get("keys") or [] if (n := autoprofile._base_name(spec["format"], k))
             and discovery.is_gfx(n) and not autoprofile.SKIP.search(re.sub(r"[\s_\-.]", "", n))]
    # Unreal's CustomScalabilityGroupSettings mirror the sg.* groups: one row per setting, not two
    skip = {k for k in spec.get("keys") or [] if "CustomScalabilityGroupSettings" in k} | ({pk} if pk else set())
    skip |= set(profile.get("not_in_menu") or [])  # checked against the game's menu: hidden keys aren't touched
    all_names = names
    res = optimal.rows(names, scales, current, goal, skip=skip)
    gt = _tune_get(appid, goal) if learned else {}
    for r in res["rows"]:
        if r["key"] in (gt.get("gfx") or {}):
            v = gt["gfx"][r["key"]]
            r["optimal"], r["optimal_text"] = v, optimal.text(scales.get(r["key"]), v)
            r["ok"] = _same_value(v, current.get(r["key"]))
            r["new"] = r["key"] in (gt.get("new") or [])
    # The game's own words when the profile has them (checked profiles name settings like the menu)
    menu, ours = {}, {}
    for pr in (profile.get("presets") or {}).values():
        for f in pr.get("files") or []:
            if f.get("key") and f.get("label"):
                menu.setdefault(f["key"], f["label"])
                if _allowed(profile, pr):
                    ours.setdefault(f["key"], f["label"])
    m = i18n.display_map(_read_profile_file(appid))
    names, one = (profile.get("menu_names") or {}) if i18n.get_lang() == "es" else {}, {}
    for r in res["rows"]:
        lab = menu.get(r["key"]) or engines.UE_GROUP_LABEL.get(r["name"].replace("sg.", ""))
        lab = i18n.tx(lab or autoprofile.label_for(r["name"]), m) if lab not in names else lab
        r["label"] = names.get(lab, lab)
        # what goes together is learned and written together: a profile nobody checked may name two settings the same, not make them one
        one[r["key"]] = r["label"] if profile.get("adapter_verified") else i18n.tx(
            ours.get(r["key"]) or engines.UE_GROUP_LABEL.get(r["name"].replace("sg.", "")) or autoprofile.label_for(r["name"]), i18n.display_map(None))
        r["yours_text"], r["optimal_text"] = (names.get(x, x) for x in (r["yours_text"], r["optimal_text"]))
    # "Don't know yet" lists graphics quality settings only, not FOV, window mode, subtitles…
    # and not those the profile sets or the player sees in the table already
    written = {f.get("key") for f in ((profile.get("presets") or {}).get(goal) or {}).get("files") or []}
    rt_off = optimal.ray_tracing_off(all_names, current)
    left = []
    for k, n in res["unknown"]:
        if NOT_QUALITY.search(re.sub("full_?res", "", n, flags=re.I)) or k in written:
            continue
        lab = i18n.tx(autoprofile.phrase_for(n), m)
        lab = names.get(lab, lab)
        taken = {x["label"] for x in res["rows"] + left}
        lab = next((x for x in (lab, f"{lab} ({n})") if x not in taken), f"{lab} ({k})")  # others read the same
        left.append({"label": lab, **optimal.why_untouched(n, current.get(k), rt_off)})
    res["untouched"], res["unknown"] = left, [x["label"] for x in left]
    # Two keys behind one menu option (bUseVSync and IsVSyncEnabled): one row, changed if either is
    rows, by_label = [], {}
    for r in res["rows"]:
        if (lab := one[r["key"]]) in by_label:
            by_label[lab]["ok"] &= r["ok"]
            by_label[lab].setdefault("also", []).append(r["key"])
            continue
        by_label[lab] = r
        rows.append(r)
    res["rows"] = rows
    known = len(res["rows"])
    tune = {k: gt[k] for k in ("note", "settled") if gt.get(k)}
    if "watts" in (gt.get("new") or []):
        tune["new_watts"] = gt.get("watts")
    return {"ok": True, "goal": goal, **res, "known": known, "total": known + len(res["unknown"]),
            "to_change": len([r for r in res["rows"] if not r["ok"]]), "tune": tune,
            "scales": {k: scales.get(k) for r in res["rows"] for k in (r["key"], *(r.get("also") or []))}}


def _effective_table(appid: int, goal: str) -> dict:
    """get_optimal's answer: the graphics Optimize would write for a priority, next to the game's. The same rows as the preview
    (_diff_rows), because they come from the same entries. The reference only adds the kind of setting, the order, and what's left
    alone: "untouched", that it can't read or tell which is better, and "not_applied", that it could tell and Optimize doesn't write
    (the profile leaves it out, or there's no way to write it). "can_apply": Optimize can write them at all."""
    ref = _optimal_table(appid, goal)
    profile = _load_profile(appid) or {}
    pr = (profile.get("presets") or {}).get(goal) or {}
    scales = ref.pop("scales", None)
    if not ref["ok"] and not pr.get("files"):
        return ref
    of = {k: x for x in ref["rows"] for k in (x["key"], *(x.get("also") or []))}
    rows, put = [], set()
    for d in _diff_rows(appid, pr):
        if d.get("manual"):
            continue
        put.update(d["keys"])
        kind = next((of[k] for k in d["keys"] if k in of), None)
        rows.append({"key": d["keys"][0], **({"also": d["keys"][1:]} if d["keys"][1:] else {}), "label": d["label"], "category": kind and kind["category"],
                     "yours_text": d["now"], "optimal_text": d["new"], "ok": not d["changed"], "optimal": next(iter(d["values"].values()), None), "values": d["values"],
                     **({"new": True} if d.get("tuned") else {}), **({"game": True} if d.get("game") else {})})
    order = {id(x): i for i, x in enumerate(ref["rows"])}
    rows.sort(key=lambda x: min((order[id(of[k])] for k in (x["key"], *(x.get("also") or [])) if k in of), default=len(order)))
    left = [{"key": x["key"], "label": x["label"], "category": x["category"], "yours_text": x["yours_text"]}
            for x in ref["rows"] if not {x["key"], *(x.get("also") or [])} & put]
    return {**ref, "ok": True, "goal": goal, "rows": rows, "not_applied": left, "known": len(rows), "total": len(rows) + len(left) + len(ref["unknown"]),
            "to_change": sum(1 for x in rows if not x["ok"]), "can_apply": _writable(appid, profile, pr)}


def _allowed(profile: dict | None, pr: dict | None) -> bool:
    """This priority's graphics may be written: somebody checked how, the player captured them, or they were worked out here (_its_own_word). As _load_profile gives them."""
    return bool(profile and pr and (profile.get("adapter_verified") or pr.get("captured_at") or pr.get("engine_auto")))


def _writable(appid: int, profile: dict, pr: dict) -> bool:
    """Optimize can write this priority's graphics: it may, and its files are there."""
    return bool(pr.get("files") and _allowed(profile, pr) and _files_there(appid, pr))


_TUNE_LOCK = threading.Lock()


def _aside_name(path: Path) -> Path:
    to = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}")
    n = 0
    while to.exists():
        n += 1
        to = path.with_name(f"{path.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
    return to


def _aside(path: Path, why) -> None:
    """A file of the player's data that makes no sense is kept whole under another name, never written over."""
    to = _aside_name(path)
    os.replace(path, to)
    decky.logger.error(f"{path.name} can't be read ({why}): kept in {to.name}")


def _keep_copy(to: Path, raw: bytes) -> None:
    """A copy of what a file had, byte by byte and on the disk before that one's written over. If it can't be whole there's none, nor its temporary file."""
    tmp = to.with_name(to.name + ".tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, to)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp.unlink()
        raise


def _to_change(path: Path, found: dict | None = None) -> dict:
    """A file of data kept by app id, read to be written again: a damaged one is set aside first. Raises OSError when it can't be
    read now: nothing is written over it. found: for whoever may end up writing nothing. The file's left where it is, damaged or not, and it's told what it had ("raw", from this same read) and, if it's damaged,
    why ("why"): keeping it before it's written over is up to them."""
    try:
        if found is None:
            text = path.read_text()
        else:
            found["raw"] = path.read_bytes()
            text = io.TextIOWrapper(io.BytesIO(found["raw"])).read()  # (as read_text has it)
        d = json.loads(text)
        if isinstance(d, dict):
            return d
        why = "not a list of games"
    except FileNotFoundError:
        return {}
    except ValueError as e:
        why = e
    if found is None:
        _aside(path, why)
    else:
        found["why"] = why
    return {}


def _load_tune() -> dict:
    """What sessions taught, per game and goal: {appid: {goal: {gfx: {key: value}, watts, votes, new, note,
    settled}}} (docs/USER_JOURNEY.md, "Learning from sessions")."""
    try:
        return _tune_as_now(json.loads(TUNE_FILE.read_text()))
    except (OSError, ValueError):
        return {}  # (only to be read by: what's to be written again goes by _to_change, that tells one that can't be read from none)


def _name_now(k: str) -> str:
    """The name an entry of tune.json from before Dec 17 has now: its goal, at the FPS stop that was its own"""
    g = optimal.GOAL_OF_PRESET.get(k, k)
    return k if "@" in k else f"{g}@{_fps_stop(_goal_fps(g))}"


def _tune_as_now(d) -> dict:
    """What's understood of tune.json, with the names there are now. Whatever isn't is left out, or as it is within a game's: it isn't
    learned from, and whoever writes the file again puts it back (_update_tune_in_turn)"""
    d = {a: g for a, g in d.items() if isinstance(g, dict)} if isinstance(d, dict) else {}
    for game in d.values():  # before Dec 17 learning was kept per goal: the goal at its old FPS stop
        for k in [k for k in game if "@" not in k]:
            to = _name_now(k)
            if _understood(game[k]) and _understood(game.get(to, {})):  # (one that isn't, under either name: neither is lost for the other, and both stay as they are)
                game.setdefault(to, game[k])
                del game[k]
    return d


TUNE_WAIT = 10  # seconds what's learned waits for its turn with another process: a write takes a few thousandths
TUNE_AGAIN = 60  # seconds after giving up in which it's waited for only POWER_LOG_WAIT, enough for one that isn't stuck: a close asks up to three times
_TUNE_GAVE_UP = [None]
LOOP_LOCK_WAIT = 0.2  # seconds the event loop waits for a thread that has the turn


@contextlib.contextmanager
def _tune_turn(wait: float | None = None):
    """The turn of whoever changes hands or saves the power log (_power_log_turn), among processes and threads: tune.json is written whole, and an entry goes with its game.
    Before any other lock, as they take it, and not on the event loop, for it may wait: with nothing held, so that nobody waits for who's waiting. Raises filesafe.Failed after TUNE_WAIT, or if it can't be asked for.
    wait: seconds, instead of those, whether it has just been given up on or not. 0: the event loop's, that asks once, and doesn't wait long for this process's threads either (one may be waiting there for another process).
    It isn't taken twice: who has it finds it busy."""
    now, gave_up = time.monotonic(), _TUNE_GAVE_UP[0]
    again = gave_up is not None and now - gave_up < TUNE_AGAIN
    until = now + (wait if wait is not None else min(POWER_LOG_WAIT, TUNE_WAIT) if again else TUNE_WAIT)
    while True:
        with contextlib.ExitStack() as held:
            if not _POWER_LOG_LOCK.acquire(timeout=LOOP_LOCK_WAIT if wait == 0 else -1):
                raise filesafe.Failed("busy", "a thread has it")
            held.callback(_POWER_LOG_LOCK.release)
            try:
                held.enter_context(_power_log_turn(0))
            except filesafe.Failed:
                if time.monotonic() >= until:
                    if wait != 0:
                        _TUNE_GAVE_UP[0] = gave_up if again and wait is None else time.monotonic()
                    raise
            except OSError as e:
                raise filesafe.Failed("busy", f"its turn can't be asked for: {e}") from e
            else:
                _TUNE_GAVE_UP[0] = None
                yield
                return
        time.sleep(0.05)


_AS_IT_IS = object()  # (opened: what was learned as a session was opened isn't given: what there is now)


def _update_tune(appid: int, goal: str, fn, fps=None, ctx: list | None = None, owner: str | None = None, opened=_AS_IT_IS, note=None):
    """fn(the entry of the goal at its FPS) (of a screen, resolution and charger too: ctx) changes it in place, under a
    lock; returns what fn returns. One learned for the first time starts from an estimate. None, and nothing written, if the file can't be read now, or
    another process of the plugin doesn't let go of it (_tune_turn: so it isn't to be called on the event loop).
    owner: whose what's kept under this id was (_standing) before whatever fn goes by was read. A shortcut may have become another
    game's since, or not be known to be the same: then fn isn't even asked, nothing is written, and it's None.
    opened: what a session was opened with (_as_opened's). An entry there that isn't understood and wasn't there then may be what another version recommends by now: fn isn't asked, it's left as it is, and it's False. After a reload
    it isn't known whether it was. One that was there all along is written over, and the file kept first.
    The turn first, and then _INSTALLS_LOCK, as _change_hands takes them: from that look to the write it can't change hands, nor does another process write what this one hasn't read.
    note: for whoever keeps whose each thing in the entry is (docs/design/b06/NOTES.md); nobody in the plugin gives it, and then nothing of that is looked at nor noted. note(the notes it had, what it said, what fn was given (or, if it changed nothing, what it said),
    what it says now, what fn answered) → the notes it has now, a dict: anything else, one that can't be kept as JSON, or if it fails, is an error that only says of what kind, and nothing's written. They're copies. It's asked once fn is done and before anything's written, in the same turn:
    the entry and its notes are written together, or neither is, and until then the file's the one there was, a damaged one too: it's kept under another name right before it's written over. If fn answers False and leaves the entry as it was, it isn't asked: it was of something else, and it leaves no trace. Nor is it if fn changes nothing and there's no entry of its own there to go by (none, only an estimate, one that isn't understood or another console's). It takes no lock itself, nor asks what takes one
    (_standing does): whatever it needs has to be at hand before."""
    try:
        with _tune_turn():
            return _update_tune_in_turn(appid, goal, fn, fps, ctx, owner, opened, note)
    except filesafe.Failed as e:
        decky.logger.error(f"Learning {appid}: nothing written, {e}")
        return None


def _odd_entry(game: dict, key: str) -> str | None:
    """What a game has for a place, if it isn't understood, only to be told from another moment's. None: it is, or there's none. game: as _tune_kept gives it."""
    e = game[ALL_ODD] if ALL_ODD in game else game.get(key, {})
    return None if _understood(e) else json.dumps(e, sort_keys=True)


def _update_tune_in_turn(appid: int, goal: str, fn, fps, ctx: list | None, owner: str | None, opened=_AS_IT_IS, note=None):
    def noting(*x):
        try:
            new, why = json.loads(json.dumps(note(*copy.deepcopy(x)))), "it isn't a dict"  # (as the file will have it: one that can't be kept fails here, with nothing written yet)
        except Exception as e:  # noqa: BLE001  (what it says may have a session's name in it, and whoever calls writes it in the log)
            new, why = None, type(e).__name__
        if not isinstance(new, dict):
            raise ValueError(f"whose each thing is couldn't be worked out: {why}")
        return new
    with _INSTALLS_LOCK, _TUNE_LOCK:
        if owner is not None and _changed_since(appid, owner):
            decky.logger.info(f"Learning {appid}: it's another game's by now, or that isn't known: left as it is")
            return None
        try:
            found = {}  # (with a note, that may fail or not be written, a damaged file isn't touched until there's something to write)
            was = _to_change(TUNE_FILE) if note is None else _to_change(TUNE_FILE, found)  # (read once: a second look that failed would be an empty one, and it'd be written over the rest)
        except OSError as e:
            decky.logger.error(f"Learning {appid}: {e}")
            return None
        whole = json.dumps(was)
        d = _tune_as_now(was)
        unknown = {a: g for a, g in was.items() if a not in d}  # nobody here knows what they say (a newer version's?): not to be lost
        goal = optimal.GOAL_OF_PRESET.get(goal, goal)
        exact = int(fps or _game_fps(appid, goal))
        game = d.setdefault(str(appid), {})
        ctx = ctx or _tune_ctx(appid, goal)
        key = _tune_key(goal, exact, ctx)
        if opened is not _AS_IT_IS and (odd := _odd_entry({ALL_ODD: unknown[str(appid)]} if str(appid) in unknown else game, key)) is not None \
                and not (isinstance(opened, dict) and odd == _odd_entry(opened, key)):
            return False
        # what an estimate is made of is read by what it says alone (noted.py). The entry that's changed is as it is, with whatever's
        # in it, unless whoever says whose each thing is once it's changed is there to be asked
        says, notes = noted.apart(game[key] if key in game and _understood(game[key]) else {}) if note is not None else (None, None)  # (one that isn't understood vouches for nothing)
        ours = _ours({**noted.plain(game), **({key: game[key]} if key in game and note is None else {})})
        ours = _sound(appid, ours)  # its own too: what's learned now isn't put on top of watts that can't be, nor vouches for them
        kept = ours.get(key)
        gt = _with_estimate(ours, kept, goal, exact, ctx)
        est = json.loads(json.dumps(gt))
        out = fn(gt)
        if json.loads(json.dumps(gt)) == est:
            # nothing learned: an estimate isn't written down as if it were. But whose a vote is may have changed with the entry
            # just as it was (eight alike, and one more). What was left out before it was worked on is still in it, and whose it is
            if note is not None and out is not False and kept is not None and (mine := noted.together(says, noting(notes, says, says, says, out))) != game[key]:
                game[key] = mine
                _write_atomic(TUNE_FILE, json.dumps({**unknown, **d}))
            return out
        own = kept is not None and not kept.get("estimated")
        if not own and not gt.get("settled") and all(gt.get(k) == est.get(k) for k in LEARNED):
            # played here, and nothing learned yet: what was noted is kept, and the estimate goes on being worked out
            gt = {k: v for k, v in gt.items() if k not in LEARNED and k != "inherited"}
            gt["estimated"] = True
        else:
            gt.pop("inherited", None)
            gt.pop("estimated", None)
        gt["at"] = int(time.time())
        mine = gt if note is None else noted.together(gt, noting(notes, says, est, gt, out))  # (before anything's written, the copy too)
        text = None if note is None else json.dumps({**unknown, **d, str(appid): {**game, key: mine}})  # (so is this: after the copy there's only the write)
        to = None
        if "why" in found:
            to = _aside_name(TUNE_FILE)
            _keep_copy(to, found["raw"])
            decky.logger.error(f"{TUNE_FILE.name} can't be read ({found['why']}): kept in {to.name}")
        elif str(appid) in unknown or not _understood(game.get(key, {})):  # it's to be written over: the file as it was is kept first
            to = _aside_name(TUNE_FILE)
            _write_atomic(to, whole) if note is None else _keep_copy(to, found["raw"])
            decky.logger.error(f"Learning {appid}: what {TUNE_FILE.name} had of it isn't understood: kept in {to.name}")
        game[key] = mine
        try:
            _write_atomic(TUNE_FILE, json.dumps({**unknown, **d}) if text is None else text)
        except OSError:
            if to:  # it wasn't written over: the same again isn't kept at each try
                with contextlib.suppress(OSError):
                    to.unlink()
            raise
        return out


def _tell(said: dict | None, **what):
    """What a session decided, for whoever asked (docs/design/b06/DECISION.md): copies, so nothing of the entry is at hand. Nobody does in the plugin, and it isn't kept, shown nor logged."""
    if said is not None:
        said.update(json.loads(json.dumps(what)))


def _moved(keys: list, was: dict, now: dict, played: dict) -> list:
    """The settings a decision moves, the one it's about first and the ones that go with it after: what the entry said of each (held: it said something) and what it was played with."""
    return [{"key": k, "held": k in was, "was": was.get(k), "played": played.get(k), "to": now.get(k)} for k in keys]


def _step_places(keys, files: list) -> set:
    """Where the settings of a step are written: their own entries, and the second place Unreal keeps a group in."""
    own = {_gkey(f) for f in files if f.get("key") in keys}
    return own | {c for c, group in _second_places(files).items() if _gkey(group) in own}


def _as_a_whole(row: dict, files: list, scales: dict, mine: set, by_the_game: set, now: dict, writable, generates=lambda k, v: False) -> tuple:
    """(the steps, of -2, -1 and 1, that move all of a row's settings alike from what each really has; whether some of it could still go down if one down doesn't). A row of only one takes any. More than one (they share a name in the menu, or Unreal keeps it twice) are only
    if they all have the same now, and Optimize moves them all: else one step would move some more than others, or up, and nobody could say what they go back to. files: what Optimize writes. now: the game's file. mine: the player's own. generates: whether a value brings frame generation, that no step may."""
    keys = [row["key"], *(row.get("also") or [])]
    places = _step_places(keys, files)
    entries = [f for f in files if _gkey(f) in places]
    there = {f["key"] for f in entries}
    if len(keys) + len(there - set(keys)) < 2:
        return (-2, -1, 1), False
    has = [(f["key"], f.get("value")) for f in entries] + [(k, now.get(k)) for k in keys if k not in there]

    def ways(k, v):  # where a step takes it: one down, two down, one up (Unreal's second place goes by its group's scale)
        to = {n: optimal.shift(scales.get(k if k in keys else row["key"]), v, n) if v is not None else None for n in (-2, -1, 1)}
        return {n: None if x is not None and not _same_value(x, v) and generates(k, x) else x for n, x in to.items()}
    first, to = has[0][1], [ways(k, v) for k, v in has]
    ours = not mine & {k for k, _ in has} and not by_the_game & places and all(k in there or writable(k) for k in keys) and all(v is not None and _same_value(v, first) for _, v in has)
    moves = tuple(n for n in (-2, -1, 1) if ours and all(x[n] is not None and _same_value(x[n], to[0][n]) for x in to))
    # (what can't move at all isn't left out: there's nothing it could give. Nor is Unreal's second place by itself: it only goes with its group)
    return moves, -1 not in moves and any(k in keys and k not in mine and (k in there or writable(k)) and x[-1] is not None and not _same_value(x[-1], v) for (k, v), x in zip(has, to))


def _all_least(appid: int, entries: list, scales: dict, by_the_game: set) -> bool:
    """Whether every one of these places, [(file entry, the key whose scale it goes by)], is known to be at its lowest: by what its file says now, for the ones the game writes hold what it put and
    not what Optimize would; and the others by that and by what Optimize writes. One that isn't there, can't be read, isn't said just once (discovery.only) or isn't of its scale isn't known to be. Never in the event loop."""
    texts: dict = {}
    for e, of in entries:
        try:
            if (e["file"], e["format"]) not in texts:
                texts[e["file"], e["format"]] = _own_text(appid, e["file"])
            text = texts[e["file"], e["format"]]
            v = None if text is None else GETTERS[e["format"]](text, e["key"])
            real = None if v is None else discovery.only(e["format"], text, e["key"])
            if real is None or str(real) != str(v):
                return False  # what the getter finds isn't the only thing the file says of it
        except Exception:  # noqa: BLE001  (not its own, no permission, or not in the shape it should be)
            return False
        if not optimal.least(scales.get(e["key"], scales.get(of)), v) or _gkey(e) not in by_the_game and not optimal.least(scales.get(e["key"], scales.get(of)), e.get("value")):
            return False
    return bool(entries)


def _rest_of(files: list, places: set) -> str:
    """The fingerprint of all that Optimize writes but those places: whether anything else changed while a step was looked at."""
    return hashlib.sha256(json.dumps(sorted([_gkey(f), str(f.get("value"))] for f in files if "value" in f and _gkey(f) not in places)).encode()).hexdigest()[:16]


def _check_session(gt: dict, ck: dict, rec: dict, lower: int | None = None, goal: str | None = None, said: dict | None = None, played: dict | None = None) -> dict | None:
    """A session while the first graphics step down is checked (USER_JOURNEY.md, "Learning from sessions"): only
    sessions with the step applied, at the goal's target and the power limit that asked for it, and with a verdict of
    their own (performance.py), count. Two of them that neither gain 6 % nor reach the target undo the step (a new
    recommendation) and note for the goal that lowering the graphics didn't help ("cpu_limited", its name since before:
    it says nothing about the processor). Returns the change to tell the player, or None. said: see _tell; played: {key: what Optimize writes}, for it."""
    if gt.get("new") or rec.get("target") != ck.get("target") or rec.get("limit") != ck.get("limit"):
        return None
    if performance.verdict(rec)["state"] == "unknown":
        return None
    fps = performance.judged_fps(rec)
    if ck.get("by") != "verdict" and fps != rec.get("fps"):
        return None  # kept by an earlier version: what it's measured against may have another reader's FPS in it, so one with two figures isn't put next to it
    ck["after"] = (ck.get("after") or []) + [fps]
    verdict = learn.check_step(ck.get("base"), [f for f in ck["after"] if f is not None], ck.get("target"))
    if said is not None:
        seen = [n for n, f in enumerate(ck["after"]) if f is not None][-2:] if verdict else []
        _tell(said, check={"event": {None: "looked", "pass": "passed"}.get(verdict, "failed"), "key": ck["key"], "also": ck.get("also") or [], "before": ck.get("before"), "base": ck.get("base"),
                           "after": ck["after"], "used": [len(ck["after"]) - 1 - n for n in seen]})
    if verdict is None:
        return None
    gt.pop("check", None)
    gt["votes"] = []
    if verdict == "pass":
        gt["checked"] = True  # the graphics do limit it: later steps aren't checked
        _tell(said, kind="checked", decided=[["checked"]])
        return None
    after = [f for f in ck["after"] if f is not None][-2:]
    g = gt.setdefault("gfx", {})
    was = dict(g) if said is not None else {}
    for k in [ck["key"]] + (ck.get("also") or []):
        g[k] = ck.get("before")
    if said is not None:
        _tell(said, kind="undo", decided=[["cpu_limited"]], moved=_moved([ck["key"], *(ck.get("also") or [])], was, g, played or {}))
    gt["new"], gt["dir"] = [ck["key"]], "undo"
    gt["cpu_limited"] = {"label": ck.get("label"), "base": ck.get("base"), "after": round(sum(after) / 2, 1)}
    gt["note"] = {"kind": "cause_pending", "via": "check", "avg": round(sum(after) / 2, 1), "target": ck.get("target"),
                  **gt["cpu_limited"]}
    if lower:
        gt["note"].update(fps=lower, goal=goal)  # the next lower stop of the FPS ladder
    return {"kind": "cause_pending", "undo": ck["key"], "label": ck.get("label"), "from": ck.get("to"),
            "to": ck.get("from")}


SPENDS = ("watts", "gfx", "raised", "lowered", "spent", "dir")  # what a proposal to spend margin changes in its entry


def _withdraw_spend(gt: dict, rec: dict, mirrors=None) -> bool:
    """A proposal to spend spare room (fewer watts, better graphics) that hasn't been applied yet is taken back as soon as
    a session played just as the ones that led to it doesn't hold: it says there was no such room. One is enough, it only
    cancels an offer. rec: any recorded session of the goal at this target. mirrors(key): the keys written along with it."""
    un, new = gt.get("unspent"), gt.get("new")
    if not new or performance.verdict(rec)["state"] not in ("below", "unstable"):
        return False
    if not un:  # offered by a version before block 01, which never looked at how smooth it was
        limit = (evidence._power_seen(rec) or [None, None])[1]
        if gt.get("dir") == "down" and new == ["watts"] and isinstance(limit, (int, float)) and limit > (gt.get("watts") or 0):
            gt["watts"] = limit  # as it's played now: nothing to change
        elif gt.get("dir") == "up" and new != ["watts"]:
            off = set(new) | {m for k in new for m in (mirrors(k) if mirrors else [])}
            gt["gfx"] = {k: v for k, v in (gt.get("gfx") or {}).items() if k not in off}
            gt["raised"] = [k for k in gt.get("raised") or [] if k not in off]  # it never was: nothing to undo later
        else:
            return False
        for k in ("new", "dir"):
            gt.pop(k, None)
        gt["votes"] = []
        return True
    # (whatever the game's version: an update is one more reason to stop holding)
    cfg = evidence.same_config(rec, plug=False, build=False)
    old = un.get("as") or []
    if cfg and cfg[-1] == evidence.FG_OFF and evidence.FG_OFF not in old:  # offered before frame generation was looked at
        cfg = cfg[:-1]
    if cfg is not None and len(old) < len(cfg):  # offered before block 03: it said less
        cfg = [x.removesuffix(evidence.IN_FORCE) if isinstance(x, str) else x for x in cfg[:len(old)]]
    if cfg is None or cfg != old:
        return False
    for k in SPENDS:
        gt.pop(k, None)
    gt.update(un.get("was") or {})
    for k in ("new", "unspent"):
        gt.pop(k, None)
    gt["votes"] = []
    return True


def _below(scale, value, top) -> bool:
    """value is below top on its scale (top can be reached going up from value)."""
    x = value
    for _ in range(12):
        nx = optimal.shift(scale, x, 1)
        if nx is None or _same_value(nx, x):
            return False
        if _same_value(nx, top):
            return True
        x = nx
    return False


def _goal_fps(goal: str) -> int:
    """Each goal's FPS target, the panel's ladder: 60 Hz screens 30 · 40 · 40, faster ones 40 · 60 · 60."""
    slow = device.detect()["max_hz"] < 90
    return (30 if slow else 40) if goal == "bateria" else (40 if slow else 60)


FPS_LADDER = (30, 40, 45, 60, 90, 120)  # the FPS control's stops, what learning is kept by and the lower offers
FPS_MIN = 20


def _fps_stop(fps) -> int:
    """The ladder value at or above an FPS target: what learning is kept by (USER_JOURNEY.md, "FPS stops")."""
    fps = int(fps)
    return next((x for x in FPS_LADDER if x >= fps), fps)


def _fps_lower(fps) -> int | None:
    """The next stop of the ladder below an FPS target (60 → 45, 50 → 45), the "can't reach" offer; None below 30."""
    return max((x for x in FPS_LADDER if x < int(fps)), default=None)


_TARGETS_AGAIN: dict = {}  # {app id: when what couldn't be written of its old targets is tried again}


def _targets_moved(x: dict):
    """In a game's record: the target kept for its goal becomes the game's."""
    if x.get("targets"):  # (somebody else may have done it by now)
        old = x["targets"].get((x.get("panel") or {}).get("goal") or x.get("goal_key"))
        x.update(targets={}, fps_target=x.get("fps_target") or (int(old) if old else None))


def _fps_user(appid: int) -> int | None:
    """The player's FPS target for the game (Automatic FPS off), or None. A target stored per goal before Dec 17
    counts for the game's goal."""
    last = _get_last(appid) or {}
    if last.get("targets"):  # once: the target of the game's goal becomes the game's
        _targets_moved(last)  # (who only looks at it is told all the same)
        if not _ONLY_LOOKING.get() and time.monotonic() >= _TARGETS_AGAIN.get(int(appid), 0):  # (asked for several times at each look: not waited for each of them)
            _TARGETS_AGAIN[int(appid)] = time.monotonic() + 60
            if _if_it_can(appid, _change_last, lambda x: (_targets_moved(x), True)[1]):
                _TARGETS_AGAIN.pop(int(appid), None)
    return int(last["fps_target"]) if last.get("fps_target") else None


def _even_refresh(fps, dev: dict) -> int | None:
    """The lowest refresh rate Steam can set that shows every frame for the same time (a whole multiple of the FPS),
    on screens without variable refresh rate; None when there is none (Steam Deck LCD at 31–39 FPS)."""
    lo, hi = dev.get("refresh_min"), dev["max_hz"]
    if not lo or not fps:
        return None
    return next((int(fps) * k for k in range(1, 7) if lo <= int(fps) * k <= hi), None)


def _fps_here(appid: int) -> int | None:
    """The player's FPS target as it is on this screen: one kept on a faster one can't go over this one's rate. The one kept isn't changed. None: Automatic FPS."""
    t = _fps_user(appid)
    return max(FPS_MIN, min(int(t), device.detect()["max_hz"])) if t else None


def _game_fps(appid: int, goal: str) -> int:
    """The game's FPS target: the player's number (one per game) or, with Automatic FPS, _auto_fps."""
    return _fps_here(appid) or _auto_fps(appid, goal)[0]


def _auto_fps(appid: int, goal: str) -> tuple:
    """(FPS, "reference" | "priority" | "held") with Automatic FPS (firstguess.automatic): a documented reference's is where a game starts;
    one already applied, waiting or played with keeps its own. Reading it writes nothing."""
    goal, dev = optimal.GOAL_OF_PRESET.get(goal, goal), device.detect()
    ladder, ref = _goal_fps(goal), firstguess.reference(_read_profile_file(appid), goal)
    held = ((_get_last(appid) or {}).get("auto_fps") or {}).get(goal) or {}
    held = held.get("fps") if isinstance(held, dict) and held.get("device") == dev["id"] else None
    start = firstguess.automatic(dev, ladder, ref, held)
    if held or start[0] == ladder or not _used_before(appid, goal, ladder):
        return start
    return firstguess.automatic(dev, ladder, ref, used=True)


def _used_before(appid: int, goal: str, ladder: int) -> bool:
    """The game was applied, waits or was played at this priority with its automatic target, by a version that only knew the ladder's
    (since block 05 it's noted: _hold_auto). A priority only chosen isn't one in use."""
    def of(g):
        return bool(g) and optimal.GOAL_OF_PRESET.get(g, g) == goal
    last, key = _get_last(appid) or {}, str(appid)
    order = _pending_tdp(appid)
    notes = [last.get("gfx_for"), *(last.get("limits_for") or {}).values(), (order or {}).get("for")]
    if of(last.get("preset")) or of(last.get("gfx_pending")) or any(of(g) for g in (last.get("situ") or {}).values()) \
            or any(isinstance(n, dict) and of(n.get("goal")) and n.get("target") in (None, ladder) for n in notes):
        return True
    # limits that don't say what they're for are the priority's it's at (none chosen: any's), till one is noted (_hold_auto): from
    # then on those in use are, and this one was only chosen
    mine = of(last["goal_key"]) if last.get("goal_key") else not last.get("preset")
    noted = any(isinstance(h, dict) and h.get("device") == device.detect()["id"] for h in (last.get("auto_fps") or {}).values())
    if mine and not noted and (order or any(last.get(k) for k in ("steam", "steam_pending", "fps_cap", "panel_left")) or _native_get().get(key)):
        return True
    rows = _sessions_all().get(key)
    if any(isinstance(r, dict) and _rec_goal(r) == goal and _rec_target(r, goal) == ladder for r in (rows if isinstance(rows, list) else [])):
        return True
    ways = _proofs().get(key)
    if any(w["as"][1:3] == [goal, ladder] for w in (ways.values() if isinstance(ways, dict) else ())
           if isinstance(w, dict) and isinstance(w.get("as"), list)):
        return True
    return any(_name_now(k).split("|")[0] in (f"{goal}@={ladder}", f"{goal}@{_fps_stop(ladder)}") for k in _load_tune().get(key, {}))  # (whatever it says, and under its old name too)


def _choose_goal(appid: int, goal: str):
    """The player's priority from now on. The one before, if it was in use, keeps its target: the limits there are were its."""
    def at(x):
        return x.get("goal_key") or x.get("preset")

    def choose(x):
        if at(x) != old and again:
            return False  # another process chose one meanwhile: it's that one that may have been in use
        _targets_moved(x)  # (one that couldn't be written yet is by the goal there was)
        x["goal_key"] = goal
        return True
    whose = _for_whom(appid)
    for again in (True, True, False):
        old = at(_get_last(appid) or {})
        if old and old != goal and _used_before(appid, optimal.GOAL_OF_PRESET.get(old, old), _goal_fps(optimal.GOAL_OF_PRESET.get(old, old))):
            _hold_auto(appid, old, whose)
        if _change_last(appid, choose, whose) is not False:
            return


def _mark_watts(appid: int, watts, whose: str | None = None):
    """A limit asked for since block 05, and what for: one with no mark is an earlier version's (_power_part, "kept"). One for each
    number of watts: the limit in force goes on having its own while another waits, or if that one is never written."""
    goal, last = _game_goal(appid), _get_last(appid) or {}
    now = {"goal": optimal.GOAL_OF_PRESET.get(goal, goal), "target": _game_fps(appid, goal)}
    marks = last.get("watts_for") or {}
    old = marks.get(str(watts)) or {}
    if {k: old.get(k) for k in now} != now:
        whose = _for_whom(appid) if whose is None else whose
        goal = _game_goal(appid)
        now = {"goal": optimal.GOAL_OF_PRESET.get(goal, goal), "target": _game_fps(appid, goal)}
        p = _power_part(appid, goal)
        mark = {**now, "kept": p.get("value") == watts and (p.get("basis") or {}).get("why") == "kept"}
        _change_last(appid, lambda x: x.update(watts_for={**(x.get("watts_for") or {}), str(watts): mark}), whose)


def _hold_auto(appid: int, goal: str | None, whose: str | None = None):
    """From now on this is the game's automatic target at this priority: something is being applied, or was played, with it."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    if goal not in optimal.GOALS:
        return
    dev = device.detect()["id"]

    def held(x):
        return ((x.get("auto_fps") or {}).get(goal) or {}).get("device") == dev
    if not held(_get_last(appid) or {}):
        whose = _for_whom(appid) if whose is None else whose
        fps = _auto_fps(appid, goal)[0]
        _change_last(appid, lambda x: None if held(x) else x.update(auto_fps={**(x.get("auto_fps") or {}), goal: {"fps": fps, "device": dev}}), whose)


def _scale_watts(w: float, from_fps: int, to_fps: int) -> int:
    """Watts for another FPS target: the part above the device's lowest scales with the FPS (watts aren't
    proportional to FPS), rounded to the device's step and kept within its range."""
    lo, hi = device.detect()["tdp_range"]
    if not device.detect()["known"] and to_fps <= from_fps:
        return int(round(w))  # its lowest isn't known, nor how far down it goes: what held more FPS holds these
    step = _tdp_step()
    v = lo + (float(w) - lo) * int(to_fps) / int(from_fps)
    return int(max(lo, min(hi, round(v / step) * step)))


def _plugged_now(b: dict | None = None) -> bool | None:
    """None: it can't be told (the battery couldn't be read). That's neither plugged in nor on battery. b: _battery(), read."""
    return sensors.plugged((b or _battery())["status"])


_HERE = contextvars.ContextVar("sweetspot_here", default=None)  # the look everything in an evaluation or a write goes by, or what takes it once somebody asks (_diagnosis_facts)


def _here() -> dict:
    """{"screen", "plugged"}: where it's being played. Inside _one_look, always the same answer."""
    at = _HERE.get()
    return at() if callable(at) else at or {"screen": _screen_now(), "plugged": _plugged_now()}


@contextlib.contextmanager
def _one_look(at: dict | None = None):
    """All that's worked out inside goes by one single look at the screen and the charger: two readings in between may not say the
    same, and a proposal put together from both would be nobody's. at: a look taken before. Inside another, that one's kept."""
    if at is None and _HERE.get():
        yield _here()
        return
    at = at or {"screen": _screen_now(), "plugged": _plugged_now()}
    token = _HERE.set(at)
    try:
        yield at
    finally:
        _HERE.reset(token)


@contextlib.contextmanager
def _one_look_later():
    """_one_look, taken by the first that asks for it: nobody looks if nobody does. If it goes wrong it isn't kept, and the next one looks"""
    token = _HERE.set(functools.cache(lambda: {"screen": _screen_now(), "plugged": _plugged_now()}))
    try:
        yield
    finally:
        _HERE.reset(token)


CONTEXT_WAIT = 20  # seconds a queued write waits for the screen and the charger to be readable


def _context_known() -> bool:
    """The screen and the charger can be told now. If not, what's recommended here is only a guess of where "here" is."""
    return None not in _here().values()


def _tune_ctx(appid: int, goal: str, data: dict | None = None) -> list:
    """[screen, resolution, plugged in] a goal would be played with now (as evidence.context): the resolution Optimize writes
    for it, if it writes one, else the one the game has. data: the profile, when it's being put together."""
    data = data if data is not None else _load_profile(appid) or {}
    size = None
    try:
        size = _size_set(appid, data.get("capture"), ((data.get("presets") or {}).get(goal) or {}).get("files"))
    except Exception as e:  # noqa: BLE001
        decky.logger.info(f"Resolution of {appid}: {e}")
    at = _here()
    return [at["screen"], size, at["plugged"]]


def _tune_key(goal: str, fps: int, ctx: list) -> str:
    """Where what's learned at an exact FPS target goes, for each screen, resolution and charger. "bateria@60", without the
    "=", is from before block 03: whatever was learned from 46 to 60, anywhere. It's only read, and stays for an older
    SweetSpot, that doesn't see these."""
    screen, size, plug = ctx
    return f"{goal}@={int(fps)}|{screen or '?'}|{'x'.join(map(str, size)) if size else '?'}|{'?' if plug is None else 'ac' if plug else 'bat'}"


def _learned(d: dict, goal: str) -> list:
    """[(FPS, [screen, resolution, charger] as in the key, entry)] of what was learned for a goal; unreadable keys skipped."""
    out = []
    for k, v in d.items():
        g, _, at = k.partition("@=")
        fps, *ctx = at.split("|")
        if g == goal and fps.isdecimal() and len(fps) < 5 and len(ctx) == 3 and isinstance(v, dict) and not v.get("estimated"):
            out.append((int(fps), ctx, v))
    return out


def _learned_on(e: dict) -> str | None:
    """The device an entry says it was learned on. None: it doesn't say (from before block 03, or a place with no device in it)."""
    p = e.get("place")
    return p[0] if isinstance(p, (list, tuple)) and p and isinstance(p[0], str) and p[0] else None


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e6  # (nor NaN, nor one no float takes)


def _is_name(x) -> bool:
    return isinstance(x, str)


def _list_of(of):
    return lambda x: isinstance(x, list) and all(of(y) for y in x)


def _dict_of(of=lambda x: True):
    return lambda x: isinstance(x, dict) and all(of(y) for y in x.values())


def _shaped(shapes: dict, needs: tuple = ()):
    """{field: whether what's in it is what's kept there}: one that's empty is as good as not there, unless it's needed"""
    return lambda x: isinstance(x, dict) and all(f(x[k]) for k, f in shapes.items() if x.get(k)) and all(x.get(k) for k in needs)


# what an entry of tune.json has in each field (the ones that aren't here are only told or compared, whatever they are)
_SPENT = {"watts": _is_number, "gfx": _dict_of(lambda v: v is None or isinstance(v, (str, int, float))), "raised": _list_of(_is_name), "lowered": _list_of(_is_number), "spent": _is_name, "dir": _is_name}
_ENTRY = {**_SPENT, "new": _list_of(_is_name), "mirrors": _dict_of(lambda v: v is None or _list_of(_is_name)(v)),
          "unspent": _shaped({"as": lambda x: isinstance(x, list) and len(x) > 2, "was": _shaped(_SPENT)}), "votes": _list_of(_dict_of()), "note": _dict_of(), "cpu_limited": _dict_of(),
          "check": _shaped({"key": _is_name, "also": _list_of(_is_name), "base": _is_number, "target": _is_number, "after": _list_of(lambda x: x is None or _is_number(x))}, ("key",)),
          "floor": _is_number, "no_raise": _list_of(_is_name)}


def _understood(e) -> bool:
    """An entry of tune.json with nothing in it of a shape nobody here keeps there. One that has is no evidence, not even by the rest of it: what's odd may be what said that its watts weren't proven yet."""
    return _shaped(_ENTRY)(e)


def _ours(game: dict) -> dict:
    """A game's learned entries, but for those learned on another console (its data was brought over) and those that aren't understood. Without the fields that are there with nothing in them."""
    return {k: {f: x for f, x in v.items() if x or f not in _ENTRY or _ENTRY[f](x)} for k, v in game.items()
            if _understood(v) and _learned_on(v) in (None, device.detect()["id"])}


def _before_margin(v: dict) -> dict:
    """What was learned elsewhere, as a place to start from: without the margin that was spent there (that's proven only where
    it was measured), nor anything offered and not applied yet."""
    un = v.get("unspent") if v.get("new") else None
    if un:
        v = {**{k: x for k, x in v.items() if k not in SPENDS}, **{k: x for k, x in (un.get("was") or {}).items() if x}}
    out = {}
    if v.get("watts"):
        out["watts"] = max([v["watts"], *[w for w in v.get("lowered") or [] if isinstance(w, (int, float))]])
    raised = {m for k in v.get("raised") or [] for m in [k, *((v.get("mirrors") or {}).get(k) or [])]}
    if gfx := {k: x for k, x in (v.get("gfx") or {}).items() if k not in raised}:
        out["gfx"] = gfx
    return json.loads(json.dumps(out))


_SYS_RANGE = {"at": -1e9, "rng": None}


def _span() -> tuple | None:
    """The watts this device takes: a known one's range; on another, only what the system says (looked at once a minute). None: not known."""
    dev = device.detect()
    if dev["known"]:
        return tuple(dev["tdp_range"])
    if time.monotonic() - _SYS_RANGE["at"] > 60:
        lo, hi = _som_get("TdpLimitMin"), _som_get("TdpLimitMax")
        _SYS_RANGE.update(at=time.monotonic(), rng=(lo, hi) if lo is not None and hi is not None and 0 < lo <= hi else None)
    return _SYS_RANGE["rng"]


def _played_span(appid: int) -> tuple | None:
    """The power limits a game was really played at on this very console: what the player sets may go past the model's range."""
    rows, dev = _sessions_all().get(str(appid)), device.detect()["id"]
    ws = [r["limit"] for r in (rows if isinstance(rows, list) else []) if isinstance(r, dict) and isinstance(r.get("limit"), (int, float))
          and not isinstance(r["limit"], bool) and (evidence.place(r) or [None])[0] == dev]
    return (min(ws), max(ws)) if ws else None


def _no_generated(e: dict, menus: dict, fmt: str | None) -> dict:
    """What was learned, without the graphics that would turn frame generation on, nor the keys written along with them."""
    gfx = e.get("gfx") or {}
    if not gfx:
        return e
    bad = {k for k, v in gfx.items() if _generates({"key": k, "value": v, "format": fmt}, menus)}
    if not bad:
        return e
    for k, also in (e.get("mirrors") or {}).items():
        if bad & {k, *(also or [])}:
            bad |= {k, *(also or [])}
    out = {**e, "gfx": {k: v for k, v in gfx.items() if k not in bad}, **{n: [k for k in e[n] if k not in bad] for n in ("new", "raised") if e.get(n)}}
    if e.get("new") and not out["new"]:
        for k in ("new", "dir", "unspent"):
            out.pop(k, None)
    return {k: v for k, v in out.items() if v or k not in ("gfx", "raised")}


def _sound(appid: int, d: dict) -> dict:
    """What was learned of a game, without the watts that can't be this device's: out of what it takes and of what was played here, or,
    on a device nobody knows, with nothing saying where they were learned. Before anything's worked out from them: scaled or cut to
    the range they'd look like good ones. The graphics learned stay, and the file too."""
    unnamed, span, played = device.detect()["known"], _span(), []  # (unnamed: one that doesn't say where counts)
    here = device.detect()["id"]

    def good(w):
        if isinstance(w, bool) or not isinstance(w, (int, float)):
            return False
        if recommendation.within(w, span):
            return True
        if not played:
            played.append(_played_span(appid))
        return played[0] is not None and recommendation.within(w, played[0])

    def strip(e):
        lost = bool(e.get("watts")) and not (good(e["watts"]) and (unnamed or _learned_on(e) == here))
        out = {**e, "lowered": [w for w in e.get("lowered") or [] if good(w)]} if e.get("lowered") else dict(e)
        if lost:
            for k in ("watts", "lowered"):
                out.pop(k, None)
            if out.get("new") == ["watts"]:
                out.pop("unspent", None)  # what it was spent on is gone
            if "watts" in (out.get("new") or []):
                out["new"] = [k for k in out["new"] if k != "watts"]
                out.pop("dir", None)
            if out.get("spent") == "watts":
                out.pop("spent")
        if out.get("floor") is not None and (not unnamed and _learned_on(e) != here or not good(out["floor"])):
            out.pop("floor")
        if isinstance(un := out.get("unspent"), dict) and (was := un.get("was") or {}).get("watts") and (lost or not good(was["watts"])):
            out["unspent"] = {**un, "was": {k: v for k, v in was.items() if k not in ("watts", "lowered", "spent")}}
        return {k: v for k, v in out.items() if v != [] or e.get(k) == []}
    d = {k: strip(v) if isinstance(v, dict) else v for k, v in d.items()}
    if not any(isinstance(v, dict) and v.get("gfx") for v in d.values()):
        return d
    raw = _read_profile_file(appid)  # (once for all of them)
    menus, fmt = _menus(raw), ((raw or {}).get("capture") or _load_discovered(appid) or {}).get("format")
    return {k: _no_generated(v, menus, fmt) if isinstance(v, dict) else v for k, v in d.items()}


def _tune_inherit(d: dict, goal: str, fps: int, ctx: list) -> dict:
    """Not learned with this FPS target, screen, resolution and charger yet: an estimate, and it says from where ("inherited"):
      "context"  the same target elsewhere: the likest place (screen first, then resolution, then charger);
      "before"   learned before block 03, that didn't say where: as it was being used at this target;
      "fps"      a higher target, its watts scaled (what held more FPS holds this).
    Values only. No votes, no mark of what limits it, no limit that didn't hold, nothing settled comes along."""
    here = _tune_key(goal, fps, ctx).split("|")[1:]

    def alike(at):
        return [a == b for a, b in zip(at, here)]
    rows = [(f, at, v) for f, at, v in _learned(d, goal) if v.get("gfx") or v.get("watts")]
    same = sorted((x for x in rows if x[0] == fps), key=lambda x: (alike(x[1]), str(x[2].get("at") or "")), reverse=True)
    if same:
        return {"inherited": "context", **_before_margin(same[0][2])}
    old = d.get(f"{goal}@{_fps_stop(fps)}")
    if isinstance(old, dict) and any(old.get(k) for k in ("gfx", "watts", "new")):
        out = {k: old[k] for k in ("gfx", "watts", "lowered", "raised", "spent", "build") if old.get(k)}
        un = old.get("unspent") if old.get("new") else None
        if un and (un.get("as") or [None] * 3)[2] != fps:
            # offered at another target and never applied: what there was before it
            out = {**{k: v for k, v in out.items() if k not in SPENDS}, **{k: v for k, v in (un.get("was") or {}).items() if v}}
        elif old.get("new"):  # still on offer, and taken back if it doesn't hold
            out.update({k: old[k] for k in ("new", "dir", "unspent") if old.get(k)})
        return {"inherited": "before", **json.loads(json.dumps(out))}
    above = sorted((x for x in rows if x[0] > fps), key=lambda x: (-x[0], alike(x[1]), str(x[2].get("at") or "")), reverse=True)
    if above:
        at, _, v = above[0]
        out = _before_margin(v)
    else:  # from before block 03, at a higher stop
        at, v = next(((s, v) for s in FPS_LADDER if s > fps and isinstance(v := d.get(f"{goal}@{s}"), dict)
                      and (v.get("gfx") or v.get("watts"))), (None, {}))
        out = json.loads(json.dumps({k: v[k] for k in ("gfx", "watts") if v.get(k)}))
        if v.get("watts") and v.get("lowered"):
            # what it was lowered from, in the same proportion: the way back if it doesn't hold here. At least a
            # step up, that rounding may have eaten
            top = max(_scale_watts(v["lowered"][-1], at, fps), _scale_watts(v["watts"], at, fps) + _tdp_step())
            if (top := min(top, device.detect()["tdp_range"][1])) > _scale_watts(v["watts"], at, fps):
                out["lowered"], out["spent"] = [top], "watts"
    if out.get("watts"):
        out["watts"] = _scale_watts(out["watts"], at, fps)
    return {"inherited": "fps", **out} if out else {}


# what learning recommends, and what goes with it: with an estimate it's elsewhere's, until any of it changes here
LEARNED = ("watts", "gfx", "raised", "mirrors", "lowered", "spent", "dir", "new", "unspent")


def _with_estimate(d: dict, kept: dict | None, goal: str, fps: int, ctx: list) -> dict:
    """What there is for a place: its own, or an estimate with what's been noted there so far (votes…)."""
    if kept is None or kept.get("estimated"):
        return {**_tune_inherit(d, goal, fps, ctx), **{k: v for k, v in (kept or {}).items() if k != "estimated"}}
    return kept


def _without_old_notes(appid: int, tunes: dict) -> dict:
    """{priority: what was learned}, to be shown: without the note of one whose sessions were of another version of the game. It isn't of this one, and its figures would be read as today's. Only what's shown: what's kept, what's recommended and what learning
    goes by stay as they are, so it's back if that version is. Not knowing either version, it's told as it is. The version is only looked at if there's a note, and once."""
    # of a check ("via"), with no mark of it left: the mark is noted with it, and only another version takes it away (_learn_from)
    old = {g for g, x in tunes.items() if (x.get("note") or {}).get("via") == "check" and not x.get("cpu_limited")}
    asks = {g: x["build"] for g, x in tunes.items() if x.get("note") and x.get("build") and g not in old}
    if asks and (now := _version_now(appid)):
        old |= {g for g, v in asks.items() if v != now}
    return {g: {k: v for k, v in x.items() if k != "note"} if g in old else x for g, x in tunes.items()}


def _estimated(gt: dict) -> str | None:
    """Where the recommendation comes from when it isn't learned as it's played now (_tune_inherit), if it changes anything."""
    return gt.get("inherited") if gt.get("watts") or gt.get("gfx") else None


ALL_ODD = None  # (_tune_kept's name for what there is under a game's id when it isn't even entries: no name a file can have, and never understood)


def _tune_kept(appid: int) -> dict | None:
    """All that's learned of a game right now, to be told later from what there is by then (_tune_get's kept). None: it can't be read, and nobody knows.
    A damaged file recommends nothing, as for _load_tune: it's whoever learns next that sets it aside (_to_change), so that has to go on."""
    try:
        was, a = json.loads(TUNE_FILE.read_text()), str(int(appid))
        d = _tune_as_now(was)
        return d[a] if a in d else {ALL_ODD: was[a]} if isinstance(was, dict) and a in was else {}
    except (FileNotFoundError, ValueError):
        return {}
    except OSError:
        return None


def _tune_get(appid: int, goal: str, fps=None, ctx: list | None = None, raw: bool = False, kept: dict | None = None) -> dict:
    """What learning holds for the game's goal at its exact FPS target on this screen, resolution and charger (ctx: another, as
    evidence.context). Not learned there yet, an estimate ("inherited": _tune_inherit). Learned on another console (its data
    was brought over): nothing of it is this one's; nor watts that can't be (_sound; raw: them too, to know an old limit by).
    By what the entries say alone: whose each thing is, if it were noted in them, isn't part of what's recommended (noted.py).
    kept: what there was at another moment (_tune_kept), and not now."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    exact = int(fps or _game_fps(appid, goal))
    d = _ours(noted.plain(_load_tune().get(str(appid), {}) if kept is None else kept))
    if not d:
        return {}
    ctx = ctx or _tune_ctx(appid, goal)
    d = d if raw else _sound(appid, d)
    return _with_estimate(d, d.get(_tune_key(goal, exact, ctx)), goal, exact, ctx)


def _offered(appid: int, goal: str) -> dict:
    """What's recommended for a goal, and where: {"goal", "fps", "ctx", "gt"}. To be read before looking at whether it's in place, by the same look (_one_look), and handed to _confirm_new."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    if not _load_tune().get(str(appid)):
        return {"goal": goal, "fps": None, "ctx": None, "gt": {}}  # nothing learned: where it's played isn't looked for (it reads the profile, and this may be on the event loop)
    fps, ctx = _game_fps(appid, goal), _tune_ctx(appid, goal)
    return {"goal": goal, "fps": fps, "ctx": ctx, "gt": _tune_get(appid, goal, fps, ctx)}


def _cant_tell(gt: dict, unread: set) -> bool:
    """Whether what's on offer is in place can't be told: it's of the graphics, and the player's own values couldn't be read as it was looked at. It goes on being new till it's looked at again. Watts alone aren't theirs."""
    return bool(unread) and any(k != "watts" for k in gt.get("new") or [])


def _same_offer(gt: dict, seen: dict) -> bool:
    """What an entry recommends is what was seen, though somebody may have noted since that it's in place: by what it says (without the notes there may be in it), and nothing of its votes nor when it was written.
    One that's on offer now and wasn't when it was seen is another, even with the same values."""
    but = () if gt.get("new") else ("new", "unspent")

    def what(e):
        said = noted.plain({"": e})[""]
        return json.dumps({k: said[k] for k in LEARNED if k in said and k not in but}, sort_keys=True)
    return what(gt) == what(seen)


def _offer_print(whose: list, game: dict) -> list:
    """What's recommended of a game, whatever the place, as two marks: all it says, and the same without what's on offer (which goes as it's noted that it's in place). They only say whether it's still that, in the
    same session (whose: its name, and whose the game's id is): another's of the very same are others. Whoever has the note and guesses what's recommended can tell they're right. Nothing of the votes, the notes nor when it was written is in it.
    Of what's understood and this console's, as it's recommended by (_ours): one that turns odd, by whatever is in it, or that's put right, isn't the same any more. One that was odd all along isn't told (_update_tune's opened)."""
    said = {k: {f: e[f] for f in LEARNED if f in e} for k, e in _ours(noted.plain(game)).items()}

    def mark(but=()):
        left = {k: {f: v for f, v in e.items() if f not in but} for k, e in said.items()}
        return hashlib.sha256(json.dumps([whose, {k: e for k, e in left.items() if e}], sort_keys=True).encode()).hexdigest()[:32]
    return [mark(), mark(("new", "unspent"))]


def _is_offer_print(x) -> bool:
    return isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) and re.fullmatch("[0-9a-f]{32}", y) for y in x)


def _as_opened(appid: int, goal: str, fps, where: list, opened) -> dict | None:
    """What was recommended there as a session was opened (_tune_get). None: nobody knows, and then it's neither learned from nor takes anything back.
    opened: all there was (_tune_kept), as whoever saw it open has it; or, for one that was found open, (whose, its marks: _offer_print), that only say whether what there is now is still that. An
    estimate comes from other places by more than what they recommend, so that isn't told by them. _AS_IT_IS: whoever asks doesn't say, and it's what there is now."""
    if opened is _AS_IT_IS:
        return _tune_get(appid, goal, fps, where)
    if isinstance(opened, dict):
        return _tune_get(appid, goal, fps, where, kept=opened)
    if not isinstance(opened, tuple) or not _is_offer_print(opened[1]) or (game := _tune_kept(appid)) is None:
        return None
    gt = _tune_get(appid, goal, fps, where, kept=game)
    n = 0 if gt.get("new") else 1  # (on offer now: it had to be then, just the same)
    return gt if not gt.get("inherited") and _offer_print(opened[0], game)[n] == opened[1][n] else None


UNREAD_CLOSE = "the player's own values can't be read now: the session is kept, and nothing is learned from it"
NOT_TOLD = "not told"  # (_confirm_new: what's on offer is in place, but it comes from elsewhere, and what there is of this place isn't understood)


def _confirm_new(appid: int, seen: dict, owner: str, played: bool = False, opened=_AS_IT_IS) -> bool | str | None:
    """What was on offer (seen: _offered) is in place: it's no longer new. Looked at again with the turn taken, for it may have waited: if it's another offer by then, or the FPS target, the screen, the resolution
    or the charger aren't those, nobody has seen that one in place, and it's left as it is: False. True too if somebody noted it first. None: it couldn't be written (_update_tune), unless it's NOT_TOLD.
    played: seen in a session, whose place is what counts and not the one there is now; and what it was offered over goes too. opened: what that session was opened with (_update_tune). It may wait: not on the event loop.
    Whoever only sees it now has no opening to go by: over an entry of this place that isn't understood nothing's written, for being in place what an older one says tells nothing of that one. It's NOT_TOLD if what's on offer
    is still that, for looking again would change nothing."""
    goal, fps, ctx = seen["goal"], seen["fps"], seen["ctx"]
    asked = []

    def fn(gt):
        asked.append(1)
        if not played and (_game_fps(appid, goal) != fps or _tune_ctx(appid, goal) != ctx):
            return False
        if not _same_offer(gt, seen["gt"]):
            return False
        gt.pop("new", None)
        if played:
            gt.pop("unspent", None)
        return True
    out = _update_tune(appid, goal, fn, fps, ctx, owner=owner, opened=opened if played else None)
    if not out and not asked and not played and (game := _tune_kept(appid)) and _odd_entry(game, _tune_key(goal, fps, ctx)) is not None \
            and _game_fps(appid, goal) == fps and _tune_ctx(appid, goal) == ctx and _same_offer(_tune_get(appid, goal, fps, ctx, kept=game), seen["gt"]):
        return NOT_TOLD  # (also if it couldn't be looked at in its turn)
    if out is False:
        decky.logger.info(f"Learning {appid} ({goal}): what was seen in place isn't what's on offer here now: that one goes on being new")
    return out


def _tdp_step() -> int:
    """One step of the power limit: 1 W on handhelds that top out at 15 W (Steam Deck), 2 W on the bigger ones."""
    return 1 if device.detect()["tdp_range"][1] <= 15 else 2


def _tune_entry(spec: dict | None, key: str, value):
    """A file entry for a learned setting the goal's profile doesn't write yet (a curated preset may list only a
    few): only for a key of the file SweetSpot already reads for the game. None when it can't be written."""
    if not spec or not spec.get("file") or key not in (spec.get("keys") or []):
        return None
    name = autoprofile._base_name(spec["format"], key) or key
    if not discovery.is_gfx(name):
        return None  # learned by an earlier version, no longer taken as graphics
    lab = autoprofile.label_for(name)
    return {"file": spec["file"], "format": spec["format"], "key": key, "value": value, "label": lab, "setting": lab}


def _apply_tune(appid: int, data: dict):
    """The learned power limit and graphics go into the profile's goals: Optimize writes them like any other."""
    for goal in optimal.GOALS:
        pr = (data.get("presets") or {}).get(goal)
        gt = _tune_get(appid, goal, None, _tune_ctx(appid, goal, data)) if pr else None
        if not gt:
            continue
        new = set(gt.get("new") or [])
        if gt.get("watts"):
            pr["tdp_profile"] = pr.get("tdp_w")  # what it said before anything was learned
            pr["tdp_w"], pr["tdp_tuned"], pr["tdp_new"] = gt["watts"], True, "watts" in new
            pr["tdp_estimate"] = gt.get("inherited")
        g = gt.get("gfx") or {}
        if not g or pr.get("captured_at"):
            continue  # the player's own captured settings are never changed
        if pr.get("like"):
            pr["like_why"] = "adapted"  # learned on top of another priority's graphics: they aren't the ones measured any more
        moved, before = {}, [dict(f) for f in pr.get("files") or []]
        mine = _load_overrides(appid).get(goal) or {}  # the player's own values stand, set before or after it was learned
        have = {f["key"] for f in pr.get("files") or []}
        for k, v in g.items():
            if k in have or pr.get("files") is None:
                continue
            # another goal's entry for it has the menu's name and options; else one from the file SweetSpot reads
            tpl = next((dict(f) for p in (data.get("presets") or {}).values() if _allowed(data, p) and not p.get("captured_at")
                        for f in p.get("files") or [] if f["key"] == k), None)
            v = mine.get(k, v)
            e = {**tpl, "value": v} if tpl else _tune_entry(data.get("capture"), k, v)
            if e:
                pr["files"].append(e)
        pairs = _second_places(pr.get("files"))
        new |= {k for x in new & mine.keys() for k in (gt.get("mirrors") or {}).get(x) or []}  # raised as one, and the one that names them is the player's: what's new is the rest
        held = {c for c, group in pairs.items() if group["key"] in mine}  # the player set the group: its second place isn't moved from under it
        for f in pr.get("files") or []:
            if f["key"] in g and f["key"] not in mine and _gkey(f) not in held:
                v = g[f["key"]]
                if isinstance(f.get("value"), bool):
                    v = str(v).strip().lower() in ("true", "1", "on", "yes", "enabled")
                elif isinstance(f.get("value"), (int, float)) and optimal._num(v) is not None:
                    n = optimal._num(v)
                    v = int(n) if float(n).is_integer() else n
                f["value"] = v
                f["tuned_new"] = f["key"] in new
                moved[_gkey(f)] = v
        for f in pr.get("files") or []:  # Unreal's mirror of the sg.* groups follows them
            if f["key"] not in mine and (group := pairs.get(_gkey(f))) and _gkey(group) in moved:  # (what the player set there stays)
                f["value"] = moved[_gkey(group)]
        # everything put together: a setting that would end up turning frame generation on goes back whole, in all its places
        on = {f.get("label") or f["key"] for f in pr.get("files") or [] if f["key"] not in mine and _generates(f, data.get("menus"))}
        if on:
            was = {_gkey(f): f for f in before}
            pr["files"] = [f for f in (was.get(_gkey(f)) if (f.get("label") or f["key"]) in on and f["key"] not in mine else f for f in pr["files"]) if f]


def _panel_now(appid: int, panel: dict | None, gfx, checkable) -> dict | None:
    """The panel's last state, corrected for what changed since it looked: a setting changed in the file, or an
    improvement that is no longer pending."""
    if not panel:
        return panel
    if panel.get("state") == "improve" and \
            not _tune_get(appid, panel.get("goal")).get("new"):
        panel = {**panel, "state": "optimized" if gfx == panel.get("goal") else "not_optimized"}
    if panel.get("state") == "optimized" and checkable and gfx != panel.get("goal"):
        panel = {**panel, "state": "not_optimized"}  # a setting changed since the panel last looked
    return panel


# ----- What SweetSpot can do for a game and its state (advisor/capabilities.py, docs/CAPABILITIES.md)
def _measure_seen() -> dict:
    """{metric: True/False}: which measurements this device's sessions gave; a metric never checked is absent."""
    try:
        d = json.loads(MEASURE_SEEN.read_text())
        return {k: v for k, v in d.items() if k in capabilities.METRICS and isinstance(v, bool)}
    except (OSError, ValueError, AttributeError):
        return {}


def _note_measures(ses: dict):
    """After a session long enough to tell: which metrics answered. A metric seen once stays seen; battery drain is
    only known from a session played unplugged."""
    got = {"fps": bool(ses.get("fps")), "stability": any(len(x) > 1 and x[1] for x in ses.get("fps") or []),
           "apu_w": bool(ses.get("apu_n")), "gpu": bool(ses.get("gpu_n")), "temp": bool(ses.get("t_n"))}
    if not ses.get("plug0") and not ses.get("plugged_any") and ses.get("bat0") is not None \
            and _battery()["status"] == "Discharging":
        got["battery"] = True  # unplugged from the start to the end, never plugged in between
    old = _measure_seen()
    new = {k: old.get(k) is True or got.get(k, old.get(k)) for k in set(old) | set(got)}
    new = {k: v for k, v in new.items() if v is not None}
    if new != old:
        _write_atomic(MEASURE_SEEN, json.dumps(new))


# What an Optimize left unapplied ({component: reason}): shown until that part is applied, or a Restore
BEFORE_WRITING = ("outside", "identity", "file_missing", "same_file", "template", "prepare_failed", "proposal_changed")  # refused with nothing written: looked for where another game is, maybe
OP_ATTENTION = ("file_missing", "same_file", "template", "outside", "identity", "interrupted", "prepare_failed", "unexpected")


# Its own file, outside the game's records: a failed write leaves those exactly as they were (plan block 00B).
def _op_file(appid: int) -> Path:
    return APPLIED_DIR / f"{int(appid)}.op.json"


def _op_get(appid: int) -> dict:
    try:
        d = json.loads(_op_file(appid).read_text())
        return {k: v for k, v in d.items() if k in capabilities.COMPONENTS and isinstance(v, str)}
    except (OSError, ValueError, AttributeError):
        return {}


def _names(x) -> bool:
    return isinstance(x, list) and all(isinstance(k, str) for k in x)


def _op_half(appid: int) -> dict:
    """The files that a write left halfway, till they're known to be right: {path: {"copy": the copy taken right before that write, "keys": what
    it was writing there (None: it isn't known)}}. HALF_UNKNOWN as a path, with no copy: nothing says which ones, so nothing that's written or restored later shows that they're right, and it's never taken off. Kept beside the graphics' mark, that stays as long as there's any."""
    try:
        d = json.loads(_op_file(appid).read_text()).get("half")
        return {p: {"copy": x.get("copy"), "keys": x.get("keys")} for p, x in d.items() if isinstance(x, dict)
                and isinstance(x.get("copy"), (str, type(None))) and (x.get("keys") is None or _names(x["keys"]))}
    except (OSError, ValueError, AttributeError):
        return {}


HALF_UNKNOWN = "?"


def _still_half(half: dict, wrote: set | None = None, back: tuple | None = None) -> dict:
    """What of it an operation that ended well hasn't settled. wrote, an Optimize: the settings that are as asked, by their _gkey; settled if everything that was
    being written there is among them (another priority's may not touch it), wherever the game's folder is by now. back, a Restore: (its copy, the paths put back); settled if the copy's from
    before that write: one taken since has the file as it was left."""
    def settled(p: str, x: dict) -> bool:
        if back:
            return p in back[1] and x["copy"] is not None and back[0] <= x["copy"]
        return x["keys"] is not None and set(x["keys"]) <= (wrote or set())
    return {p: x for p, x in half.items() if not settled(p, x)}


def _op_set(appid: int, part: str | None, reason: str | None = None, half=None):
    """part None: everything was put back (Restore). half(what there is) → what's left halfway from now on (_op_half): while there's any, the graphics' mark isn't taken off."""
    with _LAST_LOCK:
        op, was = _op_get(appid), _op_half(appid)
        new = {} if part is None else {**{k: v for k, v in op.items() if k != part}, **({part: reason} if reason else {})}
        left = half(was) if half else was
        if left:
            new.setdefault("graphics", "interrupted")
        if new == op and left == was:
            return
        if left:
            new["half"] = left
        if new:
            APPLIED_DIR.mkdir(parents=True, exist_ok=True)
            _write_atomic(_op_file(appid), json.dumps(new))
        else:
            _op_file(appid).unlink(missing_ok=True)


def _op_noted(appid: int, part: str | None, reason: str | None = None, half=None) -> bool:
    """_op_set as an operation on the game's files ends, done or not: with the data of the game it was for, never with another's that the shortcut opens by then. That it can't be noted is logged, and changes nothing of how it ended.
    → False: it can't be, for now."""
    try:
        if int(appid) < STEAM_SHORTCUT_MIN:
            _op_set(int(appid), part, reason, half)
        else:
            with _record_turn(appid, _operated_for(appid)):
                _op_set(int(appid), part, reason, half)
    except (_ChangedHands, _AnothersGame):
        decky.logger.error(f"How it ended for {appid} ({reason or 'done'}) isn't noted: the shortcut is another game's by now")
        return False
    except OSError as e:
        decky.logger.error(f"How it ended for {appid} ({reason or 'done'}) can't be noted: {e}")
        return False
    return True


def _left_halfway(appid: int, files: dict | None, keys: dict | None) -> bool:
    """A write was cut short or failed, it couldn't be undone and nobody will try again: it's noted, whoever found out (also the plugin as it starts, with nobody to tell).
    files: {path that isn't back: the stamp of the copy from right before}; None: which ones can't be known. keys: {path: the settings being written in it},
    or None (a Restore, or a journal of an earlier version). → _op_noted"""
    def add(was: dict) -> dict:
        out = dict(was)
        for p, copy in ({HALF_UNKNOWN: None} if files is None else files).items():
            x, k = {"copy": copy, "keys": None}, (keys if isinstance(keys, dict) else {}).get(p)
            if _names(k):
                x["keys"] = k
            if (old := out.get(p)):  # twice: what there was before the first, and all that was being written
                x = {"copy": min((c for c in (old["copy"], copy) if c), default=None),
                     "keys": sorted({*old["keys"], *x["keys"]}) if old["keys"] is not None and x["keys"] is not None else None}
            out[p] = x
        return out
    return _op_noted(appid, "graphics", "interrupted", add)


def _files_in(appid: int, stamp: str) -> list:
    """The paths that a copy has, confirmed or not; none if it can't be read or isn't as it's written."""
    try:
        return [str(e["path"]) for e in _manifest(appid, stamp, provisional=True)["files"]]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _copies_of_it(appid: int) -> list:
    """The journal can't be read, so it doesn't say which its copy was. A write that took one leaves it there, the newest and not confirmed: it's confirmed, for Restore to go back
    to it. The newest one listed counts too: a Restore that finds the files to be as that one has them takes none (_same_as_copy), and the other may be of an earlier write.
    → their stamps; none if one's there and can't be used"""
    root, listed = _journal(appid).parent, _stamps(appid)[-1:]
    try:
        own = max((d.name for d in root.iterdir() if d.is_dir() and d.name > (listed or [""])[0] and filesafe.provisional(d)), default=None)
    except OSError:
        return []
    if own is None:
        return listed
    return [*listed, own] if _files_in(appid, own) and filesafe.promote(root / own) else []


def _could_be_halfway(appid: int, copies: list) -> dict | None:
    """_left_halfway's files for such a journal, by _copies_of_it: each one's that they have. None: they don't say, or one isn't there any more."""
    out: dict = {}
    for stamp in copies:
        if not (files := _files_in(appid, stamp)):
            return None
        out.update(dict.fromkeys(files, stamp))
    return out or None


UNSAID = "journal.unsaid-"  # one set aside that couldn't be noted (no room, most likely: a rename needs none). It's tried again with the game's next operation, or as the plugin starts


def _not_undone(appid: int, r: dict | None):
    """_left_halfway, by what filesafe.recover says. With every file back and only a record that isn't, or its journal still there, nothing's noted here. (Pressed right then, Optimize says it was interrupted all the same, and notes that: any Optimize that's written takes it off.)"""
    if not r or r["rolled_back"] or r["waiting"] and not r.get("given_up"):
        return
    res, aside, copies = r.get("result") or {}, Path(r["aside"]) if r.get("aside") else None, []
    if res:
        files = {p: Path(r["copy"]).name for k in ("failed", "missing") for p in res.get(k) or [] if not p.startswith("record ")}
    else:
        copies = [] if r.get("waited") else _copies_of_it(appid)  # (one that waited for its folder may be older than those there are now)
        files = _could_be_halfway(appid, copies)
    if files != {} and not _left_halfway(appid, files, r.get("keys")) and aside:
        with contextlib.suppress(OSError):  # (its name says which copies: there may be others by the time it's noted)
            os.replace(aside, aside.with_name(f"{UNSAID}{'+'.join(copies) or 'none'}.{aside.name.partition('-')[2]}"))


def _say_unsaid(appid: int):
    """Those that couldn't be noted then. (Which of its files were back isn't known by now: all of them are.)"""
    for j in sorted(_journal(appid).parent.glob(UNSAID + "*.json")):
        copies, _, rest = j.name.removeprefix(UNSAID).partition(".")
        try:
            d = json.loads(j.read_text())
            files, keys = {str(p): Path(d["copy"]).name for p in d["files"]}, d.get("keys")
        except OSError:
            continue
        except (ValueError, KeyError, TypeError):
            files, keys = _could_be_halfway(appid, copies.split("+")), None
        if _left_halfway(appid, files, keys):
            with contextlib.suppress(OSError):
                os.replace(j, j.with_name("journal.failed-" + rest))


def _proposal(profile: dict | None, preset: str | None) -> str | None:
    """The graphics Optimize would write for a goal, as a short fingerprint: what the player saw and accepted, to tell
    whether it's still the same when it's written (block 02). None: nothing to write."""
    import hashlib
    pr = ((profile or {}).get("presets") or {}).get(preset) or {}
    fitted = set(pr.get("fitted") or [])  # these follow the game's own file, which it may rewrite as it closes
    files = [c for c in pr.get("files") or [] if str(c.get("key")).rpartition("/")[2] not in fitted]
    if not files:
        return None
    raw = json.dumps(sorted([str(c.get("file")), str(c.get("key")), str(c.get("value"))] for c in files))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _graphics_parts(appid: int, spec: dict, data: dict) -> dict | None:
    """What candidates.build() takes, from the game's own file and the profile's values for each priority. None: it can't be read."""
    now = _read_values(appid, spec) if spec and spec.get("format") in GETTERS else {}
    if not now:
        return None
    files = {g: [f for f in ((data.get("presets") or {}).get(g) or {}).get("files") or []] for g in optimal.GOALS}
    options = _menus(data)
    # Unreal says each group twice: told from every priority's entries together, so what's unclear in one is in all
    every = [f for g in files.values() for f in g]
    second, by = _second_places(every), {_gkey(f): f["key"] for f in every}
    twice = [sorted((by[c], group["key"])) for c, group in second.items()]
    takes = {k: list(o) for k, o in options.items()}
    if data.get("adapter_verified"):  # checked: what it writes for any priority is something the file takes
        for f in (f for g in files.values() for f in g):
            takes.setdefault(f["key"], []).append(f["value"])
    return {"sets": {g: {f["key"]: f["value"] for f in fs} for g, fs in files.items()}, "now": now, "scales": _scales(appid, spec, now, data),
            "names": {k: autoprofile._base_name(spec["format"], k) or k for k in now}, "options": takes, "texts": options,
            "paths": {k: _setting_path(spec["format"], k) for k in now},
            "hidden": tuple(data.get("not_in_menu") or ()), "mirrors": {a: [b] for a, b in twice}}


def _here_refs(refs: dict) -> dict:
    dev = device.detect()
    return {g: r for g, r in refs.items() if r and firstguess.here(r, dev) and r["documented"]}


def _gfx_marks(appid: int, goal: str, last: dict | None = None) -> dict:
    """{FPS target: the priority whose graphics this one was applied with there}, on this console. "*": at one that isn't known."""
    out, dev = {}, device.detect()["id"]
    for k, v in ((last if last is not None else _get_last(appid) or {}).get("gfx_from") or {}).items():
        g, _, fps = k.partition("@")
        if g == goal and (fps.isdigit() or fps == "*") and isinstance(v, dict) and v.get("device") == dev:
            out[int(fps) if fps.isdigit() else fps] = v.get("from")
    return out


def _applied_at(last: dict) -> list:
    """The FPS targets a game was applied at, from the limits SweetSpot left (not where the player moved Steam's slider)."""
    st = {} if (last.get("steam_player") or {}).get("fps") else last.get("steam") or {}
    return [x for x in dict.fromkeys((last.get("fps_cap"), st.get("fps"), (last.get("steam_pending") or {}).get("fps"))) if x]


def _gfx_noted(appid: int, last: dict, goal: str | None = None, like: str | None = None, fps: int | None = None) -> dict:
    """last's gfx_from, with what an earlier version applied and never noted (its own graphics, at the targets it was at), and what's
    being applied now: goal, at fps, with like's."""
    dev, have = device.detect()["id"], dict(last.get("gfx_from") or {})
    old = optimal.GOAL_OF_PRESET.get(last.get("preset"))
    if old and not _gfx_marks(appid, old, last):
        have.update({f"{old}@{at}": {"from": old, "device": dev} for at in _applied_at(last) or ["*"]})
    if goal in optimal.GOALS and fps:
        have[f"{goal}@{fps}"] = {"from": like or goal, "device": dev}
    return have


def _graphics_used(appid: int, goal: str, fps: int) -> bool:
    """The priority's own graphics were applied, wait or were played at this FPS target, by a version that didn't note it."""
    def of(g):
        return bool(g) and optimal.GOAL_OF_PRESET.get(g, g) == goal
    last = _get_last(appid) or {}
    if of(last.get("gfx_pending")) and (last.get("gfx_for") or {}).get("target") in (None, fps):
        return True
    marks = _gfx_marks(appid, goal, {"gfx_from": _gfx_noted(appid, last)})
    if fps in marks or "*" in marks:
        return True
    # (one that says whose graphics they were is from since then: what's in use now is what the marks say)
    return any(isinstance(r, dict) and "gfx_of" not in r and of(r.get("preset")) and _rec_goal(r) == goal and _rec_target(r, goal) == fps
               for r in _sessions_all().get(str(appid)) or [])


def _hold_used(appid: int):
    """What's in use since before it was noted is noted now: the limit or the priority that says it is about to change."""
    def note(last):
        if (have := _gfx_noted(appid, last)) != (last.get("gfx_from") or {}):
            last["gfx_from"] = have
    _change_last(appid, note)


def _hold_gfx(appid: int, goal: str, whose: str | None = None):
    """What this priority's graphics are at its FPS target from now on: they were played with."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    if goal not in optimal.GOALS:
        return
    whose = _for_whom(appid) if whose is None else whose
    fps, marks = _game_fps(appid, goal), _gfx_marks(appid, goal)
    if fps in marks or "*" in marks:
        return
    pr = ((_load_profile(appid) or {}).get("presets") or {}).get(goal) or {}
    _change_last(appid, lambda last: last.update(gfx_from=_gfx_noted(appid, last, goal, pr.get("like"), fps)), whose)


def _menus(data: dict | None) -> dict:
    """{key: {value: what the game's menu calls it}}, from everything a profile says of a setting."""
    out = dict((data or {}).get("menus") or {})
    for pr in ((data or {}).get("presets") or {}).values():
        for f in pr.get("files") or []:
            if f.get("options"):
                out[f["key"]] = {**f["options"], **(out.get(f["key"]) or {})}
    # a setting kept in two places has one menu, though only one of them brings it: the same label, and always the same value, one
    # of the menu's. (The label alone may be two settings')
    said: dict = {}
    for goal, pr in ((data or {}).get("presets") or {}).items():
        for f in pr.get("files") or []:
            if f.get("label"):
                said.setdefault(f["label"], {}).setdefault(f["key"], {})[goal] = optimal._norm(f.get("value"))
    for keys in said.values():
        for k in [k for k in keys if k not in out]:
            twin = next((x for x in keys if x in out and keys[x] == keys[k] and set(keys[k].values()) <= {optimal._norm(o) for o in out[x]}), None)
            if twin:
                out[k] = out[twin]
    return out


def _generates(f: dict, menus: dict | None = None) -> bool:
    """A profile's entry that leaves frame generation on, or not known to be off: by its switch, or by an option that comes with it.
    menus: _menus(), for an entry that doesn't bring its own."""
    menu = {**((menus or {}).get(f["key"]) or {}), **(f.get("options") or {})}
    found = rendering.frames([{"key": f["key"], "name": _setting_path(f.get("format"), f["key"]), "value": f.get("value"),
                               "text": {optimal._norm(o): x for o, x in menu.items()}.get(optimal._norm(f.get("value")))}])
    return bool(found) and found["state"] != "off"


def _reference(data: dict | None, goal: str) -> dict | None:
    """firstguess.reference; its FPS aren't a measurement of what the game draws if its own set comes with frame generation."""
    ref = firstguess.reference(data, goal)
    if ref and ref["measured"] and any(_generates(f, _menus(data)) for f in (((data or {}).get("presets") or {}).get(goal) or {}).get("files") or []):
        ref["measured"] = False
    return ref


def _leave_generated(appid: int, data: dict):
    """No priority turns frame generation on, by its switch or by an option that comes with it, whoever wrote the profile. What the
    player set for it here, or captured, is theirs."""
    for goal, pr in (data.get("presets") or {}).items():
        mine = _load_overrides(appid).get(goal) or {}
        if pr.get("files"):
            pr["files"] = [f for f in pr["files"] if f["key"] in mine or not _generates(f, data.get("menus"))]


def _start_lighter(appid: int, data: dict, refs: dict, said: set):
    """Asked for more FPS than a priority's graphics are known to give, and a lighter one of this same game was measured at that very
    target on this very console: it starts from that one's graphics, and its watts. The priority and the target stay as they are.
    Never over what the player captured, what's in use, nor what was learned; and only if the whole set can be written."""
    refs = _here_refs(refs)
    for goal in ("equilibrado", "calidad"):
        pr = (data.get("presets") or {}).get(goal)
        if not pr or goal not in said or goal in _load_captures(appid) or not data.get("adapter_verified"):
            continue
        fps = pr["target_fps"]
        marks, last = _gfx_marks(appid, goal), _get_last(appid) or {}
        mark = marks.get(fps) or marks.get("*")
        if not mark and last.get("gfx_pending") == goal and (last.get("gfx_for") or {}).get("target") == fps:
            mark = last["gfx_for"].get("like")  # accepted, and it waits for the game to close
        g = mark if mark in candidates.LIGHTER[goal] else None if mark else candidates.measured_lighter(goal, fps, refs)
        if not g or g not in said or not mark and _graphics_used(appid, goal, fps):
            continue
        try:
            if not mark and ((t := _tune_get(appid, goal, fps, _tune_ctx(appid, goal, data))).get("gfx") or t.get("watts")):
                continue
            parts = _graphics_parts(appid, data.get("capture"), data)
            c = candidates.lighter_set(goal, g, parts.pop("sets"), **parts) if parts else None
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Graphics to start with for {appid}: {e}")
            continue
        if not c or not _files_there(appid, data["presets"][g]):
            continue
        other = data["presets"][g]
        entries = {f["key"]: f for f in [*(pr.get("files") or []), *(other.get("files") or [])]}
        files = [{**entries[k], "value": v} for k, v in c["values"].items()]
        # each one said as what's written: the lighter one's words, the priority's own, or the value that stays as the file has it
        settings = dict(other.get("settings") or {})
        for f in files:
            lab = f.get("setting") or f.get("label") or f["key"]
            src = next((x for x in (other, pr) if any(y["key"] == f["key"] and _same_value(y["value"], f["value"]) for y in x.get("files") or [])), None)
            settings[lab] = ((src or {}).get("settings") or {}).get(lab) or _value_text(f, f["value"])
        there = refs.get(g) or {}
        why = "adapted" if not c["whole"] or _load_overrides(appid).get(goal) else "fg" if evidence.generated({"ctx0": {"fg": _fg_now(appid, data)}}) \
            else None if there.get("measured") and there["fps"] == fps else "unmeasured"
        pr.update(files=files, settings=settings, like=g, like_why=why, **{k: other[k] for k in ("resolution", "upscaling", "summary") if k in other})
        if g in refs:
            dev = device.detect()
            first = firstguess.watts(dev, _goal_fps(g), dev["tdp_defaults"].get(g), refs[g], fps)
            pr["tdp_w"] = first.pop("watts")
            pr["tdp_first"] = first if not why else {**first, "sure": "estimate", "why": "adapted"}


def _graphics_start(appid: int, goal: str, fps: int | None = None) -> dict | None:
    """Every candidate for an FPS target and how each would be drawn (docs/design/b05/GRAPHICS.md): to look at, nothing writes from
    here. None: its settings can't be read."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    raw, fps = _read_profile_file(appid), int(fps or _game_fps(appid, goal))
    data = _load_profile(appid) or {}
    spec = data.get("capture")
    base = {**data, "presets": {g: pr for g, pr in (data.get("presets") or {}).items()}}
    if (base["presets"].get(goal) or {}).get("like"):  # already started from another: its own, as the profile has it
        base["presets"][goal] = ((raw or {}).get("presets") or {}).get(goal) or {}
    parts = _graphics_parts(appid, spec, base)
    if not parts:
        return None
    names, options = parts["names"], parts["texts"]
    made = candidates.build(goal, **parts)
    for c in made:  # what the player or learning changed isn't the reference's any more
        g = c["id"].removeprefix("lighter:") if ":" in c["id"] else goal
        said = {f["key"]: f["value"] for f in (((raw or {}).get("presets") or {}).get(g) or {}).get("files") or []}
        c["whole"] = c["whole"] and set(said) == set(parts["sets"].get(g) or {}) and all(_same_value(said[k], v) for k, v in parts["sets"][g].items())

    def text(k, v):
        return {optimal._norm(o): t for o, t in (options.get(k) or {}).items()}.get(optimal._norm(v))
    for c in made:
        try:
            size = _size_set(appid, spec, [{"key": k, "value": v} for k, v in c["values"].items()])
        except Exception:  # noqa: BLE001
            size = None
        c["drawn"] = rendering.describe([{"key": k, "name": names[k], "value": v, "text": text(k, v)} for k, v in {**parts["now"], **c["values"]}.items()], size)
    refs = _here_refs({g: _reference(raw, g) for g in optimal.GOALS})
    return {"goal": goal, "fps": fps, "made": made, "start": candidates.choose(goal, fps, refs, made, _graphics_used(appid, goal, fps), _fg_now(appid, data))}


def _accepted_for(appid: int) -> dict:
    """What a limit is accepted for: the game's priority and FPS target now. One never chosen is None: what's assumed
    meanwhile goes by whether it's plugged in, and that changing isn't the player changing their mind."""
    last = _get_last(appid) or {}
    goal = last.get("goal_key") or last.get("preset")
    return {"goal": goal, "target": _game_fps(appid, goal) if goal else last.get("fps_target")}


INTENT_S = 60  # how long a write of Power Control's limit may be under way


def _same_limit(left, look: dict) -> bool:
    """A limit noted ({"watts", "fps"}: fps, an Auto-TDP's target) is the one that's there. An Auto-TDP moves its watts by itself, so
    it goes by its target: one that isn't known is nobody's proof, nor is a fixed one with no watts."""
    def number(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and x > 0
    if not isinstance(left, dict):
        return False
    if look.get("auto"):
        return number(left.get("fps")) and number(look.get("fps")) and left["fps"] == look["fps"]
    return left.get("fps") is None and number(left.get("watts")) and number(look.get("current")) and left["watts"] == look["current"]


def _panel_limit(appid: int, look: dict | None) -> dict | None:
    """Power Control's own limit for a game as power() takes it, and whose it is: SweetSpot's only while it's still what SweetSpot
    left there and read back (panel_left): the same kind, at the same watts or the same known target. Any other, one from before
    that was noted, or one that can't be told, is the player's."""
    if not look or not look.get("own"):
        return None
    auto, fps = bool(look.get("auto")), look.get("fps") if look.get("auto") else None
    if "by" in look:  # as it was when it was looked at: what SweetSpot has left there since says nothing of what was there then
        return {"watts": look.get("current"), "auto": auto, "fps": fps, "by": look["by"]}
    return {"watts": look.get("current"), "auto": auto, "fps": fps,
            "by": "sweetspot" if _same_limit((_get_last(appid) or {}).get("panel_left"), look) else None}


def _pending_tdp(appid: int) -> dict | None:
    """What waits for Power Control for a game. Not to be read: nothing that's known."""
    try:
        e = json.loads(PDC_PENDING.read_text()).get(str(appid))
        return e if isinstance(e, dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def _power_part(appid: int, goal: str, backend: str | None = None, pobs: dict | None = None, profile: dict | None = None,
                live: dict | None = None, proven: bool = False) -> dict:
    """The proposal for the power limit (advisor/recommendation.py), from what each source says now. pobs: the panel's last look,
    while it holds; live: one taken right now ({"own", "current", "auto", "fps"})."""
    goal = optimal.GOAL_OF_PRESET.get(goal, goal)
    last = _get_last(appid) or {}
    profile = profile if profile is not None else _load_profile(appid) or {}
    pr = (profile.get("presets") or {}).get(goal) or {}
    try:
        lab = (json.loads(LAB_FILE.read_text()).get(str(appid)) or {}).get(goal)
    except (OSError, ValueError, AttributeError):
        lab = None
    tune = {"watts": pr.get("tdp_w"), "inherited": pr.get("tdp_estimate")} if pr.get("tdp_tuned") else None
    limit, auto, seen, suggest = None, False, True, None
    if _panel_active():
        if live is None:
            pobs = pobs if pobs is not None else _obs_valid(last.get("obs") or {}, backend, _obs_ctx(last)).get("power") or {}
        look = live if live is not None else pobs
        seen = "own" in look
        was = (last.get("obs") or {}).get("power") or {}
        if not seen and was.get("backend") == "panel" and was.get("own") and _panel_limit(appid, was)["by"] is None:
            look, seen = was, True  # not looked at since it was last closed, and it was the player's: it goes on being so till seen otherwise
        limit, auto, suggest = _panel_limit(appid, look), bool(look.get("auto")), (look or {}).get("suggest")
    else:
        st, saved = last.get("steam") or {}, _native_get().get(str(appid))
        if (last.get("steam_player") or {}).get("watts") and st.get("watts"):
            limit = {"watts": st["watts"], "by": "player"}  # moved on Steam's own slider
        elif last.get("player_watts") and backend != "helper":
            limit = {"watts": last["player_watts"], "by": "player"}  # the same, where SweetSpot had no watts of its own
        elif w := _steam_or_saved(appid, backend or ("steamos-manager" if "steam" in last or "steam_pending" in last else "helper")):
            limit = {"watts": w, "by": "sweetspot"}  # (SweetSpot only knows of the ones it asked for)
    first, why, fps = pr.get("tdp_profile", pr.get("tdp_w")), pr.get("tdp_first") or {}, _game_fps(appid, goal)
    span, lab, known = _span(), lab if isinstance(lab, dict) else {}, device.detect()["known"]
    # what an earlier version left, or left waiting, for this same priority and target: updating doesn't undo it, whatever it came from
    raw = None if known or tune else _tune_get(appid, goal, None, _tune_ctx(appid, goal, profile), raw=True).get("watts")
    for old in dict.fromkeys((pr.get("tdp_before"), None if known or lab.get("target") != fps or lab.get("device") not in (None, "", device.detect()["id"]) else lab.get("best"), raw)):
        # (a profile the plugin ships for this very console may say less than the least it's asked for otherwise)
        less = why.get("why") == "ref_low" and old == why["at"]["watts"]
        if not old or old == pr.get("tdp_profile", pr.get("tdp_w")) or not (less or recommendation.within(old, span)):
            continue
        here, mark = {"goal": goal, "target": fps}, (last.get("watts_for") or {}).get(str(old))

        def same(note):
            return not note or all(note.get(k) in (None, v) for k, v in here.items())
        order, note = _pending_tdp(appid) or {}, (last.get("limits_for") or {}).get("watts")
        left = (limit or {}).get("by") == "sweetspot" and not limit.get("auto") and limit["watts"] == old
        waits = (last.get("steam_pending") or {}).get("watts") == old
        # (one asked for since then isn't an earlier version's, though it's the same number, unless it was this very one again)
        if (not mark or mark.get("kept") and same(mark)) \
                and ((left or waits) and same(note) or order.get("watts") == old and same(order.get("for"))):
            first, why = old, {**why, "sure": "estimate", "why": "kept", "elsewhere": why.get("why") == "other_device"}
            break
    if tune and not recommendation.within(tune["watts"], span):
        tune["played"] = _played_span(appid)
    return recommendation.power(fps, first, tune, lab, limit, suggest, proven, auto, seen, why, span, nameless=known, device=device.detect()["id"])


def _proposed_watts(appid: int, goal: str, live: dict | None = None) -> int | float | None:
    """The watts proposed for a goal as it would be played now; None: none, or the limit is the player's."""
    try:
        p = _power_part(appid, goal, live=live) if goal in PRESETS else {}
        return None if p.get("blocked") else p.get("value")
    except Exception as e:  # noqa: BLE001
        decky.logger.error(f"Watts for {appid}: {e}")
        return None


def _accepted_watts(appid: int) -> dict:
    """_accepted_for, and the watts proposed then: docked, unplugged, after another session or with a limit of the player's since,
    they may be others, and then what waits isn't today's proposal."""
    a = _accepted_for(appid)
    return {**a, "w": _proposed_watts(appid, a["goal"])}


def _queue_id(last: dict | None):
    """The very request that waits for the close (two for the same priority are two). One from an earlier version: its
    priority."""
    last = last or {}
    return last.get("gfx_req") or last.get("gfx_pending")


def _waiting(appid: int):
    """The request that waits, None if there's none (nor a record). Raises OSError or ValueError when it can't be told: that isn't the same as none."""
    try:
        last = json.loads(_last_file(appid).read_text())
    except FileNotFoundError:
        return None
    if not isinstance(last, dict):
        raise ValueError("not a record")
    return _queue_id(last) if last.get("gfx_pending") else None


def _another_waits(appid: int) -> bool:
    """One waits that isn't the one there was as this was asked for (_REPLACES). It may have been queued since, or be an older one: it couldn't be
    read then, or it's been put back by undoing what was cut short. Left there under what's written, an older one would be written over it later;
    taken off, a newer one would be lost. (A damaged record has none to be written later: it's set aside as the new one's made.)"""
    try:
        return _waiting(appid) not in (None, _REPLACES.get())
    except ValueError:
        return False
    except OSError:
        return True


def _take_off(appid: int, pr: dict, lapsed) -> dict:
    """The request that was waiting as this was asked for goes, and nothing else: the game's files are already as pr has them, and no copy's made nor
    file written. Once nobody else is changing them (nor halfway through it: it could be undone) it's all looked at again, and with the records' lock held
    what was accepted, the files and which request it is. Anything else by then: it's left as it is, and it's said. lapsed: _apply_graphics'."""
    def no(code: str, why: str) -> dict:
        return {"ok": False, "code": code, "rolled_back": True, "error": tr(why)}

    def there() -> dict:
        return {p: p.read_bytes() for p in {_expand(f["file"], appid) for f in pr.get("files") or []}}

    def off(last):
        if last.get("gfx_pending") and _queue_id(last) != _REPLACES.get():
            return False
        if last.get("gfx_pending"):
            last.update({**NO_QUEUE, "gfx_waits": None})
        return True
    folder = _journal(appid).parent
    try:
        with filesafe.turn(folder, stop=lambda: _wait_is_over(appid)) if folder.is_dir() else contextlib.nullcontext():
            if _journal(appid).exists():
                return no("busy", "err.write.busy")  # (somebody's write was cut short since this one looked: the files may go back)
            was = there()
            if not was:
                return {"ok": False, "rolled_back": True, "error": tr("err.presetNoFiles")}
            if any(r["changed"] for r in _diff_rows(appid, pr)):
                return no("proposal_changed", "err.proposalChanged")  # (what's on screen isn't what there is)
            if _game_running(appid):
                return no("running", "err.closeGameToApply")
            if (gone := lapsed()):
                return gone
            with _last_turn():  # (other processes' too; and not _LAST_LOCK by itself: it'd be held as their turn is waited for, and the event loop with it)
                if (gone := lapsed(True)):
                    return gone
                if there() != was:
                    return no("proposal_changed", "err.proposalChanged")
                if not _change_last(appid, off, _operated_for(appid)):
                    return no("busy", "err.write.busy")
    except FileNotFoundError:
        return no("proposal_changed", "err.proposalChanged")
    except (filesafe.Failed, OSError) as e:
        decky.logger.error(f"What waits for {appid} stays: {e}")
        return no("busy", "err.write.busy")
    return {"ok": True}


NO_QUEUE = {"gfx_pending": None, "gfx_want": None, "gfx_for": None, "gfx_req": None}


def _queue_end(appid: int, qid, whose: str | None = None) -> bool:
    """That request is over; one queued since stays. → whether it was still the one waiting. whose: the game it was queued for, from before it was read (an old one has no number of its own: both games of a shortcut may have the same)."""
    if (now := _get_last(appid)) is not None and (not now.get("gfx_pending") or _queue_id(now) != qid):
        return False  # (as it's applied it's taken off in the same step)

    def end(data):
        if not data.get("gfx_pending") or _queue_id(data) != qid:
            return False
        data.update(NO_QUEUE)
        return True
    return bool(_change_last(appid, end, whose))


def _moved_on(appid: int, asked: dict | None) -> bool:
    """The player chose another priority or FPS target after pressing, before this part's turn came."""
    now = _accepted_for(appid)
    return bool(asked) and (asked.get("goal") != now["goal"] or asked.get("target") not in (None, now["target"])
                            or "w" in asked and asked["w"] != _proposed_watts(appid, asked.get("goal")))


def _obsolete(appid: int, asked: dict | None, live: dict | None = None) -> bool:
    """A change still to be written was accepted for another priority or FPS target than the game's now: not what the
    player wants any more, unless they go back to it before it's written. Without a note (an earlier version's): no."""
    return bool(asked) and ({k: asked.get(k) for k in ("goal", "target")} != _accepted_for(appid)
                            or "w" in asked and asked["w"] != _proposed_watts(appid, asked.get("goal"), live))


def _limit_obsolete(appid: int, part: str, asked: dict | None, value, fps=None, live: dict | None = None) -> bool:
    """A limit still to be written was accepted for something else, and it isn't what would be asked today either: two
    priorities may share their FPS or their watts, and then there's nothing to accept again. Power over a limit that's the player's
    now never is. fps: an Auto-TDP's target. live: Power Control's limit, if it's just been read."""
    if not value:
        return False
    goal = _game_goal(appid)
    if part == "watts" and (asked or {}).get("over"):  # the player's Auto-TDP, moved by them: its target is what they asked for
        return fps is None or int(fps) != _game_fps(appid, goal)  # (the game's, whatever the priority)
    if part == "watts" and _power_part(appid, goal, live=live).get("blocked") == "player_limit":
        return True
    if not _obsolete(appid, asked, live):
        return False
    target = _game_fps(appid, goal)
    if part == "fps":
        return int(value) != target
    return value != _proposed_watts(appid, goal, live) or fps is not None and int(fps) != target


def _undecided(appid: int, asked: dict | None, value, fps=None, live: dict | None = None) -> bool:
    """A power limit that waits isn't what's recommended here, but the screen or the charger can't be read, so "here" isn't
    known: neither written nor forgotten until it is. (Another priority or FPS target is the player's word, known all along.)"""
    return bool(value) and "w" in (asked or {}) and not _context_known() and _limit_obsolete(appid, "watts", asked, value, fps, live) \
        and _power_part(appid, _game_goal(appid), live=live).get("blocked") != "player_limit" \
        and not _obsolete(appid, {k: v for k, v in asked.items() if k != "w"})


def _files_there(appid: int, pr: dict) -> bool:
    """Every file a goal writes exists (or the game lets SweetSpot create it) and is this install's: what
    apply_graphics checks first."""
    for c in {(c["file"], bool(c.get("create"))): c for c in pr.get("files") or []}.values():
        try:
            path = _expand(c["file"], appid)
            if (not c.get("create") and not path.exists()) or not _target_ok(appid, path):
                return False
        except Exception:
            return False
    return True


def _game_goal(appid: int) -> str:
    last = _get_last(appid) or {}
    return last.get("goal_key") or last.get("preset") or ("bateria" if _situation() == "bateria" else "calidad")


PROBE_TTL_S = 120  # how long a slow look (Ludusavi's locations, the learning plan) is reused
_PROBES: dict = {}


def _probe(appid: int, name: str, profile: dict, fn):
    """A slow fact about the game's settings, reused while nothing it depends on changed: the profile's capture and
    presets, the number of closes without a file, whose a shortcut's data are (_held), and at most PROBE_TTL_S. The panel, the game list, the library label
    and the launch notice then see the same facts, without the list searching every game each time."""
    spec = (profile or {}).get("capture")
    try:
        there = _expand(spec["file"], appid).exists() if spec else None
    except Exception:
        there = None
    key = (_held(appid), _closes(appid), there, json.dumps([spec, sorted((profile or {}).get("presets") or {})],
                                             sort_keys=True, default=str))
    now = time.monotonic()
    hit = _PROBES.get((appid, name))
    if hit and hit[0] == key and now - hit[1] < PROBE_TTL_S:
        return hit[2]
    v = fn()
    _PROBES[(appid, name)] = (key, now, v)  # (under whose it was as it began: another game's by now, it isn't used)
    return v


def _probes_drop(appid: int):
    """Look again now ("Check again", a forced reload): nothing reused for this game."""
    for k in [k for k in _PROBES if k[0] == int(appid)]:
        _PROBES.pop(k, None)


def _obs_stale(appid: int, whose: str | None = None):
    """Something the panel's power observation described may have changed (Panel de Control's limit, the learned
    watts): the next evaluation doesn't compare with it until the panel looks again."""
    _change_last(appid, lambda last: last.update(obs_epoch=int(last.get("obs_epoch") or 0) + 1), whose)


def _setting_path(fmt: str | None, key: str) -> str:
    """A setting's key as "Section/Name", to be read by its words ([FrameGeneration] Enabled=true)."""
    if fmt == "json":
        return key.replace(".", "/")
    n = "/".join(re.split(r"[/@|]", key.replace("[id=", "/").replace("]", "")))
    return n.removesuffix("/value").removesuffix("/dynamicValue") if fmt == "xml_attr" else n


_FG_SEEN: dict = {}  # {path: (its date and size, format, [(key, name, value)] that may say something of it)}


def _fg_now(appid: int, profile: dict | None = None) -> str | None:
    """Frame generation as the game's settings file has it now (rendering.frames), looked for in all of it, once for each time it's
    written. None: no hint of any. A file that's there and can't be read: "ambiguous", there's no telling what it says."""
    profile = profile if profile is not None else _load_profile(appid) or {}
    spec = profile.get("capture")
    if not spec or spec.get("format") not in GETTERS:
        return None
    fmt = spec["format"]
    menu = _menus(profile)
    try:
        path = _expand(spec["file"], appid)
        st = path.stat()
    except Exception:  # noqa: BLE001  (not there, or where it is isn't known)
        return None
    seen, at = _FG_SEEN.get(str(path)), (st.st_mtime_ns, st.st_size, fmt, tuple(spec.get("keys") or ()) if fmt == "reg" else None, tuple(sorted(menu)))
    if not seen or seen[0] != at:
        try:
            text = _own_text(appid, spec["file"])
            if text is None:
                return None  # just gone
        except OSError as e:
            decky.logger.info(f"Frame generation of {appid}: {e}")
            return "ambiguous"
        try:
            every = [(k, GETTERS[fmt](text, k)) for k in spec.get("keys") or []] if fmt == "reg" else discovery.every_pair(fmt, text)
        except Exception as e:  # noqa: BLE001  (not in the shape it should be: only what it names is known)
            decky.logger.info(f"Frame generation of {appid}: {e}")
            every = [(w, "?") for w in dict.fromkeys(re.findall(r"[A-Za-z_][\w.]{1,80}", text)) if rendering.generates(rendering.words(w))]
        named = [(k, _setting_path(fmt, k), v) for k, v in every if v is not None]
        # what an option's text says is the profile's: any setting it has a menu for is kept, the rest only if it names it
        seen = _FG_SEEN[str(path)] = (at, [x for x in named if rendering.hint(x[1], x[2]) or x[0] in menu])
    if not seen[1]:
        return None
    found = rendering.frames([{"key": k, "name": n, "value": v,
                               "text": {optimal._norm(o): x for o, x in (menu.get(k) or {}).items()}.get(optimal._norm(v))} for k, n, v in seen[1]])
    return found["state"] if found else None


def _gfx_now(appid: int, goal: str) -> dict:
    """The game's graphics as a session sees them: "confirmed" (SweetSpot reads the settings it can write: their
    values' fingerprint, and whether they are the goal's), "opaque" (a settings file it can't interpret: the file's
    fingerprint, for the trace only), or "unknown"."""
    import hashlib
    profile = _load_profile(appid) or {}
    spec = profile.get("capture")
    pr = (profile.get("presets") or {}).get(goal) or {}
    if spec and pr.get("files") and _files_there(appid, pr):
        game_sets = set((_get_last(appid) or {}).get("game_sets") or [])
        texts, vals, ok = {}, [], True
        for f in pr["files"]:
            if _gkey(f) in game_sets:
                continue  # the game rewrites it itself: not something that tells the settings changed
            path = _expand(f["file"], appid)
            if path not in texts:
                try:
                    texts[path] = _own_text(appid, f["file"])
                except OSError:
                    texts[path] = None
            try:
                v = GETTERS[f["format"]](texts[path], f["key"]) if texts[path] is not None else None
            except Exception:
                v = None
            if v is None:
                ok = False  # a value SweetSpot can't read: the graphics aren't known
                break
            vals.append([str(f["file"]), str(f["key"]), str(v),
                         _same_value(v, f.get("value")) if "value" in f else True])
        if ok and vals:
            raw = json.dumps(sorted(v[:3] for v in vals))
            return {"state": "confirmed", "print": hashlib.sha256(raw.encode()).hexdigest()[:16],
                    # a preset captured from the game's own menu is never "the goal's values" (as _optimized_preset)
                    "at_goal": all(v[3] for v in vals) and not pr.get("captured_at")}
        return {"state": "unknown"}
    if spec:
        try:
            text = _own_text(appid, spec["file"], raw=True)
            if text is not None:
                return {"state": "opaque", "print": hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]}
        except Exception:
            pass
    return {"state": "unknown"}


def _said_twice(presets: dict) -> dict:
    """{Unreal's quality group: [its second place]}, when their label says which is whose: only one of each has it, in one file."""
    by: dict = {}
    for f in (f for p in presets.values() for f in (p or {}).get("files") or []):
        side = 1 if "CustomScalabilityGroupSettings" in f["key"] else 0 if "/sg." in f["key"] else None
        if side is not None and str(f.get("label") or "").strip():
            by.setdefault((f["file"], f["label"]), (set(), set()))[side].add(f["key"])
    return {next(iter(a)): list(b) for a, b in by.values() if len(a) == len(b) == 1}


def _whole_now(appid: int, goal: str) -> dict | None:
    """Every setting of the game's that matters to the image or its cost, whoever wrote it (identity.graphics): next to _gfx_now's print, which only knows
    of what the priority writes. None: no settings file known. Read only; never in the event loop: a registry takes a while."""
    profile = _load_profile(appid) or {}
    spec = profile.get("capture")
    if not spec or spec.get("format") not in GETTERS:
        return None
    presets = profile.get("presets") or {}
    entries = [f for f in (presets.get(goal) or {}).get("files") or [] if f.get("format") in GETTERS]
    files = list(dict.fromkeys([(spec["file"], spec["format"]), *((f["file"], f["format"]) for f in entries)]))
    places, texts, regs = {f: _expand(f, appid) for f, _ in files}, {}, {}
    for f, fmt in files:
        try:
            big = places[f].stat().st_size > discovery.MAX_SIZE * (8 if fmt == "reg" else 1)
            texts[places[f]] = None if big else _own_text(appid, f, raw=True)
        except OSError:
            texts[places[f]] = None

    def reg(text, key):  # (as discovery.get_reg, the whole registry looked through only once)
        if text not in regs:
            regs[text] = discovery.reg_sections(text)
        sec, _, name = key.partition("|")
        return regs[text].get(sec, {}).get(name)
    io = {f: (reg if f == "reg" else g, SETTERS.get(f)) for f, g in GETTERS.items()}

    def every(fmt, text):
        return [(k, v) for k in spec.get("keys") or [] if (v := reg(text, k)) is not None] if fmt == "reg" else discovery.every_pair(fmt, text)
    return prints.whole({"entries": entries, "files": files, "places": places, "texts": texts, "game_sets": (_get_last(appid) or {}).get("game_sets") or [],
                         "mine": {_gkey(f) for p in presets.values() for f in (p or {}).get("files") or []}, "mirrors": _said_twice(presets)}, io, every, _setting_path)


OPENED_S = 30  # a game found with a process older than this was open before anybody looked (the watcher looks every 5 s)


def _launch_of(start: int | None) -> str | None:
    """Which launch it is, by its oldest process (_running_appids' starts). None: it can't be told."""
    return identity.launch_of(filesafe._owner()["boot"], start)


def _up_for(start: int | None) -> float | None:
    """The seconds since a process started, suspended or not."""
    return None if start is None else time.clock_gettime(time.CLOCK_BOOTTIME) - start / os.sysconf("SC_CLK_TCK")


def _open_sessions() -> dict | None:
    """What's noted of the sessions that are open. None: it's there and it can't be read."""
    try:
        d = json.loads(OPEN_SESSIONS.read_text())
        return d if isinstance(d, dict) else None
    except FileNotFoundError:
        return {}
    except Exception:  # noqa: BLE001  (whatever's wrong with it, it isn't worth a session)
        return None


def _mark_there() -> str | None:
    """This installation's mark, if there's one: only looked at, never made."""
    try:
        mark = INSTALL_MARK.read_bytes().decode("ascii", "replace").strip()
    except FileNotFoundError:
        return None
    return mark if identity.is_mark(mark) else None


def _install_mark() -> str | None:
    """This installation's mark, made the first time it's needed. None: it can't be read or kept, and nothing's claimed. A damaged one is replaced (it's random:
    nothing of the player's), and what was sealed with it is no longer told to be this one's. Made or put right by one at a time (a backend, or a thread of
    it), that looks again first: a good one is never replaced."""
    import fcntl

    read = _mark_there
    if mark := read():
        return mark
    INSTALL_MARK.parent.mkdir(parents=True, exist_ok=True)
    with open(INSTALL_MARK.with_name(INSTALL_MARK.name + ".lock"), "a") as turn:  # (let go by itself if the plugin stops)
        fcntl.flock(turn, fcntl.LOCK_EX)
        if mark := read():
            return mark
        for _ in range(5):
            tmp = INSTALL_MARK.with_name(f"{INSTALL_MARK.name}.{secrets.token_hex(4)}.tmp")
            try:
                fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            except FileExistsError:
                continue  # somebody's: neither written, used nor removed
            try:
                os.write(fd, identity.new_mark().encode())
                os.fsync(fd)
                os.replace(tmp, INSTALL_MARK)
            except BaseException:
                with contextlib.suppress(OSError):
                    if os.path.samestat(os.fstat(fd), os.lstat(tmp)):  # the one made here (still open: its inode is no other's), and none by its name
                        tmp.unlink()
                raise
            finally:
                os.close(fd)
            return read()
    return None


OPEN_WAIT = 2  # seconds an opening waits for whoever's noting another
CLOSE_WAIT = 0.1  # and a close, that's on the event loop: its note may stay, and says nothing of another launch


def _open_session(appid: int, start: int | None, late: bool, ses: dict | None = None) -> dict:
    """A session's identity as it opens, noted so that a reload with the game open knows it's still that one; and with it, as marks (_offer_print), what was recommended then.
    ses: the session. One that was already open (its "late"), or that's the one noted (opened again by whoever failed half way, or by another backend), is given as its "tune0" the marks noted by whoever saw it open,
    or None if there are none to go by: never what there is now."""
    with contextlib.ExitStack() as held:
        mine = True
        try:
            OPEN_SESSIONS.parent.mkdir(parents=True, exist_ok=True)
            held.enter_context(filesafe.turn(OPEN_SESSIONS.parent, wait=OPEN_WAIT))
        except (OSError, filesafe.Failed) as e:
            mine = False  # not written without its turn, over what another one may be noting
            decky.logger.error(f"Open sessions, not noted: {e}")
        kept = _open_sessions()
        was = {} if kept is None else kept.get(str(appid))
        i = identity.opened(_launch_of(start), was, late)
        ses, offer = {} if ses is None else ses, None
        whose, again = [i["sid"], ses.get("who")], i["doubt"] == "resumed"
        if again:
            offer = was.get("offer") if _is_offer_print(was.get("offer")) else None  # (the first one's, reload after reload)
        elif not ses.get("late") and isinstance(ses.get("tune0"), dict):
            offer = _offer_print(whose, ses["tune0"])
        if again or ses.get("late"):
            ses["tune0"] = (whose, offer) if offer else None
        if mine:
            _note_open({**(kept or {}), str(appid): {**{k: i[k] for k in ("sid", "launch", "part")}, **({"offer": offer} if offer else {})}})
    if device.detect()["id"] == identity.UNKNOWN:
        try:
            if mark := _install_mark():
                i["install"] = identity.sealed(mark, i["sid"])
        except OSError as e:
            decky.logger.error(f"This installation's mark: {type(e).__name__}")
    return i


def _session_closed(appid: int, ses: dict):
    """It isn't open any more. Another backend's note (a newer one, after a reload) is left."""
    i = ses.get("id") or {}
    try:
        with filesafe.turn(OPEN_SESSIONS.parent, wait=CLOSE_WAIT):  # (from the look to the write: a newer one's isn't lost in between)
            kept = _open_sessions()
            mine = (kept or {}).get(str(appid))
            if isinstance(mine, dict) and (mine.get("sid"), mine.get("part")) == (i.get("sid"), i.get("part")):
                _note_open({k: v for k, v in kept.items() if k != str(appid)})
    except FileNotFoundError:
        pass  # nothing was ever noted
    except (OSError, filesafe.Failed) as e:
        decky.logger.error(f"Open sessions, {appid} left as open: {e}")


def _note_open(d: dict):
    try:
        OPEN_SESSIONS.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(OPEN_SESSIONS, json.dumps(d))
    except OSError as e:  # (after a reload its start will be said to be unseen)
        decky.logger.error(f"Open sessions: {e}")


def _helper_waits(last: dict, saved) -> bool:
    """A limit saved that SweetSpot's helper hasn't written yet. Written as something else because the console didn't take
    it whole (25 of 30 W, unplugged), it isn't waiting: what's in force is what was written."""
    done = last["native_asked"] if "native_asked" in last else last.get("native_written")
    return bool(saved) and done != int(saved)


def _power_now(appid: int, backend: str | None) -> dict:
    """Who sets the game's power limit and its effective value: Panel de Control (as the panel last saw it, with its
    Auto-TDP), Steam's profile (as Steam confirmed it), SweetSpot's helper (as written), or nobody. A value still
    waiting is pending, never the effective one."""
    last = _get_last(appid) or {}
    if _panel_active():
        # only an observation still valid (U1's contract: same goal, FPS target and epoch, Panel de Control on);
        # an old one says nothing about the limit or Auto-TDP now
        goal = _game_goal(appid)
        pw = (_obs_valid(last.get("obs") or {}, backend, _obs_ctx(last)).get("power") or {})
        if pw.get("backend") != "panel" or pw.get("current") is None:
            return {"source": "panel", "limit": None, "auto": None, "pending": False}
        return {"source": "panel", "limit": pw.get("current"), "auto": pw.get("auto"), "pending": False}
    if backend == "steamos-manager":
        pend, st = last.get("steam_pending") or {}, last.get("steam") or {}
        if "watts" in pend:
            return {"source": "steam", "limit": None, "pending": True}
        return {"source": "steam", "limit": (st.get("watts") or None) if "watts" in st else None, "pending": False}
    if backend == "helper":
        saved = _native_get().get(str(appid))
        written = last.get("native_written")
        if _helper_waits(last, saved):
            return {"source": "helper", "limit": None, "pending": True}
        return {"source": "helper", "limit": written if saved else None, "pending": False}
    return {"source": "none", "limit": None, "pending": False}


def _way_now(appid: int, goal: str, fps: int, power: dict, fg) -> list | None:
    """How it'd be played as it's set up right now (evidence.same_config), with that power. None: part of it isn't known."""
    return evidence.same_config({"build": _buildid(appid), "ctx0": {"watts_on": 0,  # (only looked at when it has no limit of its own)
        "goal": goal, "target": fps, "fps_limit": _fps_limit_now(appid), "power": power,
        "gfx": _gfx_now(appid, goal), "where": _where_now(appid), "plugged": _here()["plugged"],
        "version": _version_now(appid), "fg": fg}})


def _limits_told(appid: int, goal: str, fps: int, backend: str | None, rows: list) -> dict | None:
    """What Measure says of the power limits played as the game is set up now (powersearch.told). Only looked at: nothing is kept, proposed nor
    applied. None: it couldn't be worked out."""
    try:
        with _one_look():
            now = _power_now(appid, backend)
            last = _get_last(appid) or {}
            # the player's, moved on Steam's slider or in the game's own profile, where SweetSpot had none (as _power_part tells it)
            now["manual"] = now["source"] == "steam" and bool((last.get("steam_player") or {}).get("watts") and (last.get("steam") or {}).get("watts") or last.get("player_watts"))
            # the watts are what's compared: how it's played now is known without them (Power Control's aren't, with the game closed)
            fg = _fg_now(appid)
            way = _way_now(appid, goal, fps, {"source": now["source"], "limit": 1, "auto": False}, fg)
            span = _span()  # looked at once: the step told by is the range's own, 1 W up to 15 W. What learning goes by is another matter (_tdp_step)
            step = None if span is None else 1 if span[1] <= 15 else 2
            out = powersearch.told([x for r in rows if (x := evidence.legible(r)) is not None], now, way, span, step, _mark_there())
            if way is None:  # why, when it's known how it is and it's that that can't be compared
                out["state"] = "generated" if evidence.generated({"ctx0": {"fg": fg}}) else "fps_pending" if _fps_limit_now(appid)["source"] == "pending" else out["state"]
            return out
    except Exception as e:  # noqa: BLE001  (the rest of Measure is shown all the same)
        decky.logger.error(f"Power limits known {appid}: {type(e).__name__}")
        return None


_PROOFS_SEEN: dict = {}
_HISTORY_LOCK = threading.RLock()  # sessions.json and evidence.json: always the last one taken


def _sessions_all() -> dict:
    try:
        d = json.loads(SESSIONS.read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _proofs() -> dict:
    """evidence.json to be read. Not there yet, or not to be read: what the history alone says, nothing written."""
    def mark(f):
        try:
            st = f.stat()
            return [st.st_ino, st.st_mtime_ns, st.st_size]
        except OSError:
            return None
    seen = [mark(EVIDENCE), mark(SESSIONS)]
    if _PROOFS_SEEN.get("at") == seen:  # (the list of games asks for every one)
        return _PROOFS_SEEN["d"]
    try:
        d = json.loads(EVIDENCE.read_text())
    except (OSError, ValueError):
        d = None
    if not proofs.readable(d):
        d = proofs.empty() if isinstance(d, dict) and "_v" in d else proofs.rebuild(_sessions_all())
    _PROOFS_SEEN.update(at=seen, d=d)
    return d


class _Unfiled(tuple):
    """A closed session that waits to be filed: (app id, what's noted, whose it was). said: what _file_closed or _file_late said of this very one, None till then"""
    said: bool | None = None


_WAITING_LOCK = threading.Lock()  # one at a time with the closed sessions that wait (Plugin._file_waiting). Taken with no other
UNFILED = 30  # closed sessions kept in memory at most till they can be filed
_HISTORY_HELD = threading.local()  # .on: this thread has the history's turn


@contextlib.contextmanager
def _history_turn():
    """Whoever reads the history and the evidence to write them again, one at a time: threads and other processes of the plugin. It's what's learned's (_tune_turn), that a change of hands has as well: from the read to the write
    no row of another process is lost, nor does a shortcut's data change hands. Then the locks in _change_hands' order. Again by who has it: it goes on having it.
    The event loop doesn't wait for another process: OSError (EBUSY) at once. A thread does, TUNE_WAIT, though it has just been given up on: a session isn't worked out again. Nothing's been read nor written then."""
    if getattr(_HISTORY_HELD, "on", False):
        yield
        return
    try:
        asyncio.get_running_loop()
        wait = 0
    except RuntimeError:
        wait = TUNE_WAIT
    with contextlib.ExitStack() as held:
        try:
            held.enter_context(_tune_turn(wait))
        except filesafe.Failed as e:
            raise OSError(errno.EBUSY, f"another process is writing what's kept: {e}") from e
        held.enter_context(_INSTALLS_LOCK)
        held.enter_context(_HISTORY_LOCK)
        _HISTORY_HELD.on = True
        try:
            yield
        finally:
            _HISTORY_HELD.on = False


def _file_closed(appid: int, rec: dict, owner: str | None) -> bool:
    """A session that has just been closed, into the history. False: what's kept under its id is another game's by now, or that can't be told, and it isn't left there. owner: whose it was as the close was looked at (_standing);
    None: nobody looked. Raises OSError if it can't be written, EBUSY if it isn't its turn (_history_turn)."""
    with _history_turn():
        if owner is not None:
            try:
                same = not _changed_since(appid, owner) and _whose_record(appid, settled=True) == owner  # (the first one takes what it can't read for nothing noted)
            except OSError as e:  # (whatever can't be read on the way: it isn't known to be its own)
                decky.logger.error(f"Session {appid}: {e}")
                same = False
            if not same:
                decky.logger.info(f"Session {appid}: it's another game's by now, or that isn't known: it isn't kept")
                return False
        _file_session(appid, rec)
        return True


def _file_late(appid: int, rec: dict, owner: str) -> bool:
    """_file_closed, for one that has waited: it goes by whose what's kept under its id is, whatever the shortcut opens by now. Raises NotKnown if that can't be told, or it's halfway from one game to another."""
    with _history_turn():
        if _whose_record(appid, settled=True) != owner:
            decky.logger.info(f"Session {appid}: it's another game's by now: it isn't kept")
            return False
        _file_session(appid, rec)
        return True


def _file_session(appid: int, rec: dict):
    """A session goes into the history and, if it's proof of something, into evidence.json. Each file written whole or not at
    all; one that can't be read is never written over, and one failing doesn't take the other with it. In the history's turn: both are read in it, and the temporary files are this process's own."""
    with _history_turn():
        d = _to_change(SESSIONS)
        rows = d.get(str(appid))
        d[str(appid)] = [*(rows if isinstance(rows, list) else []), rec][-30:]
        _write_own(SESSIONS, json.dumps(d))
        try:
            e = _to_change(EVIDENCE)
            if "_v" in e and not proofs.readable(e):
                return  # a newer SweetSpot's: left as it is
            if not proofs.readable(e):  # the first time, or it was damaged: from the history, this session included
                # (a shortcut's data may have been brought back into it meanwhile: that stays)
                e = {**proofs.rebuild(d), **{k: v for k, v in e.items() if k.isdigit()}}
            proofs.add(e, appid, rec)
            _write_own(EVIDENCE, json.dumps(e))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
            decky.logger.error(f"Evidence of {appid}: {err}")


OBS_VALUES = ("current", "own", "auto", "fps", "suggest")  # what the panel saw of Power Control's limit: it recommends nothing


def _obs_valid(obs: dict, backend: str | None, ctx: dict) -> dict:
    """The panel's last power observation, while it still describes this console and this game's setup: dropped when
    Panel de Control was turned on or off or the console's power backend changed (then the backend's own reading is
    used); its values also once the limit may have been changed since (ctx: epoch), so an old one is never taken for today's."""
    pw = obs.get("power")
    if not isinstance(pw, dict) or "backend" not in pw:
        return {}
    seen = pw["backend"]
    now = "panel" if _panel_active() else backend
    if (seen == "panel") != (now == "panel") or (seen != "panel" and seen != now):
        return {}
    if pw.get("ctx") != ctx:
        pw = {k: v for k, v in pw.items() if k not in OBS_VALUES}
    return {"power": pw}


def _obs_ctx(last: dict) -> dict:
    return {"epoch": int(last.get("obs_epoch") or 0)}


def _fps_config(appid: int, last: dict, rec: int, running: bool) -> dict:
    """The game's FPS limit against the target, from what was requested and what Steam confirmed it holds (the
    player may have moved Steam's slider since). A request Steam hasn't written yet is waiting, never applied."""
    pend = last.get("steam_pending") or {}
    st = last.get("steam") or {}
    by_player = (last.get("steam_player") or {}).get("fps")
    out = {"recommended": rec, "current": None, "matches": False, "applied": False}
    if "fps" in st:
        out["current"] = st["fps"] or None
    if "fps" in pend:
        if (pend["fps"] or None) == rec:
            out["wait"] = "confirm" if running else "open"
        return out  # another value is waiting: what is recommended now still has to be requested
    if pend.get("off"):
        return out
    if "fps" in st:
        out["matches"] = out["current"] == rec
        out["applied"] = bool(out["matches"] and not by_player)
        return out
    if last.get("fps_cap") and "steam_pending" not in last:  # saved by an older version, not handed to Steam yet
        if int(last["fps_cap"]) == rec:
            out["wait"] = "confirm" if running else "open"
    return out  # no limit of SweetSpot's: the recommended one isn't set


def _power_config(appid: int, part: dict, b: str | None, running: bool) -> dict:
    """The power limit against what's proposed (part: _power_part). b: who sets it. A limit saved for the game's launch is
    waiting."""
    rec = part.get("value")
    if part.get("blocked") or rec is None:
        return {"no_recommendation": True}  # no watts known for this goal yet, or it's the player's: nothing to compare
    out = {"recommended": rec, **({"fps": part["fps"]} if part.get("auto") else {})}
    if b == "panel":
        try:
            allp = json.loads(PDC_PENDING.read_text())
            pend = allp.get(str(appid)) if isinstance(allp, dict) else None
        except (OSError, ValueError):
            pend = None
        if pend is not None and (not isinstance(pend, dict) or _limit_obsolete(appid, "watts", pend.get("for"), pend.get("watts"), pend.get("fps"))):
            pend = None
        if pend:
            if pend.get("watts") == rec and (pend.get("fps") or None) == part.get("fps"):
                if not (running and pend.get("tried")):  # tried in this session and not in force: it can be asked for again
                    out["wait"] = "open"  # Panel de Control saves it when the game starts
            return {**out, "matches": False, "applied": False}
        out["current"] = part.get("now")
        out["matches"] = None if part.get("differs") is None else not part["differs"]
        out["applied"] = bool(out["matches"] and part.get("own"))
        return out
    saved = _native_get().get(str(appid))
    last = _get_last(appid) or {}
    pend = last.get("steam_pending") or {}
    wait = "confirm" if running else "open"
    if b == "steamos-manager" and "watts" in pend:
        if (pend["watts"] or None) == rec:
            out["wait"] = wait
        return {**out, "matches": False, "applied": False}
    if saved and ((b == "steamos-manager" and "watts" not in (last.get("steam") or {}))
                  or (b == "helper" and _helper_waits(last, saved))):
        # saved, not written yet: Steam's profile or the helper takes it when the game runs
        if int(saved) == int(rec):
            out["wait"] = wait
        return {**out, "current": None, "matches": False, "applied": False}
    cur = _steam_or_saved(appid, b)
    out["current"] = cur
    out["matches"] = cur is not None and cur == rec
    out["applied"] = bool(out["matches"] and saved and not (last.get("steam_player") or {}).get("watts"))
    return out


def _propose(appid: int, goal: str, backend: str | None = None, pobs: dict | None = None, profile: dict | None = None) -> dict:
    """The one proposal for a goal (plan block 04): what's shown, what Optimize writes and what's compared afterwards. "id" is what
    it would leave written and where it's for: another one, and it has to be looked at again."""
    with _one_look():
        profile = profile if profile is not None else _load_profile(appid) or {}
        fps = _game_fps(appid, goal)
        parts = {"power": _power_part(appid, goal, backend, pobs, profile), "graphics": {"value": _proposal(profile, goal)},
                 "fps_limit": {"value": fps}}
        ctx = [goal, fps, *_tune_ctx(appid, goal, profile), _version_now(appid)]
        return {"id": recommendation.fingerprint(ctx, parts), "ctx": ctx, "parts": parts}


def _game_eval(appid: int, backend: str | None, running: bool, light: bool = False, sessions_all: dict | None = None) -> dict:
    """_eval_here, by one single look at where it's being played."""
    with _one_look():
        return _eval_here(appid, backend, running, light, sessions_all)


def _eval_here(appid: int, backend: str | None, running: bool, light: bool, sessions_all: dict | None) -> dict:
    """The game's capabilities, configuration and state, from what the backend knows plus what the panel last
    observed (power, which only it sees with Panel de Control). The same for every surface: light is kept for the
    callers, and slow looks are reused through _probe instead."""
    appid = int(appid)
    last = _get_last(appid) or {}
    goal = _game_goal(appid)
    profile = _load_profile(appid) or {}
    tune = _tune_get(appid, goal, None, _tune_ctx(appid, goal, profile))
    obs = _obs_valid(last.get("obs") or {}, backend, _obs_ctx(last))
    spec = profile.get("capture")
    pr = (profile.get("presets") or {}).get(goal) or {}
    shortcut = appid >= STEAM_SHORTCUT_MIN

    # Graphics
    gf = {"found": bool(spec)}
    if spec:
        try:
            gf["file_exists"] = _expand(spec["file"], appid).exists()
        except Exception:
            gf["file_exists"] = None
        gf["writable"] = _writable(appid, profile, pr)
        if gf["file_exists"] and pr.get("files") and not _files_there(appid, pr):
            gf["file_exists"] = False  # the goal writes another file, not there yet
        gf["template"] = bool(spec.get("template") and not profile.get("adapter_verified") and not _seen_in_use(spec))
        gf["source"] = "profile" if profile.get("adapter_verified") else spec.get("method") or "discovered"
        if not gf["writable"]:
            # (part of what this priority writes is in a format this version doesn't know: no learning puts that right)
            gf["manual"] = goal in ((profile.get("unsupported") or {}).get("goals") or []) or _probe(appid, "manual", profile, lambda: _graphics_manual(appid, profile))
            if not gf["manual"]:
                def learnable():
                    try:
                        plan = _learn_plan(appid)
                        return bool(plan["ok"] and plan["words"])
                    except Exception:
                        return False
                gf["learnable"] = _probe(appid, "learnable", profile, learnable)
    else:
        if (no := profile.get("unsupported") or {}).get("file"):
            gf["file_exists"] = _expand(no["where"], appid).exists() if no.get("where") else None
        gf["gave_up"] = bool(no.get("file")) or _probe(appid, "gave_up", profile, lambda: _gfx_gave_up(appid, profile))

        def binary():
            try:
                files = _known_locations(appid)["files"]
                return bool(files) and all(f["format"] == "binario" for f in files)
            except Exception:
                return None
        gf["binary"] = bool(no.get("file")) or _probe(appid, "binary", profile, binary)
    g_cap = capabilities.graphics(gf)

    # Power: the panel's observation when it has one; otherwise what the backend alone can tell
    pobs = obs.get("power")
    if pobs is None:
        pobs = {"backend": "panel"} if _panel_active() else {"backend": backend, "writable": backend is not None}
    part = _power_part(appid, goal, backend, pobs, profile)
    if part["blocked"] == "player_limit":  # theirs in Steam, or one in Power Control that SweetSpot didn't leave there
        kept = pobs.get("backend") != "panel" and last.get("player_watts") and not (last.get("steam_player") or {}).get("watts")
        pobs = {**pobs, "owner": pobs.get("owner") or ("game" if pobs.get("backend") == "panel" else "profile" if kept else "player")}
    caps = {"graphics": g_cap, "power": capabilities.power(pobs, shortcut), "fps_limit": capabilities.fps_limit(shortcut),
            "measure": capabilities.measures(_measure_seen())}

    # Configuration at the game's goal
    cfg = {}
    if pr.get("files") and g_cap["status"] == "ready":
        rows = [r for r in _diff_rows(appid, pr) if not r.get("manual")]
        todo = sum(1 for r in rows if r.get("changed"))
        # (one that isn't what would be written any more waits for nothing: today's is to be accepted)
        queued = bool(running and last.get("gfx_pending") == goal and (_own_unread(profile) or last.get("gfx_want") in (None, _proposal(profile, goal)))
                      and not _obsolete(appid, last.get("gfx_for")))
        cfg["graphics"] = {"matches": (todo == 0) if rows else None, "todo": todo, "known": len(rows),
                           "no_recommendation": not rows,
                           "applied": last.get("preset") == goal and not todo,
                           **({"wait": "close"} if queued else {})}
    if caps["power"]["status"] in capabilities.CHANGEABLE:
        cfg["power"] = _power_config(appid, part, pobs.get("backend"), running)
    rec_fps = _game_fps(appid, goal)
    if not shortcut:
        cfg["fps_limit"] = _fps_config(appid, last, rec_fps, running)

    # Sessions measured at this goal and this FPS target, whole (not changed mid-game). The rest of the context
    # (graphics, power) is block 03's: until then they are called sessions at this goal and target, nothing more
    def whole_here(r) -> bool:
        try:
            return (_rec_goal(r) == goal and not r.get("mixed") and not (r.get("trial") or {}).get("id")
                    and "target" in r and _rec_target(r, goal) == rec_fps
                    and float(r.get("min") or 0) >= MIN_SESSION_S // 60)
        except (TypeError, ValueError, AttributeError):
            return False  # an unreadable row from an older version: not counted
    rows = (_sessions_all() if sessions_all is None else sessions_all).get(str(appid))
    here = [r for r in (rows if isinstance(rows, list) else []) if whole_here(r)]
    sessions = len(here)
    met, lacking, seen = _goal_met(appid, goal, rec_fps, backend, here, profile)
    op = _op_get(appid)
    st = capabilities.evaluate(caps, cfg, op=op, improve=bool(tune.get("new")),
                               verdict=met, lacking=lacking, estimate=None if met == "meets" else _estimated(tune),
                               sessions=sessions, target=None if shortcut else rec_fps)
    said = next((d["value"] for d in part["disagree"] if d["source"] != "power_control"), None) if part["blocked"] else None
    for x in st["lines"]:
        if x["code"] == "external" and x["part"] == "power" and x["reason"] in ("player_owns", "has_limit", "in_profile"):
            x.update(now=part["now"], fps=part["fps"], would=said)
    if (low := next((d["value"] for d in part["disagree"] if d["source"] == "power_control"), None)) is not None:
        st["lines"].append({"code": "suggestion", "watts": low})
    first = part.get("basis") or {}
    if pr.get("like") and met != "meets" and g_cap["status"] == "ready":
        st["lines"].append({"code": "lighter", "from": pr["like"], "goal": goal, "fps": rec_fps, "why": pr.get("like_why"),
                            "watts": part["value"] if part["source"] == "profile" and first.get("why") in (None, "adapted")
                            and caps["power"]["status"] in capabilities.CHANGEABLE else None})
    if caps["power"]["status"] in capabilities.CHANGEABLE and part["blocked"] != "player_limit" and met != "meets" \
            and first.get("why") in ("documented", "ref_fps", "ref_top", "ref_low", "ref_round", "kept", "other_device", "no_device", "external", "unknown_device"):
        at = first.get("at") or {}  # why these watts are only a place to start, or there are none
        st["lines"].append({"code": "first", "from": first["why"] if first["why"] != "kept" else "unknown_kept" if not at else "kept_other" if first.get("elsewhere") else "kept",
                            "watts": part["value"], "fps": rec_fps, "at": at or None})
    every = {} if light else {"proposal": {g: _propose(appid, g, backend, pobs, profile) for g in optimal.GOALS}}
    if every and met == "meets" and not part["blocked"] and part["differs"] is False:
        every["proposal"][goal]["parts"]["power"]["confidence"] = "proven"
    return {"goal": goal, "caps": caps, "config": cfg, "state": st, "folded": capabilities.folded(caps), **every,
            "perf": {"sessions": sessions, "target": rec_fps, "verdict": met, "evidence": lacking,
                     "proof": capabilities.evidence(met, lacking, sessions), "seen": seen},
            # the panel looks again when this changes (its last power observation went old)
            "obs_epoch": int(last.get("obs_epoch") or 0)}


def _game_ids(sessions_all: dict) -> set:
    """The games applied or played. (Of some there may be nothing left to say: neither a record nor a profile.)"""
    return {int(n) for f in APPLIED_DIR.glob("*.last.json") if (n := f.name.split(".")[0]).isdigit()} | {int(a) for a in sessions_all if str(a).isdigit()}


def _surely_its_own(appid: int) -> bool:
    """What's kept under this id is known to be of the game it opens now. Only looked at: nothing's noted, moved nor given to anybody (_ONLY_LOOKING has to be on).
    A shortcut that's gone, whose options may open another game, or nobody's yet, isn't."""
    if int(appid) < STEAM_SHORTCUT_MIN:
        return True
    try:
        return not _not_its_turn(appid) and not _not_its_own(appid) and bool(_standing(appid, sure=True))
    except OSError:
        return False


def _diagnosis_facts(backend: str | None, running: set) -> dict:
    """What diagnostics.build asks for, as it's on the console now. It writes nothing, not even what looking at a game notes on the way: whose a shortcut's data are isn't settled either.
    So a shortcut whose data may be another game's isn't told, neither its state nor its sessions: only how many there were. One that changes while it's read is read again,
    READ_TRIES times at most. The games told are the last MAX_ROWS of those with something to tell: if one's left out in the end, the one before has its place."""
    _ONLY_LOOKING.set(True)  # (this call's own: asyncio.to_thread gives it a copy of the context)
    _INSTALLS_SAID.set({})
    _HERE.set(functools.cache(lambda: {"screen": _screen_now(), "plugged": _plugged_now()}))  # one look for all the games, taken by the first that needs it. If it goes wrong it's only that one's, and the next one looks
    games, sessions, unsure, nobodys = {}, {}, {}, None  # games: the ones looked at (None: it couldn't be)
    kept: dict = {}  # the ones of a sure owner with something to tell, looked at or not: whether it can be read
    room = diagnostics.MAX_ROWS
    most = READ_TRIES * room  # looks at shortcuts. A Steam game's looked at once at most
    was, tries, looks = {}, {}, 0
    todo = _game_ids(_sessions_all())

    def chosen() -> list:
        """The ones to be told, as far as it's known. With no more looks, a shortcut that hasn't been looked at leaves its place to the games."""
        return sorted(a for a in kept if a in games or a < STEAM_SHORTCUT_MIN or looks < most)[-room:]
    while True:
        was.update({a: _held(a) for a in todo if a >= STEAM_SHORTCUT_MIN})  # (before anything of theirs is read)
        every = _sessions_all()
        if nobodys is None:
            nobodys = sum(len(rs) if isinstance(rs, list) else 1 for a, rs in every.items() if not str(a).isdigit())  # (under no game's id: a damaged history)
            todo |= _game_ids(every)
        for a in todo:
            rows = every.get(str(a), [])
            rows = rows if isinstance(rows, list) else [None]
            games.pop(a, None), sessions.pop(a, None), unsure.pop(a, None), kept.pop(a, None)
            if not _surely_its_own(a):
                unsure[a] = 1 + len(rows)
                continue
            sessions[a] = rows
            try:
                if _get_last(a) or _load_profile(a):
                    kept[a] = True
            except Exception:  # noqa: BLE001
                kept[a] = False
        for a in chosen():
            if a in games or a >= STEAM_SHORTCUT_MIN and looks >= most:
                continue
            looks += a >= STEAM_SHORTCUT_MIN
            todo.add(a)
            games[a] = None  # (counted as damaged)
            if kept[a]:
                with contextlib.suppress(Exception):
                    ev = _game_eval(a, backend, a in running, light=True, sessions_all=every)
                    games[a] = {"state": ev["state"], "caps": ev["caps"]}
        changed = [a for a in todo if a >= STEAM_SHORTCUT_MIN and (a not in was or was[a] != _held(a))]
        todo = set()
        for a in changed:
            tries[a] = tries.get(a, 0) + 1
            if tries[a] < READ_TRIES:
                todo.add(a)
            else:  # it won't stay the same one
                kept.pop(a, None)
                unsure[a] = unsure.get(a) or 1 + len(sessions.pop(a, []))
        if not todo and all(a in games for a in chosen()):
            break
    told = [games[a] for a in chosen()]  # (one looked at for a place that wasn't left in the end isn't told)
    rows = [r for rs in sessions.values() for r in rs]
    rows.sort(key=lambda r: str(r.get("at") or "") if isinstance(r, dict) else "")  # the last ones of all the games
    return {"plugin": _plugin_version().partition("-")[0], "device": device.detect()["id"], "games": told, "more_games": len(kept) - len(told),
            "sessions": rows, "unsure_owner": nobodys + sum(unsure.values())}


def _goal_met(appid: int, goal: str, fps: int, backend: str | None, rows: list, profile: dict | None = None) -> tuple:
    """performance.goal() over the sessions played as the game is set up right now: its version, console, screen,
    resolution, charger, FPS and power limits and graphics. Any other way of playing it is history, not proof. rows: its sessions at this goal and target;
    evidence.json adds the ones played this way that the history no longer has. → what performance.goal() says, and _seen()"""
    try:
        fg = _fg_now(appid, profile)
        if (why := evidence.generated({"ctx0": {"fg": fg}})):
            return None, why, None  # as it's set up now, what's measured isn't what the game draws
        judged = [r for r in rows if performance.verdict(r)["state"] != "unknown"]
        kept = _proofs()
        if len(judged) < 2 and not kept.get(str(appid)):
            return *performance.goal([performance.verdict(r) for r in rows]), _seen(judged, False)  # nothing to decide: no need to look closer
        # with no limit of its own that SweetSpot knows of, whatever watts it was last played with this way: read while it
        # ran, and not to be asked of the console now, that may have another game on
        power = _power_now(appid, backend)
        now = _way_now(appid, goal, fps, power, fg)
        if now is not None and not evidence.certain(now):
            # how it did is shown; that two sessions were drawn at the same resolution isn't known, so nothing is proven
            return None, "resolution_unknown" if judged or kept.get(str(appid)) else performance.goal([])[1], _seen(judged, False)
        if now is None:  # its settings can't be read (or the file isn't there), or Power Control's limit hasn't been
            # looked at since the game was last closed
            if len(judged) < 2:
                return *performance.goal([performance.verdict(r) for r in rows]), _seen(judged, False)
            return None, "graphics_unknown" if not _gfx_now(appid, goal).get("print") else "power_unknown", _seen(judged, False)
        free = [evidence.WATTS] if power.get("limit") is None and power.get("source") in ("steam", "helper") else []
        here = [(cfg, r) for r in judged if (cfg := evidence.same_config(r)) and proofs.alike(cfg, now, free)]
        listed = {evidence.sid(r) for r in rows}
        # (in the order they were played, whatever the clock said: what the history no longer has came before)
        same = [(cfg, s) for cfg, s in proofs.like(kept, appid, now, free) if s.get("sid") not in listed] + here
        # (other watts in force don't confirm each other: the ones it was last played with)
        same = [r for cfg, r in same if cfg == same[-1][0]]
        return *performance.goal([performance.verdict(r) for r in same]), _seen(same, not free)  # (free: whatever watts are in force now)
    except Exception as e:  # noqa: BLE001
        decky.logger.error(f"Goal evidence {appid}: {e}")
        return None, None, None


def _seen(judged: list, as_now: bool) -> dict | None:
    """What a verdict (or the lack of one) goes by, to be told with it: the FPS each of its last two sessions was judged by, their minutes,
    how many there are, and when the last one was. as_now: they're known to be played as the game is set up now."""
    if not judged:
        return None
    last = judged[-2:]
    return {"fps": [x if performance._num(x := performance.verdict(r).get("fps")) else r.get("fps") for r in last],
            "min": sum(r["min"] for r in last if performance._num(r.get("min"))), "n": len(judged), "at": last[-1].get("at"), "as_now": as_now}


def _same_value(a, b) -> bool:
    """Same setting value, written either way (2 and "2", "High" and "high")."""
    return optimal._norm(a) == optimal._norm(b) or (optimal._num(a) is not None and optimal._num(a) == optimal._num(b)
                                                    and optimal._word(a) is None)


class _TrialPort:
    """What the controlled trial (advisor/trial.py, block U2.2) reads and writes on the console. The effective power
    limit is read from the system (SteamOS Manager over D-Bus, SweetSpot's helper, or Panel de Control's last valid
    observation), never from what SweetSpot sent, and only while the game is the one running and has loaded its
    profile; otherwise None ("can't be read now")."""

    def __init__(self, plugin):
        self.p = plugin

    def owner(self, appid: int):
        if _panel_active():
            return "panel"
        return {"steamos-manager": "steam", "helper": "helper"}.get(self.p._power_backend())

    def whose(self, appid: int) -> str | None:
        """The game the id stands for now: a Steam game's own id; for a shortcut, a name of its own that goes with its
        data when it changes hands (its program may be renamed or moved and still be the same game). None while which
        game it is isn't known or confirmed, or its data hasn't changed hands yet."""
        if int(appid) < STEAM_SHORTCUT_MIN:
            return f"steam:{int(appid)}"
        if _changed_since(appid) or not _standing(appid):
            return None
        try:
            with _INSTALLS_LOCK:
                return _install_note(appid).get("game") or _install_note(appid, game=secrets.token_hex(12))["game"]
        except OSError:
            return None

    def alone(self, appid: int) -> bool:
        ses = getattr(self.p, "_sessions", {})
        return set(getattr(self.p, "_running_now", set())) == {int(appid)} and set(ses) == {int(appid)} \
            and _played(ses[int(appid)]) >= trial.LOAD_S

    def read(self, appid: int):
        if not self.alone(appid):
            return None
        o = self.owner(appid)
        if o == "steam":
            return _som_get()
        if o == "helper":
            st = _helper("get")
            return int(st["pl1"]) if st.get("ok") and st.get("pl1") is not None else None
        if o == "panel":
            pw = _power_now(appid, self.p._power_backend())
            return pw.get("limit") if pw.get("limit") is not None and pw.get("auto") is False else None
        return None

    def readable(self) -> bool:
        """A read-back path exists on this console (else no automatic trial: what can't be checked isn't written)."""
        o = self.owner(0)
        if o == "steam":
            return _som_get() is not None and self.limits()[0] is not None
        if o == "helper":
            return bool(_helper("get").get("ok")) and self.limits()[0] is not None
        return o == "panel"

    def settled(self, appid: int) -> bool:
        if self.owner(appid) != "steam":
            return True
        return "watts" not in ((_get_last(appid) or {}).get("steam_pending") or {})

    def send(self, appid: int, msg: dict):
        o = self.owner(appid)
        if o == "steam":
            self.p._emit_threadsafe("steam_trial", appid, msg)  # Steam answers through steam_trial_written
            return None
        if o == "helper":
            return self.p._trial_helper_write(appid, msg)
        return {"tid": msg.get("tid"), "req": msg.get("req"), "failed": True}  # never over Panel de Control

    def drop(self, appid: int, tid: str):
        self.p._emit_threadsafe("steam_trial", appid, {"drop": True, "tid": tid})

    def emit(self, appid: int, data: dict):
        self.p._emit_threadsafe("trial", appid, data)

    def limits(self, fresh: bool = False):
        """What the system takes now (on battery it may be less): its own word, not the model's range, which is only what
        profiles may ask for (a player may set more). None, None when it doesn't say. With Panel de Control SweetSpot
        writes nothing: the model's."""
        lo, hi = map(int, device.detect()["tdp_range"])
        if self.p._power_backend() not in ("steamos-manager", "helper") or _panel_active():
            return lo, hi, _tdp_step()
        at, rng = getattr(self.p, "_limits_read", (-1e9, None))
        if fresh or time.monotonic() - at > LIMITS_TTL_S:  # (asked several times in one operation: read once)
            rng = self.p._power_range()
            self.p._limits_read = (time.monotonic(), rng)
        if rng is None:
            return None, None, _tdp_step()
        return max(lo, rng[0]), rng[1], _tdp_step()


# What a view shows of its game besides get_game's (Plugin.look)
LOOKS = ("get_sessions", "energy_evidence", "get_battery", "get_crashes", "get_optimal", "get_editor", "presets_status", "trial_get", "research_preview", "tdp_pending_shown")


class Plugin:
    _tdp_base = None  # TDP from before our own TDP changed it
    _base_held = False  # it couldn't be put back yet (outside what the system takes)
    _base_range = None  # what the system took when it was held
    _power_set = None  # what the helper last set for SweetSpot

    async def set_lang(self, lang: str) -> str:
        """UI language (Steam's): "es" or "en" (anything else → "en")."""
        return i18n.set_lang(str(lang or "").lower())

    async def get_device(self) -> dict:
        """The handheld SweetSpot runs on: id, name, screen, max_hz, resolutions, TDP backend…"""
        return device.detect()

    def _learning_app(self):
        """The game "Learn this game" owns: while it runs, and afterwards while a game it launched may still be open
        (or start late). Its sessions, caps and graphics checks are skipped and its exit restores the file."""
        lr = getattr(self, "_learn", None)
        if lr and lr.get("active"):
            return lr["appid"]
        own = getattr(self, "_learn_owner", None)
        if own and (own["until"] is None or time.monotonic() < own["until"]):
            return own["appid"]
        return None

    async def _learn_orphan(self, appid: int, wait: float):
        """A game learning launched is open outside a run (cancelled, timed out, plugin restarted): close it so its
        exit restores the user's file."""
        await asyncio.sleep(wait)
        if appid not in getattr(self, "_watch_active", set()):
            return
        if await asyncio.to_thread(_ask_game_to_quit, appid):
            await asyncio.sleep(LEARN_QUIT_TIMEOUT_S)
        if appid in getattr(self, "_watch_active", set()):
            await decky.emit("ally_event", "learn_cmd", appid, "stop")

    async def presets_status(self, appid: int) -> dict:
        """Progress of "Learn this game" (also whether it can be used for this game)."""
        lr = getattr(self, "_learn", None)
        out = {}
        if lr and lr["appid"] == appid:
            out = {k: v for k, v in lr.items() if k not in ("started", "closed", "task", "cancel", "spec")}
            if lr.get("active"):
                return out
        plan = await asyncio.to_thread(_learn_plan, appid)
        return {"appid": appid, **out, "active": False, "possible": plan["ok"] and bool(plan["words"]),
                "reason": plan.get("reason")}

    async def learn_presets(self, appid: int) -> dict:
        """Start "Learn this game" (see _learn_plan). The frontend opens and closes the game when asked
        ("learn_cmd" events); this coroutine does everything else."""
        if self._learning_app():
            return {"ok": False, "error": "busy"}
        if getattr(self, "_watch_active", set()):
            return {"ok": False, "error": "game_running"}
        # Taken before the first await, so two calls can't both start
        self._learn = {"appid": appid, "active": True, "steps": [], "step": 0, "phase": "starting", "result": None,
                       "started": asyncio.Event(), "closed": asyncio.Event(), "cancel": False,
                       "owner": _standing(appid)}
        try:
            held = _held(appid)
            plan = await asyncio.to_thread(_learn_plan, appid)
            if held != _held(appid):  # (also when it's the same one's again: the plan may be the other's)
                plan = {"ok": False, "reason": "error"}  # another game's by now
            if plan["ok"] and plan["words"]:
                await asyncio.to_thread(_learn_stale_mark, appid, Path(plan["path"]))
        except Exception as e:
            plan = {"ok": False, "reason": "error"}
            decky.logger.error(f"Learning {appid}: {e}")
        if not plan["ok"] or not plan["words"]:
            self._learn = None
            return {"ok": False, "error": plan.get("reason") or "nothing"}
        self._learn["steps"] = [{"word": w, "state": "pending"} for w in plan["words"]]
        self._learn["task"] = asyncio.get_event_loop().create_task(self._learn_run(appid, plan))
        return {"ok": True}

    async def presets_cancel(self, appid: int) -> dict:
        lr = getattr(self, "_learn", None)
        if lr and lr["appid"] == appid and lr.get("active"):
            lr["cancel"] = True
            lr["phase"] = "cancelling"
        return {"ok": True}

    async def _learn_wait(self, ev: asyncio.Event, timeout: float) -> bool:
        """Wait for an event, a cancel or a timeout, in short steps. True if the event happened."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if ev.is_set():
                return True
            if self._learn["cancel"]:
                return False
            await asyncio.sleep(1)
        return ev.is_set()

    async def _learn_close(self, appid: int) -> bool:
        lr = self._learn
        lr["phase"] = "closing"
        if await asyncio.to_thread(_ask_game_to_quit, appid):
            end = time.monotonic() + LEARN_QUIT_TIMEOUT_S
            while time.monotonic() < end and not lr["closed"].is_set():
                await asyncio.sleep(1)
            if lr["closed"].is_set():
                return True
            decky.logger.info(f"Learning {appid}: the game didn't quit by itself, closing it through Steam")
        for _ in range(2):
            await decky.emit("ally_event", "learn_cmd", appid, "stop")
            end = time.monotonic() + LEARN_CLOSE_TIMEOUT_S
            while time.monotonic() < end and not lr["closed"].is_set():
                await asyncio.sleep(1)
            if lr["closed"].is_set():
                return True
        return False

    async def _learn_run(self, appid: int, plan: dict):
        _on_its_own()
        lr = self._learn
        spec, pk, path = plan["spec"], plan["pk"], Path(plan["path"])
        learned, sent_run, owner = 0, False, lr["owner"]

        def same_game():
            if _changed_since(appid, owner):
                raise OSError("the shortcut stands for another game now")
        try:
            same_game()
            await asyncio.to_thread(_learn_backup, appid, path, spec["file"])
            before = await asyncio.to_thread(_read_values, appid, spec)
            for i, step in enumerate(lr["steps"]):
                lr["step"] = i
                for settle in LEARN_SETTLE_S:
                    if lr["cancel"]:
                        break
                    same_game()
                    step["state"] = "running"
                    await asyncio.to_thread(_learn_write, appid, path, spec, pk, step["word"], plan["quoted"])
                    lr["started"].clear()
                    lr["closed"].clear()
                    lr["phase"] = "opening"
                    sent_run = True
                    await decky.emit("ally_event", "learn_cmd", appid, "run")
                    if not await self._learn_wait(lr["started"], LEARN_START_TIMEOUT_S):
                        if not lr["cancel"]:
                            lr["result"] = "no_start"
                        break
                    lr["phase"] = "loading"
                    lr["settle"] = settle
                    t0 = time.monotonic()
                    while time.monotonic() - t0 < settle and not lr["cancel"] and not lr["closed"].is_set():
                        lr["left"] = int(settle - (time.monotonic() - t0))
                        await asyncio.sleep(1)
                    if not lr["closed"].is_set() and not await self._learn_close(appid):
                        lr["result"] = "no_close"
                        break
                    if lr["cancel"]:
                        break
                    after = await asyncio.to_thread(_read_values, appid, spec)
                    same_game()
                    if await asyncio.to_thread(_learn_keep, appid, spec, pk, step["word"], before, after):
                        step["state"] = "learned"
                        learned += 1
                        decky.logger.info(f"Learning {appid}: preset {step['word']} learned (waited {settle} s)")
                        break
                    step["state"] = "not_saved"
                    changed = [k.rsplit("/", 1)[-1] for k in after if not _same(after.get(k), before.get(k))]
                    decky.logger.info(f"Learning {appid}: preset {step['word']} not saved after {settle} s "
                                      f"(changed: {changed[:8]})")
                if lr["cancel"] or lr["result"]:
                    break
        except Exception as e:
            decky.logger.error(f"Learning {appid}: {e}")
            lr["result"] = "error"
        finally:
            restored, known = False, 0
            try:
                if lr["started"].is_set() and not lr["closed"].is_set():
                    await self._learn_close(appid)
            except Exception as e:
                decky.logger.error(f"Learning {appid}, closing: {e}")
            try:
                running = appid in await asyncio.to_thread(_running_appids)
                if running:
                    # Never restore under a running game: it would save over it when it quits. Its exit restores.
                    self._learn_owner = {"appid": appid, "until": None}
                    asyncio.get_event_loop().create_task(self._learn_orphan(appid, 0))
                    decky.logger.info(f"Learning {appid}: the game is still open; the file is restored when it quits")
                    restored = None
                else:
                    if sent_run and not lr["started"].is_set():
                        # Steam was asked to open it and may still do so: close it if it shows up in the next minutes
                        await decky.emit("ally_event", "learn_cmd", appid, "stop")
                        self._learn_owner = {"appid": appid, "until": time.monotonic() + 300}
                    restored = await asyncio.to_thread(_learn_restore, appid) and owner == _standing(appid)
            except Exception as e:
                decky.logger.error(f"Learning {appid}, restoring: {e}")
            try:
                profile = _load_profile(appid) or {}
                cur = _read_values(appid, spec)
                names = [(k, autoprofile._base_name(spec["format"], k)) for k in spec["keys"]]
                known = len(optimal.rows(names, _scales(appid, spec, cur, profile), cur, "bateria",
                                         skip={pk})["rows"])
            except Exception:
                pass
            lr["result"] = "cancelled" if lr["cancel"] else lr["result"] or ("learned" if learned else "not_saved")
            lr.update(active=False, phase="done", restored=restored, learned=learned, known=known)
            try:
                await decky.emit("ally_event", "learned", appid, json.dumps({"result": lr["result"], "known": known}))
            except Exception:
                pass

    async def get_optimal(self, appid: int, goal: str = "bateria") -> dict:
        """The graphics rows of the "Yours / Optimal" table for a goal (bateria, equilibrado, calidad), most expensive first: what
        Optimize would write, plus what it leaves alone (_effective_table). Read-only."""
        return await asyncio.to_thread(_effective_table, appid, goal)


    async def get_game(self, appid: int, fresh: bool = False) -> dict:
        """Profile + ProtonDB data + backup status, all of the game that `whose` says. fresh: look again at everything (no reused looks).
        A shortcut that won't stay the same one while it's read: {"unsteady": True, "error"} and nothing else; the panel asks again (src/looks.ts)."""
        if fresh:
            _probes_drop(int(appid))
        got = await self._read_of_one(appid, lambda: self._read_game(appid))
        if not got:
            return {"appid": appid, "whose": None, "unsteady": True, "error": tr("err.write.unknownGame")}
        last = _get_last(appid) or {}
        if (last.get("gfx_waits") or appid in getattr(self, "_queue_stuck", ())) and last.get("gfx_pending") and appid not in getattr(self, "_sessions", {}) and not _not_its_turn(appid) \
                and not (int(appid) >= STEAM_SHORTCUT_MIN and _owner(appid).get("moving")):  # (a change under way can't be ended: it would fail, and be lost)
            asyncio.get_running_loop().create_task(self._apply_queued(appid, last["gfx_pending"]))  # known again
        return got[0]

    async def _settle_first(self, appid: int):
        """What's kept under a shortcut's id belongs to the program it opens now, unless it can't be seen to."""
        try:
            if not _IN_OPERATION.get() and int(appid) >= STEAM_SHORTCUT_MIN and _other_program(appid):
                async with self.__dict__.setdefault("_file_locks", {}).setdefault(int(appid), asyncio.Lock()):
                    self._settle_install(appid)
        except Exception as e:  # noqa: BLE001  (what writes the game's files checks again, and stops)
            decky.logger.error(f"What belongs to {appid}'s program: {e}")

    async def _read_of_one(self, appid: int, read) -> tuple | None:
        """(what `read` gives,), when all of it was of one game: a shortcut may be another's between any two of its steps, and the first
        one's again by the end. Else it's read again from the start, READ_TRIES times at most; None: it wouldn't stay. No lock is held as
        it's read, so that nothing waits for it, nor it for a write under way but to be told whose the data are."""
        for i in range(READ_TRIES):
            if i:
                await self._settle_first(appid)
            was = _held(appid)
            out = await read()
            if was is None or (was == _held(appid) and not _not_its_own(appid)):
                return (out,)
        decky.logger.info(f"{appid} doesn't stay the same game while it's read: nothing is told of it")
        return None

    async def look(self, appid: int, whose: str | None, name: str, args: list | None = None) -> dict:
        """What a view shows besides get_game's (LOOKS), for the game it's of. → {"done": True, "out"}, or {"done": False}: the shortcut is
        another one's by now, or the view doesn't say whose it is."""
        if name not in LOOKS:
            return {"done": False}

        async def read():
            if _of_another(appid, {"whose": whose}):
                return None
            return (await getattr(self, name)(appid, *(args or [])),)
        got = await self._read_of_one(appid, read)
        return {"done": True, "out": got[0][0]} if got and got[0] else {"done": False}

    async def _read_game(self, appid: int) -> dict:
        whose, owner = _whose(appid), _standing(appid)
        try:
            await asyncio.to_thread(_drop_wrong_file, appid)
        except Exception as e:
            decky.logger.error(f"Settings file check {appid}: {e}")
        profile = _load_profile(appid)
        if not (profile and (profile.get("capture") or (profile.get("unsupported") or {}).get("file"))):
            try:
                if await asyncio.to_thread(_auto_detect, appid):
                    profile = _load_profile(appid)
            except Exception as e:
                decky.logger.error(f"Detection {appid}: {e}")
        if int(appid) >= STEAM_SHORTCUT_MIN and (cap := (profile or {}).get("capture")) and owner == _standing(appid) and not _not_its_own(appid):
            try:
                _install_note(appid, file=str(_expand(cap["file"], appid)))
            except OSError as e:
                decky.logger.error(f"The settings file of {appid} couldn't be noted: {e}")
        protondb = None
        if appid < 2**31:  # Steam games only
            try:
                protondb = await asyncio.to_thread(_http_json, PROTONDB_SUMMARY.format(appid=appid))
            except Exception as e:  # no network or no reports
                decky.logger.info(f"ProtonDB {appid}: {e}")
        await asyncio.to_thread(_prune_of, appid, owner)  # copies left from before the limit existed
        backups = await asyncio.to_thread(_backup_list, appid)
        can_apply = await asyncio.to_thread(lambda: bool(profile and any(
            _writable(appid, profile, profile.get("presets", {}).get(p) or {}) for p in PRESETS)))
        consent = await asyncio.to_thread(_research_consent)
        research_on = aiprovider.enabled(consent)
        stored = await asyncio.to_thread(_stored_research, appid)
        checked = await asyncio.to_thread(_bundled_checked, appid)
        used = bool(stored) and not checked and bool((profile or {}).get("research"))
        ai_keys = _ai_keys(stored) if used else {}
        read = {
            "appid": appid,
            "whose": whose,
            "profile": profile,
            "protondb": protondb,
            "backups": backups,
            "backups_keep": KEEP_BACKUPS,
            "can_apply_graphics": can_apply,
            "gfx_gave_up": await asyncio.to_thread(_gfx_gave_up, appid, profile),
            "gfx_manual": await asyncio.to_thread(_graphics_manual, appid, profile),
            "tune": {g: outward.tune(_tune_get(appid, g)) for g in optimal.GOALS},  # at the game's FPS stop
            "can_capture": bool(profile and profile.get("capture")),
            "fps_cap": {"available": int(appid) < STEAM_SHORTCUT_MIN, "value": _fps_now(appid)},
            "fps_target": _fps_here(appid),  # the one everything else goes by. None: Automatic FPS
            "auto_fps": {g: dict(zip(("fps", "from"), _auto_fps(appid, g))) for g in optimal.GOALS},  # what it is, or would be
            "live": self._live_info_safe(appid),  # the in-game FPS warning of the session still open
            "research": {
                # Experimental and opt-in (U3): offered only with the player's consent and the provider installed
                "available": bool(profile and profile.get("capture")
                                  and not checked  # its result wouldn't be used
                                  and aiprovider.may_run(consent, str(HOME)) is None),
                "checked": checked,  # a checked bundled profile: a proposal would never be used
                "used": used,  # the stored proposal feeds Optimize (shown, marked, even after turning it off)
                # The panel shows the research card only with consent; "provider" says whether it can run now
                "enabled": research_on,
                "provider": aiprovider.state(consent, str(HOME))["provider_available"] if research_on else None,
                "file": bool(profile and profile.get("capture")),
                "running": appid in self._jobs(),
                "started": (self._jobs().get(appid) or {}).get("t0"),  # for the elapsed time
                "busy_other": next((a for a in self._jobs() if a != appid), None),
                "done": (stored or {}).get("research"),  # a stored proposal, used or not: it can always be discarded
                "confidence": (stored or {}).get("confidence"),
                "sources": (stored or {}).get("sources"),
            },
            "capture_info": _capture_info(profile),
            "learning": (LEARN_DIR / f"{appid}.json").exists(),
            "running": await asyncio.to_thread(_game_running, appid),
            "known_locations": await asyncio.to_thread(_known_files, appid, profile),
            "last_applied": _get_last(appid),
            # The game's goal: remembered once chosen; the first time, from the situation (battery or plugged in)
            "goal": (_get_last(appid) or {}).get("goal_key") or (_get_last(appid) or {}).get("preset") or
                    ("bateria" if _situation() == "bateria" else "calidad"),
            "gfx_pending": (_get_last(appid) or {}).get("gfx_pending"),
            "gfx_stale": bool((q := _get_last(appid) or {}).get("gfx_want") and (
                not _own_unread(profile) and q["gfx_want"] != _proposal(profile, q.get("gfx_pending")) or _obsolete(appid, q.get("gfx_for")))),
            # what Optimize would write for each goal, by fingerprint: sent back with the order (block 02)
            "proposals": {g: x for g in PRESETS if (x := _proposal(profile, g))},
            "situation": _suggest(appid, profile),
            "diffs": await asyncio.to_thread(
                lambda: {k: _diff_rows(appid, v, ai_keys.get(k)) for k, v in ((profile or {}).get("presets") or {}).items()
                         if v.get("files")}),
            "i18n": await asyncio.to_thread(i18n.display_map, profile),
            # What SweetSpot can do here, what it applied and the game's state (docs/CAPABILITIES.md)
            "eval": await self._eval_safe(appid),
        }
        read["tune"] = await asyncio.to_thread(_without_old_notes, appid, read["tune"])
        return read

    async def _eval_safe(self, appid: int, light: bool = False) -> dict | None:
        try:
            backend = await asyncio.to_thread(self._power_backend)
            return await asyncio.to_thread(_game_eval, int(appid), backend,
                                           int(appid) in getattr(self, "_sessions", {}), light)
        except Exception as e:  # noqa: BLE001  (the panel falls back to its own reading)
            decky.logger.error(f"Capabilities {appid}: {e}")
            return None

    async def game_state(self, appid: int, obs: dict) -> dict | None:
        """The panel's observations, which only it can see (Panel de Control's power limit: who owns it, whether it
        matches the recommendation), in; the game's state, decided here, out. The game list, the library label and the
        launch notice use the same answer with the last observations. It says whose it is ("whose": None, it changed as it was looked at, and nothing else is said)."""
        appid = int(appid)

        async def looked():
            whose, was = _whose(appid), _held(appid)
            ev = await self._eval_safe(appid)
            return ({**ev, "whose": whose} if was == _held(appid) and not _not_its_own(appid) else {"whose": None}) if ev else None
        if _of_another(appid, obs):
            return await looked()  # what it saw was with another game: nothing's kept of it
        owner = _standing(appid)
        keep = {}
        pw = (obs or {}).get("power")
        if isinstance(pw, dict) and "backend" in pw:
            # values only (no conclusions), with the setup they were seen at; the FPS limit is read here
            keep["power"] = {k: pw.get(k) for k in ("backend", "writable", "owner", *OBS_VALUES) if k in pw}
            if any(k in keep["power"] for k in OBS_VALUES):
                last = _get_last(appid) or {}
                keep["power"]["ctx"] = _obs_ctx(last)
                if keep["power"].get("own"):
                    keep["power"]["by"] = _panel_limit(appid, keep["power"])["by"]
        if (_get_last(appid) or {}).get("obs") != keep:
            _change_last(appid, lambda x: x.update(obs=keep), owner)
        kp = keep.get("power") or {}
        if kp.get("backend") == "panel" and kp.get("current") is not None:
            # Panel de Control's limit (and Auto-TDP) as the panel sees it while the game runs
            self._note_ctx(appid, panel=[kp.get("current"), kp.get("auto")])
        with _one_look(), _own_looks() as unread:  # what's on offer first, and whether it's in place after, by the same look
            seen = _offered(appid, _game_goal(appid))
            ev = await looked()
        if owner != _standing(appid):  # it was another game's when that was looked at: it says nothing of this one
            return await looked()
        goal = (ev or {}).get("goal")
        gt = seen["gt"] if goal in PRESETS and optimal.GOAL_OF_PRESET.get(goal, goal) == seen["goal"] else {}
        if ev and gt.get("new") and not _cant_tell(gt, unread) and ev["config"].get("graphics", {}).get("matches") and \
                (not gt.get("watts") or ev["config"].get("power", {}).get("matches")):
            # the improvement was applied: the file and the power limit hold the learned values
            await asyncio.to_thread(_confirm_new, appid, seen, owner)
            ev = await looked()
        return ev

    async def energy_evidence(self, appid: int, goal: str | None = None, fps: int | None = None) -> dict:
        """The game's sessions as evidence (block U2): what each is good for and why not, and the energy comparisons
        between sessions that share their context. With goal and fps, "observed" holds the comparisons Measure
        shows for that priority and FPS target (block U2.1), and "limits" what's known of the power limits played as the
        game is set up now (block 07). Observation only: nothing is learned or applied, nor noted by looking, whoever looked at the game before."""
        def only_looks():
            token = _ONLY_LOOKING.set(True)  # (for this read alone: what the panel or a session does meanwhile notes what it always has)
            try:
                return run()
            finally:
                _ONLY_LOOKING.reset(token)

        def run():
            rows = [r for r in (_sessions_all().get(str(int(appid))) or []) if isinstance(r, dict)]
            out, ok = [], []
            for r in rows:
                try:
                    a = evidence.assess(r)
                except Exception:  # noqa: BLE001  (an unreadable row from an older version: observation only)
                    a = {"observation": True, "fps": {"ok": False, "why": "unreadable"},
                         "power": {"ok": False, "why": "unreadable", "confidence": None},
                         "graphics": {"ok": False, "why": "unreadable"}}
                out.append({"at": r.get("at"), "min": r.get("min"), "fps": r.get("fps"), "w": r.get("w"),
                            "target": r.get("target"), "ev": a})
                if a["power"]["ok"]:
                    ok.append(r)
            pairs = []
            for i, a in enumerate(ok):  # at most 30 sessions: 435 pairs, oldest first
                for b in ok[i + 1:]:
                    try:
                        pairs.append(evidence.compare(a, b))
                    except Exception:  # noqa: BLE001
                        pass
            try:
                seen = evidence.observed(_group_rows(rows, goal, fps)) if goal and fps else []
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Observed comparisons {appid}: {e}")
                seen = []
            return {"sessions": out[-12:], "comparisons": [c for c in pairs if c["comparable"]][-6:],
                    "observed": seen, "limits": _limits_told(int(appid), goal, int(fps), self._power_backend(), rows) if goal and fps else None, "appid": int(appid), "goal": goal, "fps": fps}
        return await asyncio.to_thread(only_looks)

    async def controlled_trial(self, appid: int, scene: str | None, confirmed: bool = False) -> bool:
        """A controlled trial for a game whose graphics SweetSpot can't read: the player names the scene and says the
        settings and scene stay the same for the whole session. Only then can its energy be compared, at lower
        confidence. None clears it. Applies to the session being played."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None or (ses.get("trial") or {}).get("id"):
            return False  # a session of a trial of two limits keeps its trial (block U2.2)
        if not scene:
            ses.pop("trial", None)
            return True
        ses["trial"] = {"scene": str(scene)[:80], "confirmed": bool(confirmed)}
        return True

    # ----- Comparing two power limits (block U2.2: engine; its screens are U2.3)
    def _tr(self) -> "trial.Engine":
        e = getattr(self, "_trial", None)
        if e is None:
            e = self._trial = trial.Engine(TRIALS, _TrialPort(self), warmup_s=WARMUP_S)
        return e

    def _emit_threadsafe(self, kind: str, appid: int, data: dict):
        loop = getattr(self, "_loop", None)
        if loop is not None:
            asyncio.run_coroutine_threadsafe(decky.emit("ally_event", kind, int(appid), json.dumps(data)), loop)

    def _trial_ctx(self, appid: int) -> dict:
        """What session 2 must share with session 1: game build, priority, FPS target, FPS limit, power owner."""
        goal = _game_goal(appid)
        return {"build": _buildid(appid), "goal": goal, "target": _game_fps(appid, goal),
                "fps_limit": _fps_limit_now(appid), "source": _TrialPort(self).owner(appid)}

    def _trial_offer(self, appid: int) -> dict:
        """Whether a trial can be offered for the game, and how: automatic (SweetSpot sets the second limit and
        puts the first back, checking both on the system) or manual (Panel de Control: the player sets them)."""
        port = _TrialPort(self)
        if int(appid) >= STEAM_SHORTCUT_MIN:
            return {"ok": False, "why": "shortcut"}  # no per-game Steam profile to hold a temporary limit
        if (fg := evidence.generated({"ctx0": {"fg": _fg_now(appid)}})):
            return {"ok": False, "why": fg}  # nothing could be concluded from it
        rows = [r for r in (_sessions_all().get(str(int(appid))) or []) if isinstance(r, dict)][-5:]
        if rows and not any((r.get("apu_n") or 0) >= evidence.MIN_APU_SAMPLES for r in rows):
            return {"ok": False, "why": "no_telemetry"}
        if not rows and _apu_watts() is None:
            return {"ok": False, "why": "no_telemetry"}
        owner = port.owner(appid)
        if owner is None:
            return {"ok": False, "why": "no_power_control"}
        if not port.readable():
            return {"ok": False, "why": "no_read_back"}
        goal = _game_goal(appid)
        g = _gfx_now(appid, goal) or {}
        lo, hi, step = port.limits()
        if lo is None:
            return {"ok": False, "why": "no_read_back"}
        mode, note = ("manual", "panel") if owner == "panel" else ("auto", None)
        cur = port.read(appid)
        last = _get_last(appid) or {}
        if owner == "steam" and (not last.get("steam") or (last.get("steam_pending") or {}).get("off")):
            # SweetSpot doesn't keep this game's Steam profile: writing would turn the game's own profile on, and
            # whether it was on before can't be read, so it couldn't be put back as it was. The player sets both
            # limits in Steam instead (SweetSpot measures and reminds them to put theirs back)
            mode, note = "manual", "profile_not_ours"
        if mode == "auto" and cur is not None and not lo <= cur <= hi:
            return {"ok": False, "why": "range"}  # it couldn't be put back afterwards
        return {"ok": True, "why": None, "note": note, "owner": owner, "mode": mode,
                "graphics": "readable" if g.get("state") == "confirmed" and g.get("print") else "opaque",
                "range": [lo, hi], "step": step,
                "current": cur}  # read only: the panel's suggestion for the second limit

    @_console_turn
    def _trial_helper_write(self, appid: int, msg: dict) -> dict:
        """SweetSpot's helper (no SteamOS Manager): the limit from before is saved first (restored at the close like
        any of SweetSpot's), then the value; the answer is the helper's.
        Nothing is written unless the system's state, whole and read last, says it can be: what is there is what was
        expected, and it takes the value, and for the second limit also what is there now, which has to go back."""
        w, back = int(msg["watts"]), bool(msg.get("restore"))
        if getattr(self, "_leaving", False):  # the plugin is being unloaded, and what there was before is already back
            return {"tid": msg.get("tid"), "req": msg.get("req"), "voided": True}

        def fits():
            now = self._power_read()
            cur, lo, hi = now.get("current"), now.get("min"), now.get("max")
            return None not in (cur, lo, hi) and cur in (msg.get("expect") or []) and lo <= w <= hi and (back or lo <= cur <= hi) \
                and now
        now, mine = fits(), False
        if now and not back:  # (putting the original back, what is there is the trial's own: never a limit from before)
            try:
                mine = self._keep_base(now)
            except OSError as e:
                decky.logger.error(f"The power limit from before can't be saved, so it isn't changed: {e}")
                now = None
            if mine and not fits():  # changed while it was being saved
                self._drop_base()
                now = None
        if not now:
            return {"tid": msg.get("tid"), "req": msg.get("req"), "voided": True}
        r = _helper(f"set {w}")
        if not r.get("ok"):
            if mine and self._power_read().get("current") == self._tdp_base:
                self._drop_base()  # nothing was written: nothing to put back
            return {"tid": msg.get("tid"), "req": msg.get("req"), "failed": True}
        self._was_set(r, w)  # not taken as a change by someone else
        return {"tid": msg.get("tid"), "req": msg.get("req"), "watts": w}

    async def trial_get(self, appid: int) -> dict:
        """The game's trial (or none) and whether one can be offered."""
        def run():
            e = self._tr()
            rec = e.get(int(appid))
            ses = getattr(self, "_sessions", {}).get(int(appid))
            live = e.live(int(appid), _played(ses)) if ses else None
            return {"trial": trial.view(rec, live), "offer": self._trial_offer(int(appid)),
                    "store_ok": not e.store.broken}
        return await asyncio.to_thread(run)

    async def trial_prepare(self, appid: int, scene: str | None = None, confirmed: bool = False,
                            limit_b: int | None = None) -> dict:
        """"Preparar partida N": the game's next session joins the trial (it must be armed before the game opens)."""
        def run():
            a = int(appid)
            if a in getattr(self, "_sessions", {}):
                return {"ok": False, "why": "running"}
            e = self._tr()
            r = e.prepare(a, offer=self._trial_offer(a), ctx=self._trial_ctx(a), scene=scene,
                          confirmed=bool(confirmed), limit_b=limit_b)
            return {**r, "trial": trial.view(r.get("trial"))}
        return await asyncio.to_thread(run)

    async def trial_set_limit(self, appid: int, watts: int) -> dict:
        r = await asyncio.to_thread(self._tr().set_limit, int(appid), int(watts))
        return {**r, "trial": trial.view(r.get("trial"))}

    async def trial_cancel(self, appid: int) -> dict:
        r = await asyncio.to_thread(self._tr().cancel, int(appid), f"cancel:{int(time.time() * 1000)}")
        return {**r, "trial": trial.view(r.get("trial"))}

    async def trial_retry(self, appid: int) -> dict:
        r = await asyncio.to_thread(self._tr().retry, int(appid))
        return {**r, "trial": trial.view(r.get("trial"))}

    async def trial_keep(self, appid: int) -> dict:
        r = await asyncio.to_thread(self._tr().keep, int(appid))
        return {**r, "trial": trial.view(r.get("trial"))}

    async def steam_trial_check(self, appid: int, data: str) -> bool:
        """Asked by the frontend right before it writes a trial's queued request: whether it still stands."""
        d = json.loads(data) if isinstance(data, str) else dict(data)
        return await asyncio.to_thread(self._tr().check, int(appid), d)

    async def steam_trial_written(self, appid: int, data: str) -> bool:
        """Steam's answer to a trial's write (src/steamperf.ts): counted only for its trial and request number."""
        d = json.loads(data) if isinstance(data, str) else dict(data)
        ok = await asyncio.to_thread(self._tr().answer, int(appid), d)
        if not ok:
            decky.logger.info(f"Trial {appid}: answer ignored {d}")
        return ok

    def _trial_tick(self, running: set):
        """Every watcher tick (in a thread)."""
        e = self._tr()
        for a in running:
            ses = getattr(self, "_sessions", {}).get(a)
            if ses is None or e.session(a) is None:
                continue
            if ses.get("trial_restoring") and "restored_at" not in ses \
                    and ((e.get(a) or {}).get("state") or "") not in trial.RESTORE:
                ses["restored_at"] = _played(ses)
            try:
                for ev in e.tick(a, _played(ses), _TrialPort(self).alone(a)):
                    if ev.get("kind") == "window":
                        # the valid window starts: the session's context from here, at the limit read back
                        c = self._session_ctx(a)
                        c["power"] = {**(c.get("power") or {}), "limit": ev["limit"], "pending": False}
                        ses["trial_ctx0"] = c
                        ses["trial_cctx"] = self._trial_ctx(a)
                        ses["varied_before"] = list(ses.get("varied") or [])
                        ses["power_user_before"] = bool(ses.get("power_user"))
            except Exception as ex:  # noqa: BLE001
                decky.logger.error(f"Trial {a}: {ex}")

    def _trial_record(self, appid: int, ses: dict, rec: dict, ctx1: dict | None, rt: dict) -> dict:
        """A trial session's record: its values over the valid window only, its context from the window's start,
        linked to the trial by id. → what the engine needs at the close."""
        tag = ses.get("trial") or {}
        out = {"n": rt.get("n"), "ok": False, "why": rt.get("cut")}
        rec["trial"] = {k: tag.get(k) for k in ("id", "n", "scene", "confirmed", "graphics")}
        if rt.get("w0") is None:
            out["why"] = out["why"] or "no_window"
            return out
        win = trial.window(ses.get("fps") or [], ses.get("apu_t") or [], rt["w0"], _played(ses))
        f = evidence._first(win, win["min"])
        rec.update(fps=f["fps"], low=f["low"], w=f["w"], fps_n=f["fps_n"], apu_n=f["apu_n"], win=win)
        rec["ctx0"] = ses.get("trial_ctx0")
        if ctx1 is not None:
            ctx1 = {**ctx1, "power": {**((ses.get("trial_ctx0") or {}).get("power") or {}),
                                      "limit": "moved" if rt.get("moved") else rt.get("limit")}}
            rec["ctx1"] = ctx1
        before = set(ses.get("varied_before") or [])
        var = sorted(set(rec.get("varied") or []) - before)
        if var:
            rec["varied"] = var
        else:
            rec.pop("varied", None)
        if ses.get("power_user") and ses.get("power_user_before"):
            rec.pop("power_user", None)  # changed by the player before the window: not while measuring
        out.update(limit=rt.get("limit"), at=rec.get("at"), win_min=win["min"], ctx=ses.get("trial_cctx"),
                   fps=rec.get("fps"), w=rec.get("w"))  # the window's, for the panel
        return out

    def _trial_judge(self, appid: int, rec: dict, out: dict, tr: dict | None = None) -> dict:
        """Whether a trial session counts: 10 minutes of valid window with its readings, valid for energy, the limit
        unchanged while measuring; session 2 must also compare with session 1 at a lower limit. tr: the trial, already read (never here,
        that's on the event loop); None: it couldn't be, and there's no verdict."""
        if out.get("why"):
            return out
        if (out.get("win_min") or 0) < trial.WINDOW_MIN:
            return {**out, "why": "window_short"}
        ok, why, _ = evidence.power_ok(rec)
        if not ok:
            return {**out, "why": why}
        if out["n"] == 2:
            if tr is None:
                raise OSError("the trial couldn't be read")
            sa = tr.get("session_a") or {}
            rows = [r for r in (_sessions_all().get(str(int(appid))) or []) if isinstance(r, dict)]
            ra = next((r for r in reversed(rows) if (r.get("trial") or {}).get("id") == tr.get("id")
                       and (r.get("trial") or {}).get("n") == 1 and evidence.sid(r) == sa.get("sid")), None)
            if ra is None:
                return {**out, "why": "session_1_missing"}
            c = evidence.compare(ra, rec, provisional=True)  # session 2's own verdict is being decided here
            if not c["comparable"]:
                return {**out, "why": ",".join(c["why"])}
            if not (c["limit"][1] < c["limit"][0]):
                return {**out, "why": "not_lower"}
            out = {**out, "result": c}
        return {**out, "ok": True, "why": None}

    @staticmethod
    def _trial_dirty(ses: dict) -> bool:
        """A session that started with a trial's restoration pending, not settled before the warm-up ended: played
        (partly) at an unknown limit. Never evidence for energy, never learned from."""
        return bool(ses.get("trial_restoring")) and (ses.get("restored_at") is None or ses["restored_at"] >= WARMUP_S)

    async def record_apply(self, appid: int, results: dict) -> bool:
        """What the panel applied itself (power and FPS limits): {part: {"ok": bool, "reason": str}}. A failure stays
        as the game's incomplete application until that part is applied or restored."""
        for part, r in (results or {}).items():
            if part in ("power", "fps_limit") and isinstance(r, dict):
                _op_set(int(appid), part, None if r.get("ok") else (r.get("reason") or "write_failed"))
            elif part == "graphics" and isinstance(r, dict) and not r.get("ok"):
                # only a failure: graphics are cleared by their own successful apply (apply_graphics)
                _op_set(int(appid), part, r.get("reason") or "queue_failed")
        if "power" in (results or {}):
            _obs_stale(int(appid))  # the power limit was written: what the panel saw before is old
        return True

    async def get_install_info(self) -> dict:
        """Advanced settings: optional data the install has (U3). The core works without any of it."""
        return {"ludusavi": await asyncio.to_thread(ludusavi.status)}

    async def get_research_settings(self) -> dict:
        """Advanced settings: the optional AI research (off by default). Reads files only: no network."""
        data = await asyncio.to_thread(_research_consent)
        st = aiprovider.state(data, str(HOME), running=len(self._jobs()))
        st["proposals"] = len(await asyncio.to_thread(_research_games))  # games, as the panel counts them
        return st

    def _jobs(self) -> dict:
        """appid → research job. A job holds the only slot from before its first await until its provider thread has
        really finished: {"gate", "t0", "task", "future"}."""
        if not hasattr(self, "_research"):
            self._research = {}
        return self._research

    def _stop_jobs(self, appids=None, why: str = "cancelled") -> list:
        """Stop these jobs (all by default) now: nothing more is started or saved for them once this returns."""
        tasks = []
        for a, job in list(self._jobs().items()):
            if appids is None or a in appids:
                job.setdefault("why", why)
                job["gate"].stop()
                if job.get("task") and not job["task"].done():
                    job["task"].cancel()
                    tasks.append(job["task"])
        return tasks

    async def set_research(self, enabled: bool, consent_version: int = 0) -> dict:
        """Turn the research on (after the consent dialog) or off. Turning it on stores the choice and sends nothing;
        turning it off stops every research, prepared or running, and drops its answer."""
        try:
            if enabled:
                await asyncio.to_thread(aiprovider.grant, RESEARCH_CONSENT, int(consent_version))
            else:
                tasks = self._stop_jobs(why="revoked")  # first: no provider starts after this, whatever the file says
                await asyncio.to_thread(aiprovider.revoke, RESEARCH_CONSENT)
                if tasks:
                    await asyncio.wait(tasks, timeout=15)  # until their processes are gone
        except ValueError as e:
            return {"ok": False, "code": str(e), "error": tr("err.research.staleConsent")}
        return {"ok": True, **(await self.get_research_settings())}

    async def cancel_research(self, appid: int) -> dict:
        appid = int(appid)
        if appid not in self._jobs():
            return {"ok": False}
        tasks = self._stop_jobs({appid})
        if tasks:
            await asyncio.wait(tasks, timeout=15)
        return {"ok": True}

    async def research_preview(self, appid: int, name: str = "") -> dict:
        """Exactly what a research of this game would send, before asking (no network, nothing stored). Excluded
        settings are only counted: never shown or sent. Its digest is required to start the research."""
        if await asyncio.to_thread(_bundled_checked, int(appid)):
            return {"ok": False, "code": "not_used", "error": tr("err.research.notUsed")}
        r = await asyncio.to_thread(_research_request, int(appid), name)
        if not r.get("ok"):
            return r
        req = r["request"]
        return {"ok": True, "request": req, "digest": research.digest(req), "sent": len(req["settings"]),
                "removed": r["removed"], "shortcut": int(appid) >= STEAM_SHORTCUT_MIN}

    def _cleanup_slot(self):
        """Cleaning proposals and researching exclude each other, both ways, and two cleanups never overlap. Taken and
        checked with no await in between."""
        if self._jobs():
            return {"ok": False, "code": "research_running", "error": tr("err.research.running")}
        if getattr(self, "_cleaning", False):
            return {"ok": False, "code": "cleanup_running", "error": tr("err.research.cleaning")}
        self._cleaning = True
        return None

    async def discard_research(self, appid: int) -> dict:
        """Drop this game's AI proposal; a profile of the player's own it had replaced comes back."""
        appid = int(appid)
        busy = self._cleanup_slot()
        if busy:
            return busy
        try:
            r = await asyncio.to_thread(_research_cleanup, appid, True)
        finally:
            self._cleaning = False
        return {"ok": r["removed"] and not r["error"], "restored_own": r["restored"], "code": r["error"]}

    async def delete_research_results(self) -> dict:
        """Remove every AI proposal and AI copy, putting back the newest profile of the player's own where an AI
        proposal had replaced it. Counts distinct games, like the panel."""
        busy = self._cleanup_slot()
        if busy:
            return busy

        def run():
            games, restored, failed = 0, 0, []
            for a in sorted(_research_games()):
                r = _research_cleanup(a, False)
                games += bool(r["removed"])
                restored += bool(r["restored"])
                if r["error"]:
                    failed.append(a)
            return {"ok": not failed, "games": games, "restored": restored, "failed": failed}
        try:
            return await asyncio.to_thread(run)
        finally:
            self._cleaning = False

    async def close_research_notice(self) -> dict:
        await asyncio.to_thread(aiprovider.close_legacy_notice, RESEARCH_CONSENT)
        return await self.get_research_settings()

    async def research_game(self, appid: int, name: str, digest: str = "") -> dict:
        """Research one game with the AI provider, in the background; notifies through the "research" event. Only with
        the player's consent, on their request and with the request they saw in the preview (digest): the backend
        checks all three, not only the panel."""
        appid = int(appid)
        if (no := _not_its_turn(appid)):
            return no
        jobs = self._jobs()
        if appid in jobs:
            return {"ok": False, "code": "running", "error": tr("err.researchRunning")}
        if jobs:  # one at a time: each one uses the player's quota
            return {"ok": False, "code": "busy", "error": tr("err.research.busy")}
        if getattr(self, "_cleaning", False):  # proposals being deleted: a new one would race with it
            return {"ok": False, "code": "cleanup_running", "error": tr("err.research.cleaning")}
        gate = aiprovider.Gate()
        job = jobs[appid] = {"gate": gate, "t0": int(time.time()), "task": None, "future": None}  # before any await
        started = False
        try:
            consent = await asyncio.to_thread(_research_consent)
            why = aiprovider.may_run(consent, str(HOME))
            if why:
                return {"ok": False, "code": why,
                        "error": tr("err.researchDisabled" if why == "no_consent" else "err.research.noClaude")}
            if await asyncio.to_thread(_bundled_checked, appid):  # its result would never be used: spend nothing
                return {"ok": False, "code": "not_used", "error": tr("err.research.notUsed")}
            generation = consent.get("generation")
            prov = aiprovider.provider(consent.get("provider"))
            r = await asyncio.to_thread(_research_request, appid, name)
            if gate.stopped:
                return {"ok": False, "code": job.get("why") or "cancelled", "error": tr("err.research.cancelled")}
            if not r.get("ok"):
                return r
            request, labels = r["request"], r["labels"]
            if not request["settings"] or not request["name"]:
                return {"ok": False, "code": "nothing_to_send", "error": tr("err.cantReadSettings")}
            if not digest:
                return {"ok": False, "code": "preview_required", "error": tr("err.research.changed")}
            if digest != research.digest(request):
                return {"ok": False, "code": "changed", "error": tr("err.research.changed")}

            async def work():
                _on_its_own()
                t0 = time.time()
                res = None
                try:
                    if gate.stopped or not await asyncio.to_thread(aiprovider.current, RESEARCH_CONSENT, generation):
                        raise aiprovider.Cancelled()
                    await asyncio.to_thread(aiprovider.count_run, RESEARCH_CONSENT)
                    job["future"] = _RESEARCH_POOL.submit(prov.run, request, str(HOME), gate)
                    data = await asyncio.wrap_future(job["future"])

                    def save():  # under the gate: once a revoke or cancel returns, nothing is saved
                        if not aiprovider.current(RESEARCH_CONSENT, generation):
                            raise aiprovider.Cancelled()
                        newp, dropped = research.to_profile(appid, request["name"], r["spec"], r["values"], data, labels)
                        if not newp["presets"]:
                            raise RuntimeError(tr("err.research.noValidChanges"))
                        valid = sum(len(pr["files"]) for pr in newp["presets"].values())
                        newp["research"].update(valid=valid, suggested=valid + dropped, sent=len(request["settings"]))
                        _research_store(appid, newp)
                        return newp, dropped
                    newp, dropped = await asyncio.to_thread(gate.unless_stopped, save)
                    res = {"ok": True, "presets": len(newp["presets"]), "dropped": dropped,
                           "confidence": newp["confidence"], "secs": round(time.time() - t0)}
                    decky.logger.info(f"Research {appid}: {res}")
                except (asyncio.CancelledError, aiprovider.Cancelled):
                    gate.stop()
                    why = job.get("why") or "revoked"  # stopped by nobody here: the consent changed (another call)
                    res = {"ok": False, "code": why,
                           "error": tr("err.research.revoked" if why == "revoked" else "err.research.cancelled")}
                except Exception as e:
                    if gate.stopped:
                        res = {"ok": False, "code": job.get("why") or "cancelled", "error": tr("err.research.cancelled")}
                    else:
                        res = {"ok": False, "error": str(e)[:200], "secs": round(time.time() - t0),
                               "code": "no_valid_changes" if str(e) == tr("err.research.noValidChanges")
                               else "timeout" if str(e) == tr("err.research.noResponse")
                               else aiprovider.classify_error(str(e))}
                        decky.logger.error(f"Research {appid}: {e}")
                finally:
                    fut = job.get("future")
                    while fut is not None and not fut.done():  # keep the slot until the provider's thread ends
                        try:
                            await asyncio.sleep(0.05)
                        except asyncio.CancelledError:
                            gate.stop()
                    if jobs.get(appid) is job:  # never another research's slot
                        jobs.pop(appid)
                    job["announced"] = res is not None
                    if res is not None:
                        await decky.emit("ally_event", "research", appid, json.dumps(res, ensure_ascii=False))

            job["task"] = asyncio.get_event_loop().create_task(work())

            def ended(task):
                """Runs whenever the task ends, even cancelled before work() ever ran (then its finally never ran): the
                slot is freed here, only this job's, and only once no provider thread is left."""
                fut = job.get("future")
                if jobs.get(appid) is job and (fut is None or fut.done()):
                    jobs.pop(appid)
                    if task.cancelled() and not job.get("announced"):
                        why = job.get("why") or "cancelled"
                        asyncio.ensure_future(decky.emit("ally_event", "research", appid, json.dumps(
                            {"ok": False, "code": why, "error": tr("err.research.revoked" if why == "revoked"
                                                                    else "err.research.cancelled")})))
            job["task"].add_done_callback(ended)
            started = True
            return {"ok": True, "keys": len(request["settings"])}
        finally:
            if not started and jobs.get(appid) is job:
                jobs.pop(appid)

    async def game_status(self, appid: int) -> dict:
        """Lightweight status for the game page button (no network or searches), all of one game: of a shortcut that won't stay the same one while
        it's read, nothing's told."""
        got = await self._read_of_one(appid, lambda: self._read_status(appid))
        return got[0] if got else {"has_profile": False, "last_applied": {}, "panel": None, "gfx_optimized": None, "eval": None}

    async def _read_status(self, appid: int) -> dict:
        profile = await asyncio.to_thread(_load_profile, appid)
        last = _get_last(appid) or {}
        panel = last.get("panel")
        gfx, checkable = await asyncio.to_thread(_optimized_preset, appid, (panel or {}).get("goal") or last.get("goal_key"))
        panel = _panel_now(appid, panel, gfx, checkable)
        return {"has_profile": bool(profile and any((profile.get("presets") or {}).get(p, {}).get("files")
                                                     for p in PRESETS)),
                "last_applied": last, "panel": panel, "gfx_optimized": gfx,
                "eval": await self._eval_safe(appid, light=True)}

    async def list_games(self) -> list:
        with _installs_once():
            return await self._list_games()

    async def _list_games(self) -> list:
        """The games SweetSpot knows (applied, played or with a profile), with their state: the panel's list when no
        game is chosen. A shortcut that became another game meanwhile is read again; of one that won't stay the same, or whose data can't be told apart now, nothing's told but that it's there ("unsettled")."""
        backend = await asyncio.to_thread(self._power_backend)
        running = set(getattr(self, "_sessions", {}))
        self._settle_installs()

        def one(a, every=None) -> dict | None:
            last = _get_last(a) or {}
            if not last and not _load_profile(a):
                return None
            panel = last.get("panel")
            gfx, checkable = _optimized_preset(a, (panel or {}).get("goal") or last.get("goal_key"))
            panel = _panel_now(a, panel, gfx, checkable)
            try:
                ev = _game_eval(a, backend, a in running, light=True, sessions_all=every)
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Capabilities {a}: {e}")
                ev = None
            return {"appid": a, "panel": panel, "gfx_optimized": gfx, "has_goals": _has_goals(a),
                    "goal": last.get("goal_key") or last.get("preset"), "eval": ev}

        def by_one_look(a, every):  # its graphics, what the panel found and how it is, by where it's being played at one moment: this game's row and nothing else
            with _one_look_later():
                return one(a, every)

        def run(only=None) -> tuple:
            """({game: its row}, {shortcut: _held from before it was read})"""
            was = {a: _held(a) for a in (_game_ids(_sessions_all()) if only is None else only) if a >= STEAM_SHORTCUT_MIN}  # (before anything of theirs is read)
            every = _sessions_all()
            rows = {a: by_one_look(a, every) for a in (_game_ids(every) if only is None else only)}
            return rows, was
        out, left = {}, None
        for i in range(READ_TRIES):
            for a in left or ():
                lock = self.__dict__.setdefault("_file_locks", {}).get(a)
                if lock and lock.locked():
                    continue  # its files are being written: the list doesn't wait for that
                try:
                    self._settle_install(a)
                except Exception as e:  # noqa: BLE001
                    decky.logger.error(f"What belongs to {a}'s program: {e}")
            rows, was = await asyncio.to_thread(run, left)
            out.update(rows)
            left = []
            for a in rows:
                if a >= STEAM_SHORTCUT_MIN:
                    if a not in was or was[a] != _held(a) or _not_its_own(a):  # (both now, with no pause in between: another call may settle it)
                        left.append(a)
                    await asyncio.sleep(0)  # (with many of them, whatever else is waiting goes in between)
            if not left:
                break
        for a in left:  # it's there, and that's all that's said of it
            out[a] = {"appid": a, "panel": None, "gfx_optimized": None, "has_goals": False, "goal": None, "eval": None, "unsettled": True}
        return [x for x in out.values() if x]

    async def diagnosis_preview(self) -> dict:
        """The diagnosis (advisor/diagnostics.py), for the player to see it, when they ask for it: {"ok": True, "text": the document itself}. It only reads. It isn't kept, written nor sent, and none of it goes to the log (what looking at a game says there, as for the list of games, does).
        Asked again before it's done, it's the same one."""
        if (job := self.__dict__.get("_diagnosing")) is None or job.done():
            async def look():
                backend = await asyncio.to_thread(self._power_backend)
                return await asyncio.to_thread(lambda: diagnostics.text(diagnostics.build(_diagnosis_facts(backend, set(getattr(self, "_sessions", {}))))))
            job = self._diagnosing = asyncio.ensure_future(look())
            job.add_done_callback(lambda j: self.__dict__.pop("_diagnosing") if self.__dict__.get("_diagnosing") is j else None)
        try:
            text = await asyncio.shield(job)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Diagnosis: {type(e).__name__}")  # (no more: the message may have a path)
            text = None
        return {"ok": True, "text": text} if text else {"ok": False}

    async def set_panel_state(self, appid: int, state: dict) -> bool:
        """The state the panel computed (optimized or not, for which goal): the library label, the game list and
        the launch notice say the same as the panel."""
        if _of_another(appid, state):
            return False  # it was worked out from another game's data: nothing's kept, and the panel looks again
        keep = {k: state.get(k) for k in ("state", "goal", "fps", "auto", "todo", "known", "total")}
        owner = _standing(appid)
        turns = self.__dict__.setdefault("_panel_turns", {})
        turn = turns[int(appid)] = turns.get(int(appid), 0) + 1
        applied = False
        if keep["state"] == "optimized" and keep["goal"] in PRESETS:
            with _one_look(), _own_looks() as unread:  # (one for all of it, and another once it has waited)
                seen = _offered(appid, keep["goal"])
                applied = seen["gt"].get("new") and _optimized_preset(appid, keep["goal"])[0] == keep["goal"] and \
                    (not seen["gt"].get("watts") or _steam_or_saved(appid, self._power_backend()) == seen["gt"]["watts"]) and \
                    not _cant_tell(seen["gt"], unread)
        if applied:
            # the improvement was applied: the file and the power limit hold the learned values
            same = await asyncio.to_thread(_confirm_new, appid, seen, owner)
            if owner != _standing(appid):
                return False  # another game's by now
            if turns[int(appid)] != turn:
                return True  # it waited, and the panel has said something else since: that stands
            if same is False:
                return False  # it was said of an offer, or of a place, that's another one by now: the panel looks again
            if same == NOT_TOLD:
                keep["state"] = "improve"  # it goes on being on offer (_panel_now puts it right once it isn't); and it's an answer, so the panel doesn't look again for it
        if (_get_last(appid) or {}).get("panel", {}) != {**keep, "at": (_get_last(appid) or {}).get("panel", {}).get("at")}:
            return _change_last(appid, lambda x: (x.update(panel={**keep, "at": int(time.time())}), True)[1], owner) is not None  # (another's by now: as above)
        return True

    async def asked_stands(self, appid: int, asked: dict, live: dict | None = None) -> bool | str:
        """What the panel is about to write itself (Power Control's limit) is still today's proposal, and the limit there right now
        (live: {"own", "current", "auto", "fps"}) isn't the player's. "unknown": the screen or the charger can't be read, and it isn't
        what would be proposed without them."""
        asked = asked or {}
        with _one_look():
            if _moved_on(int(appid), {k: v for k, v in asked.items() if k != "w"} or None):
                return False
            part = _power_part(int(appid), asked.get("goal") or _game_goal(int(appid)), live=live)
            if self._not_theirs(part, asked, live) is False:
                return False
            if asked.get("over") or "w" not in asked or part["value"] == asked["w"]:
                return True
            return False if _context_known() else "unknown"

    @staticmethod
    def _not_theirs(part: dict, asked: dict, live: dict | None) -> bool:
        """The limit in Power Control may be written over: it isn't the player's, or it's their Auto-TDP and they asked to move it
        (asked: "over", while it's still that one)."""
        return part.get("blocked") != "player_limit" or bool(live) and live == (asked or {}).get("over")

    async def tdp_pending_now(self, appid: int, live: dict) -> dict:
        """What waits for Power Control, to be written right now over the limit there (live), decided by one look: {"order": it, or
        None}, and "why": "unknown", not to be written yet; "theirs", the player set one of their own since, and it's over."""
        appid = int(appid)
        with _one_look(), _PDC_LOCK:
            d = self._pdc_read()
            e = d.get(str(appid))
            if not isinstance(e, dict) or _not_its_turn(appid):
                return {"order": None}
            asked = e.get("for") or {}
            now = self.__dict__.get("_panel_intents", {}).get(appid) or {}
            ours = time.monotonic() - now.get("at", -INTENT_S) < INTENT_S and _same_limit(now, live or {}) and _same_limit({"watts": e.get("watts"), "fps": e.get("fps")}, live)
            if ours:
                return {"order": e}  # this very order, being written right now
            if not self._not_theirs(_power_part(appid, _game_goal(appid), live=live), asked, live):
                d.pop(str(appid))
                self._pdc_write(d)
                decky.logger.info(f"Power waiting for {appid} in Power Control: over, the player set a limit of their own")
                return {"order": None, "why": "theirs"}
            if _undecided(appid, asked, e.get("watts"), e.get("fps"), live):
                self.__dict__.setdefault("_undecided", set()).add(appid)
                return {"order": None, "why": "unknown"}
            return {"order": None if _limit_obsolete(appid, "watts", asked, e.get("watts"), e.get("fps"), live) else e}

    async def panel_intent(self, appid: int, limit: dict | None) -> bool:
        """What the panel is about to write in Power Control for a game (None: it's over). It gives no right over a limit there: it only
        keeps an order that's being written from being ended by its own value, not read back yet."""
        intents = self.__dict__.setdefault("_panel_intents", {})
        if limit:
            intents[int(appid)] = {"watts": limit.get("watts"), "fps": limit.get("fps"), "at": time.monotonic()}
        else:
            intents.pop(int(appid), None)
        return True

    async def panel_left(self, appid: int, limit: dict) -> bool:
        """What SweetSpot wrote in Power Control's profile of the game, once it's been read there: a limit there is SweetSpot's only
        while it's this one."""
        _hold_auto(int(appid), _game_goal(int(appid)))
        if limit.get("fps") is None:
            _mark_watts(int(appid), limit.get("watts"))
        _change_last(int(appid), lambda x: x.update(panel_left={"watts": limit.get("watts"), "fps": limit.get("fps")},
                                                    obs_epoch=int(x.get("obs_epoch") or 0) + 1))  # (_obs_stale: what the panel saw there before is old)
        return True

    async def set_fps_cap(self, appid: int, fps, asked: dict | None = None) -> bool:
        """FPS limit for this game, kept in Steam's per-game profile: written now if the game is on screen, else
        when it next opens. asked: the priority and FPS target it was accepted for (without it, today's); refused if
        they're others by now."""
        cap = int(fps) if fps else None
        if cap and _moved_on(int(appid), asked):
            return False
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None and cap != _fps_now(appid):
            ses["mixed"] = True  # played at two FPS limits: the session can't tell how either one does
        ask = self._steam_asking(int(appid), **self._fps_want(int(appid), cap))
        self._accept_limit(int(appid), "fps", cap, (_get_last(appid) or {}).get("fps_cap"), ask, fps_cap=cap)
        if ses is not None and int(appid) >= STEAM_SHORTCUT_MIN:
            self._note_ctx(appid, fps_limit=cap or 0)  # a shortcut's limit isn't in Steam's profile
        if ask:
            self._steam_sync(int(appid))
        return True

    @staticmethod
    def _fps_want(appid: int, cap: int | None) -> dict:
        """What an FPS limit (None: none) means for Steam's profile."""
        dev = device.detect()
        if dev.get("refresh_min") and (cap or ((_get_last(appid) or {}).get("steam") or {}).get("refresh")):
            # no variable refresh rate (Steam Deck): the screen runs at a whole multiple of the FPS target, so each
            # frame shows for the same time (47 → 47 Hz, 25 → 50 Hz); without a limit, back to its top
            return {"fps": cap or 0, "refresh": _even_refresh(cap, dev) or dev["max_hz"]}
        return {"fps": cap or 0}

    async def set_goal(self, appid: int, fps, hours) -> bool:
        """What the user wants for this game: FPS and, optionally, battery hours."""
        _set_last(appid, goal={"fps": int(fps) if fps else None, "hours": float(hours) if hours else None})
        return True

    async def set_game_goal(self, appid: int, goal: str) -> bool:
        """The player's goal for this game (Battery, Balanced or Quality). Remembered; changes nothing by itself."""
        if goal not in PRESETS:
            return False
        _choose_goal(appid, goal)
        return True

    async def queue_graphics(self, appid: int, preset, seen: str | None = None, asked: dict | None = None, tell: bool = False):
        """Optimize with the game running: its graphics are written as soon as it has fully closed (games read their
        settings only at startup), if they're still what was accepted: the same priority, FPS target and
        values. None cancels. seen: the fingerprint of what the player saw (get_game's "proposals"); asked: the priority
        and FPS target it was accepted for. "changed", and nothing queued, if any of them is another by now.
        tell: "closed" if it's queued and the game isn't seen open, nor its close is still being looked at: nobody will write it till the next one."""
        appid = int(appid)
        turns = self.__dict__.setdefault("_queue_turn", {})
        mine = turns[appid] = turns.get(appid, 0) + 1
        if preset is not None and preset not in PRESETS:
            _op_set(int(appid), "graphics", "queue_failed")
            return False
        try:
            if preset and _not_its_turn(appid):
                _op_set(int(appid), "graphics", "queue_failed")
                return False
            if not preset:
                _set_last(appid, **NO_QUEUE)
                return True
            if asked:
                if asked.get("goal") != preset or _moved_on(appid, asked):
                    return "changed"
            elif _accepted_for(appid)["goal"] != preset:
                _choose_goal(appid, preset)  # asked for by itself: it's this priority's, said before anything's awaited
            accepted = _accepted_for(appid)
            profile = await asyncio.to_thread(_load_profile, appid)
            now, like = _proposal(profile, preset), (((profile or {}).get("presets") or {}).get(preset) or {}).get("like")
            # reading the profile took a moment: the player's latest choice stands, never put back
            _ordered_for(appid)
            if _own_unread(profile):
                raise OSError("the player's own values can't be read")
            if turns[appid] != mine or _accepted_for(appid) != accepted or seen and now != seen:
                return "changed"
            _hold_auto(appid, preset)
            _set_last(appid, gfx_pending=preset, gfx_want=now, gfx_for={**accepted, "like": like or preset}, gfx_req=secrets.token_hex(8))
        except _AnothersGame:
            raise
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Queue graphics {appid}: {e}")
            _ordered_for(appid)  # (nor does another game's get that it failed)
            _op_set(int(appid), "graphics", "queue_failed")
            return False
        if preset:
            follow = self.__dict__.setdefault("_following", {})
            if int(appid) not in follow and await asyncio.to_thread(_game_running, int(appid)) and int(appid) not in follow:
                task = follow[int(appid)] = asyncio.get_running_loop().create_task(self._follow_queue(int(appid)))
                task.add_done_callback(lambda t: follow.pop(int(appid)) if follow.get(int(appid)) is t else None)
            if tell and int(appid) not in {*follow, *getattr(self, "_sessions", {}), *getattr(self, "_running_now", set()), *getattr(self, "_watch_active", set())}:
                return "closed"
        return True

    async def view_stands(self, appid: int) -> bool:
        """The game on the panel's view is still the one the shortcut opens: asked (as an order) right before the panel does something
        itself that the backend doesn't: Steam's launch options or tool, Power Control's limit."""
        return True

    async def order(self, appid: int, whose: str | None, name: str, args: list | None = None) -> dict:
        """What the player asks for on a game's view (a Steam game's is always its own: just done). whose: which game that was (get_game's, as the view was drawn: in a dialog, as it was
        opened). A shortcut that opens another one by now, doesn't say whose it was, or that isn't known to open the same: nothing's
        done. → {"done": True, "out": what it answers} or {"done": False, "why": _why_refused's, "maybe": it had begun, and may have left
        something in the game it was for}. The panel says it (src/orders.ts)."""
        appid, how = int(appid), ORDERS.get(name)
        if not how:
            return {"done": False, "why": "unknown", "maybe": False}
        if appid < STEAM_SHORTCUT_MIN:
            return {"done": True, "out": await getattr(self, name)(appid, *(args or []))}

        def no(maybe=False):
            return {"done": False, "why": _why_refused(appid, whose), "maybe": maybe}

        def refused() -> bool:
            if whose != _whose(appid) or _not_its_own(appid) or _owner(appid).get("moving"):  # (or its data couldn't be put away)
                return True
            return name != "forget_detection" and bool(_not_its_turn(appid))  # (searching again is the player's word on which game it is)
        if refused():
            return no()
        lock = self.__dict__.setdefault("_file_locks", {}).setdefault(appid, asyncio.Lock()) if how == "held" else contextlib.nullcontext()
        async with lock:
            if how == "held":
                try:
                    self._settle_install(appid)
                except OSError as e:
                    if e.errno != errno.EBUSY:
                        raise
                    return no()  # another process is writing its files: its data can't change hands now (_change_hands)
                if refused():  # its turn took a while
                    return no()
            owner = _standing(appid)
            tokens = [(_MEANT_FOR, _MEANT_FOR.set(owner)), (_ORDERED, _ORDERED.set(appid)), (_IN_OPERATION, _IN_OPERATION.set(how != "own"))]
            try:
                out = await getattr(self, name)(appid, *(args or []))
            except _AnothersGame:  # (before it wrote anything)
                return no()
            except OSError as e:
                if e.errno != errno.EBUSY and not isinstance(e, NotKnown):
                    raise
                return no()  # another process is writing its files, and its data can't change hands now (_change_hands); or whose they are can't be told
            finally:
                for var, token in reversed(tokens):
                    var.reset(token)
        if owner != _standing(appid) and isinstance(out, dict) and not out.get("ok"):
            # it stopped by itself, for that
            return no(name in ("apply_graphics", "graphics_as_asked", "restore_last", "restore_backup") and not out.get("rolled_back"))
        return {"done": True, "out": out}

    async def _follow_queue(self, appid: int):
        """The watcher looks for games every few seconds: one closed before its next look (open for 1-3 s) has no close
        that writes what was queued in it. So it's followed from here until the watcher has it. Only for a game seen
        running when it was queued: when it isn't (its processes can't be read, or it was just gone), its close can't be
        confirmed, and what was queued stays for its next close or the plugin's start."""
        _on_its_own()
        try:
            quiet = 0.0
            while quiet < QUEUE_QUIET_S:
                await asyncio.sleep(QUEUE_POLL_S)
                # (_running_now: the watcher's latest look; what it holds as active may be from before)
                if appid in getattr(self, "_sessions", {}) or appid in getattr(self, "_running_now", set()) \
                        or self._learning_app() == appid or not (_get_last(appid) or {}).get("gfx_pending"):
                    return  # its close is the watcher's now, or it was cancelled or went away with its game
                quiet = 0.0 if await asyncio.to_thread(_game_running, appid) else quiet + QUEUE_POLL_S
            pend = (_get_last(appid) or {}).get("gfx_pending")
            if pend:
                self._following.pop(appid, None)  # from here it's a write: never cancelled halfway
                decky.logger.info(f"{appid} was closed before the watcher saw it: what was queued is written now")
                await self._apply_queued(appid, pend)
        except Exception as e:  # noqa: BLE001  (it stays queued)
            decky.logger.error(f"Following what's queued for {appid}: {e}")

    async def _apply_queued(self, appid: int, preset: str):
        """_write_queued, once at a time for each game: its close, a look at it and _follow_queue may all ask. One asked
        for while another waits (the game was opened again) isn't lost: what's queued then is written after it."""
        busy = self.__dict__.setdefault("_queue_busy", {})  # {app id: asked again meanwhile}
        appid = int(appid)
        if appid in busy:
            busy[appid] = True
            return
        busy[appid] = False
        try:
            while preset:
                again = await self._write_queued(appid, preset)
                if not busy[appid] and not again:
                    return
                busy[appid] = False
                preset = (_get_last(appid) or {}).get("gfx_pending")
        finally:
            del busy[appid]

    @_settled
    async def _write_queued(self, appid: int, preset: str) -> bool:
        """Graphics left for the close by Optimize with the game open: written once the game has fully closed. → True when
        it was cancelled, or another goal queued, while it waited: what's queued now is still to be written."""
        try:
            whose = _whose_record(appid)
            with _record_turn(appid, whose) if int(appid) >= STEAM_SHORTCUT_MIN else contextlib.nullcontext():  # (read as that one's: from here on it's its queue, and no other's)
                last = _get_last(appid) or {}
        except _ChangedHands:
            return  # (each one's queue is with its own data, and looked at with them)
        except OSError as e:
            self.__dict__.setdefault("_queue_stuck", set()).add(int(appid))
            decky.logger.error(f"What's queued for {appid} waits: {e}")
            return
        if last.get("gfx_pending") != preset:
            return  # cancelled, or it was for the program the shortcut opened before
        qid = _queue_id(last)

        def its() -> dict:
            """The record, if it's still that game's; nothing if it isn't, or it can't be told: the other one's queue is looked at by its own, and this one is where its game's data are"""
            try:
                return (_get_last(appid) or {}) if _whose_record(appid) == whose else {}
            except NotKnown:
                self.__dict__.setdefault("_queue_stuck", set()).add(int(appid))  # (it's looked at again)
                return {}

        def another() -> bool:  # one queued since: it's still to be written, and this one has nothing to say about it
            x = its()
            return bool(x.get("gfx_pending")) and _queue_id(x) != qid

        def still() -> bool:  # (not cancelled, nor asked for again)
            x = its()
            return bool(x.get("gfx_pending")) and _queue_id(x) == qid

        def ended() -> bool:
            """This request is over. → False: it can't be, for it's another game's turn, whose it is can't be told, or another process has the records: it goes on queued with its own, and nothing's said of it"""
            try:
                _queue_end(appid, qid, whose)
                return _whose_record(appid) == whose
            except OSError as e:
                if e.errno != errno.EBUSY and not isinstance(e, NotKnown):
                    raise
                self.__dict__.setdefault("_queue_stuck", set()).add(int(appid))
                decky.logger.error(f"What's queued for {appid} goes on waiting: {e}")
                return False

        def there() -> bool:
            """The shortcut is still that game, for all that can be told: a notice bears the name of whichever it opens when it's shown"""
            try:
                return _whose_record(appid) == whose and not _changed_since(appid)
            except OSError:
                return False

        def waits():
            if another():
                return
            self.__dict__.setdefault("_queue_stuck", set()).add(int(appid))  # (there may be no room to note it)

            def wait(x):
                if x.get("gfx_pending") and _queue_id(x) == qid:
                    x["gfx_waits"] = True
            if still() and not its().get("gfx_waits"):
                try:
                    _change_last(appid, wait, whose)
                except OSError as e:
                    decky.logger.error(f"What waits for {appid}: {e}")

        def cut_short() -> bool:
            """A change of hands that couldn't be ended (no room): nothing can be written, and it isn't that it failed. It goes on waiting."""
            if int(appid) < STEAM_SHORTCUT_MIN or not (_not_its_own(appid) or _owner(appid).get("moving")):
                return False
            waits()
            return True
        if _not_its_turn(appid):
            waits()  # written when it's known that this is the game it was queued for
            return
        if cut_short():
            return
        self.__dict__.setdefault("_queue_stuck", set()).discard(int(appid))
        if last.get("gfx_waits"):
            _if_it_can(appid, _change_last, lambda x: x.update(gfx_waits=None), whose)
        for _ in range(CONTEXT_WAIT):
            if _context_known() or last.get("gfx_want") in (None, _proposal(_load_profile(appid), preset)):
                break
            await asyncio.sleep(1)  # the battery or the screen can't be read for a moment: what's right here isn't known
        try:
            owner, told = whose, _op_get(appid).get("graphics")

            def unsaid(code: str):
                """Nothing failed after all: what it left noted goes, never what somebody else has since."""
                try:
                    with _record_turn(appid, whose):
                        if _op_get(appid).get("graphics") == code:
                            _op_set(appid, "graphics", told)
                except _ChangedHands:
                    pass
                except OSError as e:
                    decky.logger.error(f"What was noted of {appid} as not done stays noted: {e}")
            for again in (True, False):
                token, queued = _MEANT_FOR.set(owner), _QUEUED.set(qid)
                try:
                    r = await self.apply_graphics(appid, preset, last.get("gfx_want"), last.get("gfx_for"))
                finally:
                    _MEANT_FOR.reset(token)
                    _QUEUED.reset(queued)
                if r.get("code") == "superseded":
                    return True
                if r.get("code") == "moved_on":
                    # the player chose another priority or FPS target and didn't go back: not wanted, and nothing failed
                    ended()
                    decky.logger.info(f"Graphics queued for {appid} ({preset}): not written, accepted for something else")
                    return another()
                if r.get("code") == "context_unknown":
                    waits()  # it can't be told whether it's still right: kept, to be looked at again
                    return another()
                if r.get("unsettled"):
                    waits()  # (it couldn't be seen to whose it is: nothing was even tried)
                    return another()
                if r.get("code") in ("file_changed", "busy", "backup_failed") and (again or r["code"] != "backup_failed" or not still()):
                    unsaid(r["code"])  # nothing failed: it's tried again, it waits, or it's another's turn
                    if not still():
                        return another()
                    if again:
                        continue  # saved once more, or led elsewhere, right before writing: worked out again from what's there now
                    waits()
                    return another()
                if int(appid) < STEAM_SHORTCUT_MIN or r.get("ok") or r.get("rolled_back") is False or r.get("code") not in BEFORE_WRITING:
                    break
                # refused: for good, or because the shortcut changed meanwhile?
                try:
                    if owner != _whose_record(appid):
                        return  # it went away with the game it was queued for (_change_hands: it waits)
                except NotKnown:
                    waits()
                    return another()
                if _changed_since(appid):
                    waits()
                    unsaid(r["code"])
                    return another()
                if not again or r["code"] not in ("outside", "identity"):
                    break  # (once more, in case Steam was just writing its file)
            if r.get("ok") or r.get("error") != tr("err.closeGameToApply"):
                # a game opened again before it could be written keeps it for its next close
                if not ended() and not r.get("ok"):
                    return  # (its game's back later: it's tried again)
            elif int(appid) in getattr(self, "_sessions", {}):
                return

            def only_these(x):  # the panel was waiting only for these graphics: the label and the list can say optimized now
                panel = x.get("panel") or {}
                if panel.get("goal") == preset and panel.get("todo") == 0:
                    x["panel"] = {**panel, "state": "optimized", "at": int(time.time())}
            if r.get("ok"):
                _if_it_can(appid, _change_last, only_these, owner)
            decky.logger.info(f"Graphics queued for {appid} ({preset}): {r}")
            await self._shortcuts_whole(appid)  # (Steam may be saving them just now)
            if not there():  # (done or not, it's noted with its game's data)
                decky.logger.info(f"Graphics queued for {appid}: not told, for the shortcut may be another game by now")
                return another()
            await self._notice(appid, {"kind": "gfx_applied" if r.get("ok") else "gfx_failed", "preset": preset,
                                       "error": r.get("error")})
            return another()
        except Exception as e:
            decky.logger.error(f"Queued graphics {appid}: {e}")

    async def set_fps_target(self, appid: int, fps) -> bool:
        """The game's FPS target, one per game (20 to the screen's refresh rate); None turns Automatic FPS back on:
        the priority's. Changes nothing by itself: the "Optimal" column follows it, Optimize applies it."""
        v = max(FPS_MIN, min(int(fps), device.detect()["max_hz"])) if fps else None
        _set_last(appid, fps_target=v, targets={})
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None and ses.get("live_for"):  # the in-game warning knows at once: it may be back before the next reading
            try:
                _live_for(ses, self._live_target(appid, ses), ses["live_for"][1])
            except Exception as e:  # noqa: BLE001  (it's saved: the next reading sees it)
                decky.logger.error(f"Live target {appid}: {e}")
        return True

    async def keep_for_situation(self, appid: int) -> bool:
        """'No, in this situation I'll keep the current one': learns the preference."""
        situ = _situation()

        def keep(last):
            if last.get("preset"):
                last["situ"] = {**(last.get("situ") or {}), situ: last["preset"]}
                return True
        return bool(_change_last(appid, keep))

    def _settle_install(self, appid: int):
        """If the shortcut opens another program now, its data changes hands (_change_hands). On the event loop, with
        no await: nothing else reads or writes the game's records halfway."""
        appid = int(appid)
        if appid < STEAM_SHORTCUT_MIN or not _other_program(appid):
            return
        self._settle_once(appid)
        if _other_program(appid):  # one cut short before has just been finished, and it opens a third one now
            self._settle_once(appid)

    def _still_theirs(self, appid: int) -> bool:
        """What this process keeps in memory of a shortcut is still of the game its data belongs to. False: another process of the plugin gave them to another
        game (here _settle_once does it), and it's dropped: it would be noted as this one's. Or that can't be told now, and nothing's to be done by it."""
        try:
            return self._surely_theirs(appid)
        except OSError as f:
            self._power_failed(f"of {appid} not looked at yet", f)
            return False

    def _surely_theirs(self, appid: int) -> bool:
        """_still_theirs, that raises OSError when whose they are can't be read now, with all as it was. Nobody's, or not seen before, isn't the same as whoever they're of now: there may
        have been others in between. What's in the file is of who they're of, so it's read again."""
        appid = int(appid)
        if appid < STEAM_SHORTCUT_MIN:
            return True
        with _POWER_LOG_LOCK:
            stood, who = self.__dict__.setdefault("_stood", {}), _standing(appid, sure=True)
            kept = str(appid) in (getattr(self, "_power_log", None) or {}) or any(appid in (getattr(self, x, None) or {}) for x in ("_gfx", "_trial_out"))
            same = stood[appid] == who if appid in stood else not kept
            if not same:
                self._forget(appid)
            stood[appid] = who
        return same

    def _forget(self, appid: int):
        """What's in memory of the game a shortcut's data belonged to; what the one they belong to now was measured to draw is read again. If it can't be now, it's noted
        (_power_unread): till it's read nothing is measured for it, nor is the log saved without it."""
        for kept in (getattr(self, "_gfx", None), getattr(self, "_trial_out", None)):
            if isinstance(kept, dict):
                kept.pop(appid, None)
        if isinstance(log := getattr(self, "_power_log", None), dict):
            log.pop(str(appid), None)
            self.__dict__.setdefault("_power_unread", set()).add(str(appid))
            self._read_again()
        _probes_drop(appid)

    def _read_again(self) -> bool:
        """What _forget left to be read. False: not all of it, for now, and what's in memory is as it was."""
        with _POWER_LOG_LOCK:
            if not self.__dict__.setdefault("_power_unread", set()):
                return True
            try:
                with _power_log_turn(0):  # (who saves has it, and reads it itself)
                    self._read_unread()
                return True
            except (filesafe.Failed, OSError, ValueError) as f:
                self._power_failed("not read yet", f)
                return False

    def _read_unread(self):
        """With the log's turn. Raises OSError or ValueError"""
        if unread := self.__dict__.setdefault("_power_unread", set()):
            saved = _power_log_looked()
            for a in list(unread):
                if a in saved:
                    self._power_log[a] = saved[a]
                unread.discard(a)

    def _power_failed(self, what: str, why):
        """Told once, and not at every look, till it fails for something else or it's saved right"""
        said = self.__dict__.setdefault("_power_said", {})
        if said.get(what) != str(why):
            said[what] = str(why)
            decky.logger.error(f"Measured power {what}: {why}")

    def _load_power_log(self):
        """Read once, and whose each one is, as it's read. It's all of it or none: what can't be read is tried again at the next look, and nothing's measured till then."""
        try:
            with _POWER_LOG_LOCK, _power_log_turn(POWER_LOG_WAIT):
                log = _power_log_looked()
                for a in [a for a in log if a.isdigit()]:
                    try:
                        self._surely_theirs(int(a))
                    except CopiesNotRead as f:  # (the others' don't wait for it: not seen yet, it's read again once it's known, before anything's measured for it)
                        self.__dict__.setdefault("_stood", {}).pop(int(a), None)
                        self._power_failed(f"of {a} not looked at yet", f)
                self._power_log = log
        except (filesafe.Failed, OSError, ValueError) as f:  # (whoever watches the games goes on)
            self._power_failed("not read yet", f)

    def _save_power_log(self):
        """Each shortcut's as the game it's of now, with nobody changing that till it's saved. If another process doesn't let go, it's left for the next time."""
        self._power_dirty = 0
        try:
            with _POWER_LOG_LOCK, _power_log_turn(POWER_LOG_WAIT):
                unsure = set()
                for a in [a for a in list(self._power_log) if a.isdigit()]:
                    try:
                        self._surely_theirs(int(a))
                    except CopiesNotRead as f:
                        unsure.add(a)
                        self._power_failed(f"of {a} not saved yet", f)
                self._read_unread()  # (what isn't known isn't saved as nothing)
                log, saved = dict(self._power_log), None
                for a in [a for a in log if a.isdigit() and int(a) >= STEAM_SHORTCUT_MIN and (a in unsure or _install_known(int(a)).get("moving"))]:
                    # whose it is can't be told now, or a change of hands cut short, still to be ended: what's in the file by now is whose it's to be, and what's in memory may be the other's
                    saved = _power_log_looked() if saved is None else saved
                    del log[a]
                    if a in saved:
                        log[a] = saved[a]
                _write_power_log(log)
                self._power_dirty = int(any(log.get(a) != self._power_log.get(a) for a in unsure))  # (what's measured of it is left for the next time)
                self._power_said = {k: v for k, v in self.__dict__.get("_power_said", {}).items() if k in {f"of {a} not saved yet" for a in unsure}}
        except (filesafe.Failed, OSError, ValueError) as f:
            self._power_dirty = 1
            self._power_failed("not saved yet", f)

    def _settle_once(self, appid: int, fresh: bool = False):
        self._stop_jobs([appid])  # an AI research in progress was about the program before
        if not _POWER_LOG_LOCK.acquire(timeout=0.2):  # (this is on the event loop: a save the disk holds up isn't waited for, as in _change_hands)
            raise OSError(errno.EBUSY, "what it was measured to draw is being saved")
        try:
            _change_hands(appid, fresh)
            self._forget(int(appid))
            stood = self.__dict__.setdefault("_stood", {})
            stood.pop(int(appid), None)
            with contextlib.suppress(OSError):  # (not read now, it's looked at again: _surely_theirs)
                stood[int(appid)] = _standing(appid, sure=True)
        finally:
            _POWER_LOG_LOCK.release()

    def _settle_installs(self):
        """Every shortcut with something kept under its id: at start, before anything queued runs, and for the list of
        games. The first time, whose it is gets noted."""
        try:
            known = {int(a) for a in json.loads(INSTALLS.read_text()) if str(a).isdigit()}
        except (OSError, ValueError, TypeError):
            known = set()
        for d in (BACKUP_DIR, APPLIED_DIR, DISCOVERED_DIR, CAPTURES_DIR, OVERRIDES_DIR, USER_PROFILES_DIR):
            known |= {int(n) for n in ({f.name.split(".")[0] for f in d.iterdir()} if d.exists() else ()) if n.isdigit()}
        try:
            known |= {int(a) for a in json.loads(SESSIONS.read_text()) if str(a).isdigit()}
        except (OSError, ValueError, TypeError):
            pass
        for a in known:
            lock = self.__dict__.setdefault("_file_locks", {}).get(a)
            if a < STEAM_SHORTCUT_MIN or (lock and lock.locked()):
                continue
            try:
                self._settle_install(a)
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"What belongs to {a}'s program: {e}")

    async def _recover_pending(self, running) -> list:
        """At plugin start: writes cut short (the plugin or the console stopped) are undone for closed games, and those
        waiting for a folder (a card) are tried again. One at a time with the game's other operations. A journal of
        another live process of the plugin in this boot (a reload) is left for the game's next Optimize or Restore,
        like a running game's."""
        done = []
        games = {f.parent for f in [*BACKUP_DIR.glob("*/journal.json"), *BACKUP_DIR.glob("*/journal.waiting-*.json"), *BACKUP_DIR.glob(f"*/{UNSAID}*.json")]} \
            if BACKUP_DIR.exists() else set()
        for folder in sorted(games):
            try:
                a = int(folder.name)
                if a in running or filesafe.busy(folder / "journal.json"):
                    continue
                async with self.__dict__.setdefault("_file_locks", {}).setdefault(a, asyncio.Lock()):
                    if await asyncio.to_thread(_game_running, a):
                        continue
                    done.append((a, await asyncio.to_thread(_recover, a)))
            except Exception as e:  # noqa: BLE001  (one game's journal never stops the others')
                decky.logger.error(f"Recovering {folder.name}: {e}")
        return done

    async def _refused(self, appid: int, f: "filesafe.Failed", key: str) -> dict:
        """What's answered to who asked. It may have stopped waiting for another process because the game was opened: that's what's said. (What was queued is
        tried again, and finds out by itself.)"""
        if f.code == "busy" and not _QUEUED.get() and await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "code": "running", "error": tr(key)}
        return _failed(f)

    @_never_raises
    async def apply_graphics(self, appid: int, preset: str, seen: str | None = None, asked: dict | None = None) -> dict:
        """Apply a preset's graphics settings. Makes a backup first. A failure that needs the player's attention is
        kept as the game's incomplete application until the graphics are applied or restored. seen: what the player
        accepted (get_game's "proposals"); asked: the priority and FPS target it was accepted for. Anything else, also if it
        changes while this waits for the game to be fully closed, is refused ("proposal_changed", "moved_on") and nothing
        is written. Without them, what there is as it's asked for."""
        try:
            r = await self._apply_graphics(appid, preset, seen, asked)
        except Exception:
            await asyncio.to_thread(_op_noted, appid, "graphics", "unexpected")
            raise
        code = r.get("code")
        # ("busy" is said and not kept: the other process may have applied them by now, and what it noted is what stands)
        if not r.get("ok") and code != "busy" and (code in OP_ATTENTION or "rolled_back" in r):
            await asyncio.to_thread(_op_noted, appid, "graphics", code or "write_failed")
        return r

    @_never_raises
    async def graphics_as_asked(self, appid: int, preset: str, seen: str | None = None, asked: dict | None = None) -> dict:
        """Optimize for graphics that are as recommended already, with an earlier one still waiting: that one would be written later over whatever is
        changed since, so it goes. Refused like apply_graphics, and if anything's to be written after all. Nothing's written nor copied: "Restore my
        settings" still goes back in one step."""
        r = await self._apply_graphics(appid, preset, seen, asked, take_off=True)
        if r.get("code") == "interrupted":  # (nothing of this one's: a write that had been cut short, and can't be undone. It's told only once)
            await asyncio.to_thread(_op_noted, appid, "graphics", "interrupted")
        elif not r["ok"]:
            r.setdefault("rolled_back", True)  # (nothing of this one's was written)
        if r["ok"]:  # (an incomplete application stays noted: it may be of another priority's files, that nobody has looked at here)
            self.__dict__.get("_queue_stuck", set()).discard(int(appid))
        return r

    async def _apply_graphics(self, appid: int, preset: str, seen: str | None = None, asked: dict | None = None, take_off: bool = False) -> dict:
        if preset not in PRESETS:
            return {"ok": False, "error": tr("err.unknownPreset", preset=preset)}
        if (no := _not_its_turn(appid)):
            return no
        blind = {"ok": False, "code": "context_unknown", "error": tr("err.write.unexpected")}  # (_own_unread)
        profile = _load_profile(appid)
        if _own_unread(profile):
            return blind
        if not _allowed(profile, ((profile or {}).get("presets") or {}).get(preset)):
            return {"ok": False, "error": tr("err.noVerifiedAdapter")}
        asked = {k: asked[k] for k in ("goal", "target") if k in asked} if asked else None  # (the values, by their fingerprint)
        accepted, want, stood = _accepted_for(appid), seen or _proposal(profile, preset), {}

        def lapsed(quick: bool = False) -> dict | None:
            """What's about to be written is no longer what was accepted: asked before waiting, after, and at the write
            (_commit). quick: only what the player chose, not the values."""
            if _QUEUED.get() and _queue_id(_get_last(appid)) != _QUEUED.get():
                return {"ok": False, "code": "superseded"}
            if not _QUEUED.get() and _another_waits(appid):
                return {"ok": False, "code": "busy", "rolled_back": True, "error": tr("err.write.busy")}
            if _moved_on(appid, asked) or _accepted_for(appid) != accepted:
                return {"ok": False, "code": "moved_on", "error": tr("err.proposalChanged")}
            # The screen and the charger may change the proposal by themselves, with nobody choosing anything. What's compared
            # goes by one look (so what's written does too). A look with something unread proves no change: it waits
            code = "context_unknown"
            for _ in range(1 if quick else 5):
                with _one_look({"screen": _screen_now(), "plugged": _plugged_now()}) as at:
                    if quick:
                        same = at == stood.get("at")
                    else:
                        now = _load_profile(appid)  # (the one that's written, if it's the same)
                        if _own_unread(now):
                            return blind
                        same = _proposal(now, preset) == want
                if same:
                    if not quick:
                        if not _allowed(now, ((now or {}).get("presets") or {}).get(preset)):  # the same values, and what let them be written is gone
                            return {"ok": False, "error": tr("err.noVerifiedAdapter")}
                        stood.update(at=at, profile=now)
                    return None
                if None not in at.values() and (not quick or None not in stood["at"].values()):
                    code = "proposal_changed"
                    break
            return {"ok": False, "code": code, "error": tr("err.proposalChanged")}
        if (no := lapsed()):
            return no
        if not await self._wait_closed(appid):
            return {"ok": False, "code": "running", "error": tr("err.closeGameToApply")}
        if (no := lapsed()):
            return no
        # As it is now: closing, the game may have written its window or resolution. The very one that was looked at
        profile = stood["profile"]
        try:
            r = await asyncio.to_thread(_recover, appid)
        except filesafe.Failed as f:
            return await self._refused(appid, f, "err.closeGameToApply")
        if r and not r["rolled_back"] and not r["waiting"]:
            return {"ok": False, "code": "interrupted", "rolled_back": False, "error": tr("err.write.interrupted")}
        if take_off:
            return await asyncio.to_thread(_take_off, appid, profile["presets"].get(preset) or {}, lapsed)
        game_sets = set((_get_last(appid) or {}).get("game_sets") or [])
        every = (profile["presets"].get(preset) or {}).get("files") or []
        changes = [c for c in every if _gkey(c) not in game_sets]
        if not changes:
            return {"ok": False, "error": tr("err.allSetByGame" if every else "err.presetNoFiles")}

        # Group by file and compute the new contents before writing anything
        by_file: dict[Path, list] = {}
        for c in changes:
            by_file.setdefault(_expand(c["file"], appid), []).append(c)
        if await asyncio.to_thread(filesafe.one_file, by_file):
            # each path's contents would be worked out from the same text, apart: one would undo the other
            return {"ok": False, "code": "same_file", "rolled_back": True, "error": tr("err.write.same_file")}
        new_contents, was = {}, {}
        try:
            for path, cs in by_file.items():
                if not path.exists() and not all(c.get("create") for c in cs):
                    return {"ok": False, "code": "file_missing", "error": tr("err.fileMissingOpenOnce", name=path.name)}
                raw = _own_text(appid, cs[0]["file"], raw=True)  # (what's written is worked out from it)
                if raw is None:
                    if path.exists() or not all(c.get("create") for c in cs):  # gone for a moment: it isn't a new one to be made
                        return {"ok": False, "code": "file_missing", "rolled_back": True, "error": tr("err.fileMissingOpenOnce", name=path.name)}
                    was[path], raw = None, ""
                else:
                    was[path] = raw.encode("utf-8", "surrogateescape")
                # Keep the original line endings (Windows games use CRLF)
                nl = "\r\n" if "\r\n" in raw else "\n"
                text = raw.replace("\r\n", "\n")
                for c in cs:
                    text = SETTERS[c["format"]](text, c["key"], c["value"])
                new_contents[path] = text.replace("\n", nl) if nl != "\n" else text
        except _NotItsOwn:
            return {"ok": False, "code": "outside", "rolled_back": True, "error": tr("err.write.outside")}
        except Exception as e:
            return {"ok": False, "code": "prepare_failed", "error": tr("err.prepareFailed", error=e)}
        # A file found by searching that looks like a default, template or backup copy is never written, unless the
        # game was seen writing it (learning) or a checked profile names it
        spec = profile.get("capture") or {}
        sc = await asyncio.to_thread(_search_scope, appid)
        if not all(_own_file(p, sc) for p in new_contents):
            return {"ok": False, "code": "outside", "rolled_back": True, "error": tr("err.write.outside")}
        if not profile.get("adapter_verified") and spec.get("method") not in ("aprendizaje", "manual") and any(
                discovery.save_at(p, sc["prefix"], sc["install"], sc["native"])
                and p not in sc["hints"].get("exact", ()) for p in new_contents):
            return {"ok": False, "code": "template", "rolled_back": True, "error": tr("err.write.template")}
        if not profile.get("adapter_verified") and not _seen_in_use(spec) and any(
                spec.get("template") and str(p) == str(_expand(spec["file"], appid))
                or discovery.template_at(p, sc["prefix"], sc["install"], sc["native"]) for p in new_contents):
            return {"ok": False, "code": "template", "rolled_back": True, "error": tr("err.write.template")}

        # Write all or nothing, checking once more that the game didn't start meanwhile
        if await asyncio.to_thread(_game_running, appid) or appid in getattr(self, "_watch_active", set()):
            return {"ok": False, "code": "running", "error": tr("err.closeGameToApply")}
        targets = {path: text.encode("utf-8", errors="surrogateescape") for path, text in new_contents.items()}

        situ, why = _situation(), []

        def stops(quick):
            if (no := lapsed(quick)):
                why.append(no)
            return bool(no)

        try:
            _hold_auto(appid, preset, _operated_for(appid))
        except OSError as e:
            if e.errno != errno.EBUSY and not isinstance(e, NotKnown):
                raise
            return await self._refused(appid, filesafe.Failed("busy", str(e)), "err.closeGameToApply")
        like, at_fps = (((profile or {}).get("presets") or {}).get(preset) or {}).get("like"), _game_fps(appid, preset)

        def record():  # (called in the records' turn)
            last = _to_change(_last_file(appid))  # (not to be read isn't empty: it'd be written over)
            prefs = dict(last.get("situ") or {})
            prefs[situ] = preset  # what you pick in each situation is your preference for it
            if (mine := _QUEUED.get() or _REPLACES.get()) and _queue_id(last) == mine:
                # no longer queued in the same step as it's written: cut short right after, it isn't written twice (the
                # second copy would hold what the first one wrote). Asked for with one still waiting, it takes its place: that
                # one would be written later, over whatever has changed since. One queued as this is written stays
                last = {**last, **NO_QUEUE, "gfx_waits": None}
            return {_applied_file(appid): {"preset": preset, "at": time.time(), "known": {},
                                           "changes": [{**{k: c[k] for k in ("file", "format", "key", "value")},
                                                        "label": c.get("setting") or c.get("label") or c["key"]}
                                                       for c in changes]},
                    _last_file(appid): {**last, "preset": preset, "at": time.strftime("%d/%m %H:%M"),
                                        "gfx_from": _gfx_noted(appid, last, optimal.GOAL_OF_PRESET.get(preset, preset), like, at_fps),
                                        "total": len(changes), "verified": None, "situation": situ, "situ": prefs}}
        try:
            stamp = await asyncio.to_thread(_commit, appid, targets, "optimize", preset, None, record, None, stops, was,
                                            {str(p): [_gkey(c) for c in cs] for p, cs in by_file.items()})
        except filesafe.Failed as f:
            return why[-1] if f.code == "lapsed" else await self._refused(appid, f, "err.closeGameToApply")
        if _op_half(appid):  # what an earlier write left halfway, if this one puts it right (with none, no turn's waited for). While there's any other file, the mark stays (_op_set)
            as_asked = {_gkey(c) for c in every}  # (with those the game sets itself: they're its own)
            await asyncio.to_thread(_op_noted, appid, "graphics", None, lambda half: _still_half(half, wrote=as_asked))
        try:
            _prune_backups(appid)  # only once the new copy, the write and its record are in place
        except Exception as e:  # noqa: BLE001  (housekeeping: the write stands)
            decky.logger.error(f"Pruning copies of {appid}: {e}")
        decky.logger.info(f"Applied preset {preset} to {appid} ({len(changes)} settings in {len(new_contents)} files)")
        await asyncio.to_thread(_op_noted, appid, "graphics")  # applied: no longer left to do
        if (now := _get_last(appid)) is not None and not now.get("gfx_pending"):  # (not to be read: one may be waiting)
            self.__dict__.get("_queue_stuck", set()).discard(int(appid))  # (nor does the next one queued start as one that waits)
        return {"ok": True, "backup": stamp, "files": len(new_contents)}

    def _forget_optimize(self, appid: int) -> dict:
        """After a restore, the game's records ({path: content or None}, for _commit): what the Optimize did goes;
        what SweetSpot learned about the game (which files it uses, which settings it sets itself) and the goal stay.
        Called in the records' turn."""
        last = _to_change(_last_file(appid))
        keep = {k: v for k, v in last.items() if k not in
            ("preset", "at", "total", "verified", "situation", "confidence", "checked_at", "fps_cap", *NO_QUEUE,
             "panel", "gfx_from")}
        return {_last_file(appid): keep, _applied_file(appid): None}

    async def _restore(self, appid: int, stamp: str, drop: bool) -> dict:
        """Put a copy back, after copying the current settings (so a restore can be undone). drop: remove the
        restored copy afterwards (never the oldest one, the original settings)."""
        if not await self._wait_closed(appid):
            return {"ok": False, "error": tr("err.closeGameToRestore")}
        try:
            await asyncio.to_thread(_recover, appid)  # if it can't be undone, going back to a copy is the way out
        except filesafe.Failed as f:
            return await self._refused(appid, f, "err.closeGameToRestore")
        if _journal(appid).exists() and (no := _not_its_turn(appid)):
            return no  # an interrupted write is still to be undone, and it waits too
        stamps = _stamps(appid)
        if stamp not in stamps:
            return {"ok": False, "error": tr("err.noBackups")}
        if not await asyncio.to_thread(_copy_ok, appid, stamp):
            return {"ok": False, "error": tr("err.copyUnusable")}
        src = BACKUP_DIR / str(appid) / stamp
        targets = {Path(e["path"]): (src / e["backup"] if e.get("existed") else None)
                   for e in _manifest(appid, stamp).get("files", [])}
        where = _copy_where(appid, stamp)
        if not all(_target_ok(appid, p, where[str(p)]) for p in targets):  # its folder leads elsewhere now
            return _not_its_turn(appid) or {"ok": False, "code": "outside", "rolled_back": True, "error": tr(_elsewhere_now(appid, where))}
        # a copy that names one file by two paths (taken before that was refused, or linked since): put back once if it's the same
        targets = await asyncio.to_thread(filesafe.once, targets)
        # pressing twice adds no duplicate: the newest copy already holds the current files
        same = await asyncio.to_thread(_same_as_copy, appid, stamps[-1], list(targets))
        try:
            await asyncio.to_thread(_commit, appid, targets, "restore", None, stamps[-1] if same else None,
                                    lambda: self._forget_optimize(appid), where)
        except filesafe.Failed as f:
            return await self._refused(appid, f, "err.closeGameToRestore")
        try:  # housekeeping, once the restore is recorded: the restore stands
            if drop and stamp != stamps[0]:
                shutil.rmtree(BACKUP_DIR / str(appid) / stamp, ignore_errors=True)
            _prune_backups(appid, protect=None if drop else stamp)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Pruning copies of {appid}: {e}")
        decky.logger.info(f"Restored backup {stamp} of {appid}")
        # back to the player's settings: nothing left half done, but for a file this copy hasn't, or has as it was left
        await asyncio.to_thread(_op_noted, appid, None, None, lambda half: _still_half(half, back=(stamp, {str(p) for p in targets})))
        with contextlib.suppress(_AnothersGame):  # (inside an order. It's restored all the same, and whoever's there now had its own noted as its data changed hands)
            _if_it_can(appid, _obs_stale, _operated_for(appid))
        return {"ok": True, "restored": stamp}

    @_never_raises
    async def restore_backup(self, appid: int, stamp: str) -> dict:
        """Restore one copy from the list under "Advanced". No copy is removed; the goal is kept."""
        return await self._restore(int(appid), stamp, drop=False)

    @_never_raises
    async def restore_last(self, appid: int) -> dict:
        """"Restore my settings": back to the copy taken right before the most recent Optimize, which then goes
        (the oldest copy, the original settings, always stays). The goal is kept; the frontend removes the FPS
        limit."""
        appid = int(appid)
        if not await self._wait_closed(appid):
            return {"ok": False, "error": tr("err.closeGameToRestore")}
        try:
            await asyncio.to_thread(_recover, appid)  # an interrupted Optimize's own copy goes once it's undone
        except filesafe.Failed as f:
            return await self._refused(appid, f, "err.closeGameToRestore")
        opt = [s for s in _stamps(appid) if (_manifest(appid, s).get("kind") or "optimize") == "optimize"]
        if not opt:
            return {"ok": False, "error": tr("err.noBackups")}
        return await self._restore(appid, opt[-1], drop=True)

    async def capture_preset(self, appid: int, preset: str) -> dict:
        """Save the game's current graphics settings as a preset."""
        if preset not in PRESETS:
            return {"ok": False, "error": tr("err.unknownPreset", preset=preset)}
        if (no := _not_its_turn(appid)):
            return no
        owner = _standing(appid)
        profile = _load_profile(appid)
        spec = (profile or {}).get("capture")
        if not spec:
            return {"ok": False, "error": tr("err.captureUnsupported")}
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": tr("err.closeGameFirst")}
        if (no := _changed_since(appid, owner)):
            return no
        path = _expand(spec["file"], appid)
        if not path.exists():
            return {"ok": False, "error": tr("err.fileMissing", name=path.name)}
        try:
            text = _own_text(appid, spec["file"])
        except _NotItsOwn:
            return {"ok": False, "code": "outside", "error": tr("err.write.outside")}
        if text is None:
            return {"ok": False, "error": tr("err.fileMissing", name=path.name)}
        get = GETTERS[spec["format"]]
        files = []
        for key in spec["keys"]:
            try:
                val = get(text, key)
                if spec["format"] == "options" and not discovery.settable(text, key):
                    continue
            except Exception:
                val = None
            if val is not None:
                files.append({"file": spec["file"], "format": spec["format"], "key": key, "value": val})
        if not files:
            return {"ok": False, "error": tr("err.noSettingsInFile")}
        _change_own(CAPTURES_DIR / f"{appid}.json", lambda caps: caps.update({preset: {"captured_at": time.strftime("%Y-%m-%d %H:%M"), "files": files}}))
        decky.logger.info(f"Captured preset {preset} of {appid}: {len(files)} values")
        return {"ok": True, "count": len(files)}

    async def learn_start(self, appid: int) -> dict:
        """Learning mode: save a snapshot before the user changes the graphics."""
        if (no := _not_its_turn(appid)):
            return no
        owner = _standing(appid)
        sc = await asyncio.to_thread(_search_scope, appid)
        if not sc["prefix"].exists() and not sc["is_native"]:
            return {"ok": False, "error": tr("err.noPrefix")}
        snap = await asyncio.to_thread(discovery.snapshot, sc["prefix"], sc["install"], sc["native"])
        if (no := _changed_since(appid, owner)):
            return no
        LEARN_DIR.mkdir(parents=True, exist_ok=True)
        (LEARN_DIR / f"{appid}.json").write_text(json.dumps(snap))
        return {"ok": True, "files": len(snap["files"])}

    async def learn_finish(self, appid: int) -> dict:
        f = LEARN_DIR / f"{appid}.json"
        if not f.exists():
            return {"ok": False, "error": tr("err.learnNotStarted")}
        if (no := _not_its_turn(appid)):
            return no
        owner = _standing(appid)
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": tr("err.closeGameFirst")}
        if (no := _changed_since(appid, owner)):
            return no
        before = json.loads(f.read_text())
        sc = await asyncio.to_thread(_search_scope, appid)
        res = await asyncio.to_thread(discovery.learn, before, sc["prefix"], sc["install"], False, sc["native"])
        if (no := _changed_since(appid, owner)):
            return no
        f.unlink()
        if not res:
            return {"ok": False, "error": tr("err.learnNothing")}
        why = {}
        best = discovery.pick_observed(res, why, passive=False)
        if not best:  # several copies changed alike: the order they're listed in never decides
            return {"ok": False, "code": "ambiguous", "error": tr("err.learnAmbiguous")}
        spec = _save_discovered(appid, best, "aprendizaje")
        return {"ok": True, "file": spec["file"], "count": len(spec["keys"])}

    async def learn_cancel(self, appid: int) -> dict:
        (LEARN_DIR / f"{appid}.json").unlink(missing_ok=True)
        return {"ok": True}

    async def forget_detection(self, appid: int) -> dict:
        """Search again. For a shortcut whose options may open another game now, it's also the player's word to start
        over with them: what was kept is put away, and comes back if the options are as they were."""
        if _unconfirmed(appid):
            async with self.__dict__.setdefault("_file_locks", {}).setdefault(int(appid), asyncio.Lock()):
                if _ORDERED.get():
                    self._settle_install(appid)  # (its turn took a while)
                    _ordered_for(appid)
                if _unconfirmed(appid):
                    if _owner(appid, sure=True).get("real"):
                        self._settle_once(int(appid), fresh=True)
                    else:  # two accounts, and nothing is anyone's yet: the player says it's one game
                        _install_note(appid, **{k: v for k, v in _who(appid).items() if k != "mixed"})
        (DISCOVERED_DIR / f"{appid}.json").unlink(missing_ok=True)
        return {"ok": True}

    async def get_editor(self, appid: int, preset: str) -> list:
        """Profile settings with their options, for the panel editor."""
        return await asyncio.to_thread(_editor_rows, appid, preset)

    async def set_override(self, appid: int, preset: str, key: str, value) -> dict:
        _change_own(OVERRIDES_DIR / f"{appid}.json", lambda data: data.setdefault(preset, {}).update({key: value}))
        return {"ok": True}

    async def clear_overrides(self, appid: int, preset: str) -> dict:
        _change_own(OVERRIDES_DIR / f"{appid}.json", lambda data: data.pop(preset, None))
        return {"ok": True}

    async def clear_capture(self, appid: int, preset: str) -> dict:
        _change_own(CAPTURES_DIR / f"{appid}.json", lambda caps: caps.pop(preset, None))
        return {"ok": True}

    async def get_tdp_pending(self) -> dict:
        """TDPs chosen here, to be saved into Power Control when each game starts."""
        with _PDC_LOCK:
            d = self._pdc_read()  # (raises when it can't be read: the panel keeps going without it)
        try:
            out = {}
            for a, v in d.items():
                e = v if isinstance(v, dict) else {}
                if a.isdigit() and _undecided(int(a), e.get("for"), e.get("watts"), e.get("fps")):
                    out[a] = {**e, "undecided": True}  # it goes on waiting, and isn't to be written yet
                    if int(a) in getattr(self, "_sessions", {}):
                        self.__dict__.setdefault("_undecided", set()).add(int(a))
                elif not (a.isdigit() and (_not_its_turn(int(a)) or _limit_obsolete(int(a), "watts", e.get("for"), e.get("watts"), e.get("fps")))):
                    out[a] = v
            return out
        except Exception:
            return {}

    async def tdp_pending_shown(self, appid: int) -> dict | None:
        """This game's in get_tdp_pending."""
        return (await self.get_tdp_pending()).get(str(appid))

    async def set_tdp_pending(self, appid: int, key: str | None = None, watts: int | None = None,
                              fps: int | None = None, asked: dict | None = None):
        """fps != None → Auto-TDP with that target (watts = initial TDP); otherwise fixed TDP. asked: as set_fps_cap."""
        if watts is not None and _moved_on(int(appid), asked):
            return False
        try:
            with _PDC_LOCK:
                d = self._set_tdp_pending(appid, key, watts, fps, (asked or {}).get("over"))
                return d if _PDC_DISK["safe"] else "unknown"  # it's there, and a power cut could still undo it
        except (OSError, ValueError) as e:
            decky.logger.error(f"What waits for Power Control, {appid}: {e}")
            return False  # not kept, and what every game had is as it was

    @staticmethod
    def _pdc_read() -> dict:
        """What waits for Power Control, every game's. Only a file that isn't there is nothing waiting: one that can't be read
        raises (OSError, ValueError), so nobody takes it for empty nor writes over the other games' orders."""
        try:
            d = json.loads(PDC_PENDING.read_text())
        except FileNotFoundError:
            return {}
        if not isinstance(d, dict):
            raise ValueError("pdc_pending.json: not a list of games")
        return d

    @staticmethod
    def _pdc_write(d: dict):
        """An order removed must not come back after a power cut: whoever needs that sure asks _pdc_settle."""
        PDC_PENDING.parent.mkdir(parents=True, exist_ok=True)
        tmp = PDC_PENDING.with_name(PDC_PENDING.name + ".tmp")
        with open(tmp, "w") as f:
            f.write(json.dumps(d, indent=2))
            f.flush()
            os.fsync(f.fileno())
        _PDC_DISK["safe"] = False
        os.replace(tmp, PDC_PENDING)
        try:
            Plugin._pdc_settle()
        except OSError as e:
            decky.logger.error(f"pdc_pending.json is written, but a power cut could still undo it: {e}")

    @staticmethod
    def _pdc_settle():
        """What the file says now (an order that's gone, too) is on the disk for good. Raises OSError while it can't be made sure
        of, and it's tried again the next time it's asked."""
        if _PDC_DISK["safe"]:
            return
        for path in (PDC_PENDING, PDC_PENDING.parent):
            try:
                fd = os.open(path, os.O_RDONLY)
            except FileNotFoundError:
                continue
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        _PDC_DISK["safe"] = True

    @staticmethod
    def _pdc_heal():
        """At start: a file cut halfway by an earlier version (it wasn't written in one go) is set aside whole, or nothing could
        wait for Power Control again. One that can't be read for another reason is left as it is."""
        try:
            with _PDC_LOCK:
                Plugin._pdc_read()
        except ValueError as e:
            aside = PDC_PENDING.with_name(f"{PDC_PENDING.name}.damaged-{time.strftime('%Y%m%d-%H%M%S')}")
            os.replace(PDC_PENDING, aside)
            decky.logger.error(f"What waited for Power Control can't be read ({e}): kept in {aside.name}")
        except OSError as e:
            decky.logger.error(f"What waits for Power Control: {e}")

    async def tdp_pending_entry(self, appid: int) -> dict | None:
        """What waits for Power Control for this game, whatever it was accepted for, to be named in tdp_pending_done. Raises
        when it can't be read, or what it says could still be undone by a power cut: that isn't "nothing"."""
        with _PDC_LOCK:
            self._pdc_settle()
            return self._pdc_read().get(str(appid))

    @staticmethod
    def _same_order(a, b) -> bool:
        """The very same request, whole ("tried" is a note on it: noted meanwhile, it's still that one)."""
        def order(x):
            return {k: v for k, v in x.items() if k != "tried"} if isinstance(x, dict) and x else None
        return order(a) is not None and order(a) == order(b)

    async def tdp_pending_done(self, appid: int, entry: dict) -> bool:
        """That very request is over (written and read back, or about to be replaced by one written at once). One accepted since
        isn't touched. → whether it was still the one waiting. Raises if it couldn't be read, or removed for good."""
        with _PDC_LOCK:
            d = self._pdc_read()
            if not self._same_order(d.get(str(appid)), entry):
                self._pdc_settle()
                return False
            _obs_stale(int(appid))  # written to Panel de Control: the limit seen before is old
            note, goal = entry.get("for") or {}, _game_goal(int(appid))
            if note.get("goal") in (None, goal) and note.get("target") in (None, _game_fps(int(appid), goal)):
                # what it says of an earlier version's order (its target in use, its limit kept) isn't lost with it
                _hold_auto(int(appid), goal)
                if entry.get("watts") and not entry.get("fps"):
                    _mark_watts(int(appid), int(entry["watts"]))
            d.pop(str(appid))
            self._pdc_write(d)
            self._pdc_settle()
            return True

    async def tdp_pending_tried(self, appid: int, entry: dict) -> bool:
        """That very request was handed over and isn't seen in force: it stays for the next launch, and with the game open
        the power limit is offered again."""
        with _PDC_LOCK:
            d = self._pdc_read()
            if not self._same_order(d.get(str(appid)), entry):
                return False
            d[str(appid)] = {**entry, "tried": True}
            self._pdc_write(d)
            return True

    def _set_tdp_pending(self, appid: int, key, watts, fps, over=None) -> dict:
        d = self._pdc_read()
        if watts is not None:
            _hold_auto(int(appid), _game_goal(int(appid)))
            _mark_watts(int(appid), int(watts))
        if watts is None:
            if str(appid) in d:
                _obs_stale(int(appid))  # written to Panel de Control (or dropped): the limit seen before is old
            d.pop(str(appid), None)
        else:
            d[str(appid)] = {"key": key or str(appid), "watts": int(watts), "fps": int(fps) if fps else None,
                              "for": {**_accepted_watts(int(appid)), **({"over": over} if over else {})}, "req": secrets.token_hex(8)}
        self._pdc_write(d)
        return d

    async def save_launch_original(self, appid: int, original: str) -> bool:
        """Save the original launch options (first time only)."""
        f = BACKUP_DIR / str(appid) / "launch_original.txt"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            _write_own(f, original)  # (cut short, it'd say that there were none)
        return True

    async def launch_original(self, appid: int) -> dict | None:
        """The saved original launch options, that stay: {"text", "id": which copy it is}, or None if there's none."""
        return _launch_copy(appid)

    async def drop_launch_original(self, appid: int, which: str) -> bool:
        """They're back in Steam: that copy goes, and no other that has taken its place. True: it's gone by this."""
        if (_launch_copy(appid) or {}).get("id") != which:
            return False
        (BACKUP_DIR / str(appid) / "launch_original.txt").unlink()
        return True

    async def has_launch_original(self, appid: int) -> bool:
        return (BACKUP_DIR / str(appid) / "launch_original.txt").exists()

    async def list_custom_tools(self) -> list:
        """Custom Protons (GE, etc.) installed in compatibilitytools.d."""
        out = []
        d = STEAM / "compatibilitytools.d"
        for vdf in d.glob("*/compatibilitytool.vdf") if d.exists() else []:
            m = re.search(r'"compat_tools"\s*\{\s*"([^"]+)"', vdf.read_text(errors="ignore"))
            name = m.group(1) if m else vdf.parent.name
            if "proton" in name.lower():
                out.append(name)
        return sorted(out)

    async def list_profiles(self) -> list:
        out = []
        for d in (PROFILES_DIR, USER_PROFILES_DIR):
            for f in d.glob("*.json") if d.exists() else []:
                try:
                    p = json.loads(f.read_text(encoding="utf-8"))
                    out.append({"appid": p.get("appid"), "name": p.get("name")})
                except (OSError, json.JSONDecodeError):
                    pass
        return out

    # ----------------------------------------------------------- watcher
    async def _watch(self):
        """Detect game start and exit to learn their settings without user action."""
        active, gone = set(), {}
        while True:
            try:
                if getattr(self, "_sessions", None) and self._power_backend() == "helper":
                    await asyncio.to_thread(self._power_watch)
                marks, starts = {}, {}
                now = await asyncio.to_thread(_running_appids, marks, starts)
                self._starts = starts
                for a, m in marks.items():
                    ses = getattr(self, "_sessions", {}).get(a)
                    if ses is not None:
                        ses.setdefault("marks", set()).update(m)
                self._running_now = now
                if self._base_held and not now and not getattr(self, "_sessions", {}):
                    await asyncio.to_thread(self._native_restore)  # the system may take it again (plugged in)
                if now:
                    await asyncio.to_thread(self._sample_power, now)
                    await asyncio.to_thread(self._trial_tick, now)
                for a in now - active:
                    await self._on_start(a)
                for a in now:
                    if a != self._learning_app():
                        await asyncio.to_thread(self._watch_graphics, a)
                for a in now & active:
                    self._still_that_launch(a)
                for a in active - now:
                    gone.setdefault(a, time.monotonic())
                for a in list(gone):
                    if a in now:
                        del gone[a]
                        self._still_that_launch(a, gone=True)
                    elif time.monotonic() - gone[a] >= 10:  # grace period for Wine to save and exit
                        del gone[a]
                        await self._on_exit(a)
                active = now | set(gone)
                self._watch_active = active
                self._watch_ticked = True
            except asyncio.CancelledError:
                raise
            except Exception as e:
                decky.logger.error(f"Watcher: {e}")
            await asyncio.sleep(5)

    def _sample_power(self, running: set):
        """While a game runs on battery, accumulate the real battery drain for its profile."""
        owner = None  # (whose it is, before anything's measured)
        with contextlib.suppress(OSError):
            owner = _standing(next(iter(running)), sure=True) if len(running) == 1 else ""
        if len(running) == 1:
            ses = getattr(self, "_sessions", {}).get(next(iter(running)))
            w = _apu_watts()
            if ses is not None and w and "apu_t" in ses:
                ses["apu_t"].append([round(_played(ses)), round(w, 2)])  # a trial's window starts at its own time
            if ses is not None and w and _played(ses) >= WARMUP_S:
                ses["apu_s"] += w
                ses["apu_n"] += 1
                g = sensors.gpu_busy()
                if g is not None:
                    ses["gpu_s"] = ses.get("gpu_s", 0.0) + g
                    ses["gpu_n"] = ses.get("gpu_n", 0) + 1
                t = _apu_temp()
                if t:
                    ses["t_s"] = ses.get("t_s", 0.0) + t
                    ses["t_n"] = ses.get("t_n", 0) + 1
                    ses["t_max"] = max(ses.get("t_max", 0.0), t)
        b = _battery()
        plug = _plugged_now(b)
        for a in running:
            if a in self.__dict__.get("_undecided", ()) and plug is not None and _screen_now() is not None:
                self._undecided.discard(a)
                self._hand_over(a)  # what waited to know where it's being played
        for a in running:  # plugged in at any moment: the session's battery drain isn't a measurement
            s_ = getattr(self, "_sessions", {}).get(a)
            if s_ is not None and b["status"] != "Discharging":
                s_["plugged_any"] = True
            if s_ is not None:
                self._note_ctx(a, plugged=plug)  # plugged in or out mid-game
            if s_ is not None:
                self._note_ctx(a, screen=(at := _screen_now()))  # docked or undocked: another resolution
                if "ctx0" in s_:  # not read for a moment while playing: it may have changed meanwhile, and nobody saw it
                    s_["lost"] = sorted({*s_.get("lost", []), *(["plugged"] if plug is None else []),
                                         *(["screen"] if at is None else [])})
        if len(running) == 1:
            ses = getattr(self, "_sessions", {}).get(next(iter(running)))
            if ses is not None and "ctx0" not in ses and _played(ses) >= WARMUP_S and not _read_unseen(ses):
                # the session's context once Steam has written the game's profile and the game left its menus
                try:
                    ses["ctx0"] = self._played_ctx(next(iter(running)))
                except Exception as e:  # noqa: BLE001  (tried again at the next sample)
                    decky.logger.error(f"Session context {next(iter(running))}: {e}")
                else:
                    ses["whole0"] = self._whole(next(iter(running)))
        for a in running:  # past its menus and what it's played with couldn't be noted: with another game open, or it failed
            s_ = getattr(self, "_sessions", {}).get(a)
            if s_ is not None and "ctx0" not in s_ and _played(s_) >= WARMUP_S:
                s_["unseen"] = True
        if b["status"] != "Discharging" or not b["power_w"] or len(running) != 1:
            return
        appid = next(iter(running))
        if _not_its_turn(appid):
            return  # what's played may be another game
        if getattr(self, "_power_log", None) is None:
            self._load_power_log()
        with _POWER_LOG_LOCK:
            try:
                if getattr(self, "_power_log", None) is None or owner is None or owner != _standing(appid, sure=True):
                    return  # not read yet; or it's another game's since this was measured, or that isn't known
                self._surely_theirs(appid)
            except OSError as f:
                self._power_failed(f"of {appid} not looked at yet", f)
                return
            if not self._read_again() and str(appid) in self._power_unread:
                return
            preset = (_get_last(appid) or {}).get("preset") or "sin_perfil"
            by = self._power_log.get(str(appid), {})
            e = by.get(preset, {"secs": 0, "wh": 0.0}) if isinstance(by, dict) else None
            if not isinstance(e, dict) or not all(isinstance(e.get(k), (int, float)) for k in ("secs", "wh")):
                self._power_failed(f"of {appid} left as it is", "it isn't as it's written")
                return
            self._power_log.setdefault(str(appid), {})[preset] = e
            dt = 5  # watcher period
            e["secs"] += dt
            e["wh"] = round(e["wh"] + b["power_w"] * dt / 3600, 4)
            e["at"] = time.strftime("%Y-%m-%d")
            self._power_dirty = getattr(self, "_power_dirty", 0) + 1
        if self._power_dirty >= 12:  # save every minute
            self._save_power_log()

    async def set_session_tool(self, appid: int, tool: str, launch: str) -> bool:
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None:
            ses["tool"], ses["launch"] = tool or "", launch or ""
        return True

    def _check_crash(self, appid: int):
        ses = getattr(self, "_sessions", {}).get(appid)
        if not ses:
            return None
        dur = _played(ses)
        reasons = list(dict.fromkeys(tr(CRASH_PROCS[k]) for k in sorted(ses.get("marks", ()))))
        why = _engine_crash(appid, ses["t0"])
        if why:
            reasons.append(why)
        try:
            d = json.loads(CRASHES.read_text())
        except Exception:
            d = {}
        g = d.setdefault(str(appid), {"history": [], "works": None})
        prev = g["history"][-1] if g["history"] else None
        short = dur < SHORT_S
        if short and not reasons and prev and prev.get("short") and not prev.get("reasons"):
            reasons.append(tr("crash.shortTwice", s=round(dur)))
        rec = {"at": time.strftime("%Y-%m-%d %H:%M"), "dur": round(dur), "tool": ses.get("tool"),
               "launch": ses.get("launch"), "short": short, "reasons": reasons}
        g["history"] = (g["history"] + [rec])[-20:]
        if dur >= STABLE_S and not reasons and ses.get("tool") is not None:
            g["works"] = {"tool": ses["tool"], "min": round(dur / 60), "at": rec["at"]}
        CRASHES.write_text(json.dumps(d, indent=1, ensure_ascii=False))
        if reasons:
            decky.logger.warning(f"Unexpected exit {appid}: {rec}")
            return rec
        return None

    async def get_crashes(self, appid: int) -> dict:
        try:
            g = json.loads(CRASHES.read_text()).get(str(appid))
        except Exception:
            g = None
        g = g or {"history": [], "works": None}
        bad: dict = {}
        for r in g["history"]:
            if r.get("reasons"):
                bad[r.get("tool") or ""] = bad.get(r.get("tool") or "", 0) + 1
        last = g["history"][-1] if g["history"] else None
        return {"last": last, "works": g["works"], "bad_tools": bad, "history": g["history"][-5:]}

    async def add_fps(self, appid: int, avg: float, low: float, n: int, source: str | None = None) -> bool:
        """One FPS reading for the current session: its average, its slowest half-second and how many of them it had
        (performance.py says what that can and can't tell). source: who read it, "gamescope" or "panel" (Power Control);
        a panel from before doesn't say."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None or n < 4 or avg <= 0:
            return False
        ses["fps"].append([round(avg, 1), round(low, 1), int(n), round(_played(ses)),
                           source if source in ("gamescope", "panel") else None, round(_asleep(ses))])
        return True

    # ----- Own TDP
    def _power_backend(self) -> str | None:
        """Who sets the power limit when Power Control (Panel de Control) isn't on: SteamOS Manager first, then
        SweetSpot's own helper (ROG Ally). Checked once; None when there's neither."""
        # SteamOS Manager may not be up yet when the plugin loads: anything but it is checked again after a minute
        if getattr(self, "_pb", None) != "steamos-manager" and time.monotonic() >= getattr(self, "_pb_at", 0):
            pb = "steamos-manager" if _som_get() is not None else \
                "helper" if _TDP_HELPER is not None and _TDP_HELPER.poll() is None else None
            if pb != getattr(self, "_pb", "?"):
                decky.logger.info(f"Power limit backend: {pb}")
            self._pb, self._pb_at = pb, time.monotonic() + 60
        return self._pb

    def _native_ok(self) -> bool:
        return self._power_backend() is not None and not _panel_active()

    def _power_read(self) -> dict:
        """{current, min, max} of the power limit, in W."""
        if self._power_backend() == "steamos-manager":
            return {"current": _som_get(), "min": _som_get("TdpLimitMin"), "max": _som_get("TdpLimitMax")}
        st = _helper("get")
        return {"current": st.get("pl1"), "min": st.get("min"), "max": st.get("max")} if st.get("ok") else {}

    def _power_range(self) -> tuple | None:
        """(lowest, highest) limit the system takes now; None when it doesn't say."""
        if self._power_backend() == "steamos-manager":
            lo, hi = _som_get("TdpLimitMin"), _som_get("TdpLimitMax")
        else:
            st = _helper("get")
            lo, hi = (st.get("min"), st.get("max")) if st.get("ok") else (None, None)
        return (int(lo), int(hi)) if lo is not None and hi is not None and int(lo) <= int(hi) else None

    def _steam_emit(self, appid: int, data: dict):
        """Ask the frontend to write a game's limits into Steam's own settings (src/steamperf.ts). Any thread."""
        loop = getattr(self, "_loop", None)
        if loop is not None:
            asyncio.run_coroutine_threadsafe(decky.emit("ally_event", "steam_perf", int(appid), json.dumps(data)), loop)

    def _wants(self, appid: int, ses: dict | None) -> int | None:
        """The limit of its own that an open game is to have now; None: none, its session is over or another one's since, or the player changed it outside."""
        if ses is None or getattr(self, "_sessions", {}).get(int(appid)) is not ses or ses.get("closing") or ses.get("power_user"):
            return None
        return ses.get("power_w")

    @_console_turn
    def _put_limit(self, appid: int, ses: dict, watts: int) -> bool:
        """Writes it if, with the console's turn, it's still what that session wants. If not, whoever changed it writes theirs after. In a thread."""
        n = ses.get("power_n", 0)
        self._written_for = ses["owner"] if "owner" in ses else _standing(appid)  # (whose session it is: the console's turn is this one's till it's written)
        if self._wants(appid, ses) != int(watts):
            return False
        try:
            return self._native_write(int(watts), int(appid))
        finally:
            self._written_for = None
            ses["power_tried"] = n  # from here, what's there that isn't this is somebody else's (_power_watch)

    @staticmethod
    def _accept_now(ses: dict, watts: int | None):
        """The session's limit from now on, by the player's word, whatever was there. With _LIMIT_LOCK."""
        ses.update(power_w=watts, power_user=False, power_n=ses.get("power_n", 0) + 1)

    @_console_turn
    def _native_write(self, watts: int, appid: int) -> bool:
        """SweetSpot's helper only. (With SteamOS Manager the value goes into the game's Steam profile instead:
        _steam_want. Set outside Steam it would be overwritten a few seconds into the game.)"""
        if not self._native_ok() or self._power_backend() != "helper":
            return False
        asked, whose = int(watts), self.__dict__.get("_written_for")
        if whose is None:
            whose = _standing(appid)
        rng = self._power_read()
        if rng.get("min") is not None and rng.get("max") is not None:
            watts = max(rng["min"], min(rng["max"], int(watts)))
        if rng.get("current") is not None:
            try:
                self._keep_base(rng)
            except OSError:
                self._tdp_base = rng["current"]
        r = _helper(f"set {int(watts)}")
        ok, err = bool(r.get("ok")), r.get("error")
        decky.logger.info(f"Power limit (helper): {watts} W ({'ok' if ok else err})")
        if ok:
            self._was_set(r, int(watts))
            try:
                with _record_turn(appid, whose):
                    _set_last(int(appid), native_written=int(watts), native_asked=asked)  # what this game's limit was last written as
                    if int(watts) == asked:
                        _op_set(int(appid), "power", None)  # whole at last: an earlier failure is over
            except _ChangedHands:
                pass  # (it's in force, and it says nothing of the game that's there now)
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Power limit record {appid}: {e}")
        return ok

    def _was_set(self, answer: dict, watts: int):
        """What the helper really set (it may round), by its own answer. On disk while there is a limit to put back: after a
        restart it tells someone else's change from SweetSpot's."""
        cur = answer.get("pl1")
        if cur is None:
            cur = self._power_read().get("current")
        self._power_set = int(cur) if cur is not None else int(watts)
        self._note_base()

    def _note_base(self, now: dict | None = None):
        if self._tdp_base is None:
            return
        if now:
            self._base_range = [now.get("min"), now.get("max")]
        d = {"base": self._tdp_base, "set": self._power_set, "boot": filesafe._owner()["boot"]}
        try:
            _write_atomic(POWER_BASE, json.dumps({**d, "held": True, "range": self._base_range} if self._base_held else d))
        except OSError as e:
            decky.logger.error(f"Noting the power limit from before: {e}")

    def _someone_set(self, now: dict) -> bool:
        """With a limit held: what is there now was set by someone else since. Not when what SweetSpot set isn't known (from
        this reading on, it is), nor when the system itself moved it: it's at one of the ends of what it takes, and that
        has changed since the last reading, or what SweetSpot set no longer fits in it."""
        cur, rng, was = now.get("current"), [now.get("min"), now.get("max")], self._base_range or [None]
        if not self._base_held or cur is None:
            return False
        if cur == self._power_set:
            if None not in rng and rng != was:
                self._note_base(now)  # the last one seen whole, though the limit is the same: a later change is judged by it
            return False
        if self._power_set is not None:
            moved = None not in rng and cur in rng and ((None not in was and rng != was) or not rng[0] <= self._power_set <= rng[1])
            if not moved:
                return True
        self._power_set = cur
        self._note_base(now)
        return False

    def _keep_base(self, now: dict) -> bool:
        """What was set before SweetSpot touched anything, restored when the game closes; on disk, so a plugin restart
        mid-game doesn't take the game's own value for it. One that couldn't be put back gives way to what someone set
        since. → whether it was taken now. Raises OSError, with nothing kept, when it can't be saved."""
        if self._tdp_base is not None and not self._someone_set(now):
            return False
        cur = now["current"]
        _write_atomic(POWER_BASE, json.dumps({"base": cur}))
        self._tdp_base, self._base_held, self._power_set = cur, False, None
        return True

    def _drop_base(self):
        self._tdp_base, self._base_held, self._power_set, self._base_range = None, False, None, None
        POWER_BASE.unlink(missing_ok=True)

    @_console_turn
    def _native_restore(self):
        """SweetSpot's helper only: back to the limit from before. (With SteamOS Manager the limit lives in the
        game's own Steam profile, and other games keep theirs.)
        Only one the system takes now, as it is. Otherwise (or if what it takes can't be read) nothing is sent, and it's
        held, on disk too, until it can be put back; if someone sets another limit meanwhile, theirs stays."""
        if self._tdp_base is None or not self._native_ok() or self._power_backend() != "helper":
            return
        base, now = self._tdp_base, self._power_read()
        cur, lo, hi = now.get("current"), now.get("min"), now.get("max")
        if self._someone_set(now):
            decky.logger.info(f"Power limit: {cur} W was set meanwhile; the one from before ({base} W) isn't put back")
            return self._drop_base()
        if lo is None or hi is None or not lo <= base <= hi:
            if not self._base_held:
                self._base_held = True
                if cur is not None and (self._power_set is None or cur in (lo, hi)):
                    self._power_set = cur  # what is there now, also if the system has already moved it to its end
                decky.logger.warning(f"Power limit: {base} W can't be put back now (the system takes {lo}-{hi} W); held")
                self._note_base(now)
            return
        ok = _helper(f"set {base}").get("ok")
        decky.logger.info(f"Power limit: restored to {base} W ({'ok' if ok else 'failed'})")
        if ok:
            self._drop_base()

    def _load_base(self):
        """The limit from before, left on disk by a restart. One that isn't a limit is never used (its file stays)."""
        try:
            d = json.loads(POWER_BASE.read_text())
        except (OSError, ValueError):
            return
        num = lambda x: isinstance(x, int) and not isinstance(x, bool) and x > 0  # noqa: E731
        if not isinstance(d, dict) or not num(d.get("base")):
            decky.logger.error("power_base.json doesn't hold a power limit: not used")
            return
        self._tdp_base, self._base_held = d["base"], d.get("held") is True
        self._base_range = d.get("range") if isinstance(d.get("range"), list) else None
        if num(d.get("set")) and d.get("boot") == filesafe._owner()["boot"]:  # (starting the console may set its own)
            self._power_set = d["set"]

    @_console_turn
    def _power_reconcile(self):
        """After a game closes or drops its own limit: another running game's own limit if there is one (or its own, if it has one again), else
        the limit from before. Runs in a thread."""
        if self._power_backend() != "helper":
            return
        for a, s in list(getattr(self, "_sessions", {}).items()):
            w = s.get("power_w")  # seen once: the player may take it away meanwhile. Then it isn't written (_put_limit), and whoever took it away looks again after
            if w and not s.get("closing"):
                if not s.get("power_user"):
                    self._put_limit(a, s, w)
                return
        self._native_restore()

    @_console_turn
    def _power_closed(self):
        """A game closes. Looked at with the console's turn: its limit may be being written now, and nothing was known of the one from before."""
        if self._tdp_base is not None:
            self._power_reconcile()

    async def _notice(self, appid: int, data: dict):
        decky.logger.info(f"Notice {appid}: {data}")
        await decky.emit("ally_event", "notice", appid, json.dumps(data))

    def _notice_mark(self, appid: int, what: str, at: int | None = None) -> dict:
        """→ this game's marks as they were before. One that's there already stays: whoever finds it doesn't tell it again. (_change_notices: off the event loop, and it raises if it can't be noted)"""
        def mark(marks):
            its = _its_marks(marks, appid)
            if not its.get(what):
                marks[str(appid)] = {**its, what: at or int(time.time())}
            return its
        return _change_notices(mark)

    def _close_mark(self, appid: int, whose: str, at: int) -> bool:
        """The first close is noted, if it's still to be told: not told already, nor optimized. In one turn of the records, and whose the game is is looked at in it."""
        with _record_turn(appid, whose):
            return not _read_whole(_last_file(appid)).get("preset") and not self._notice_mark(appid, "close", at).get("close")

    def _still_open(self, appid: int, ses: dict) -> bool:
        """That very session, and it isn't being closed (it stays there till its close is over)"""
        return getattr(self, "_sessions", {}).get(appid) is ses and not ses.get("closing")

    def _launch_mark(self, appid: int, ses: dict, whose: str, at: int) -> dict | None:
        """_notice_mark, of that very session. None: it's over by now, and nothing's noted"""
        with _record_turn(appid, whose):
            return self._notice_mark(appid, "launch", at) if self._still_open(appid, ses) else None

    def _notice_unmark(self, appid: int, what: str, at: int):
        """Only the mark that was put then, and nobody else's"""
        def off(marks):
            its = _its_marks(marks, appid)
            if its.get(what) == at:
                marks[str(appid)] = {k: v for k, v in its.items() if k != what}
        _change_notices(off)

    async def _launch_notice(self, appid: int):
        """A few seconds after a game opens: the first time, that SweetSpot is getting to know it; later, its goal and
        whether it is optimized (docs/USER_JOURNEY.md, "What the player sees where")."""
        opened = getattr(self, "_sessions", {}).get(appid)
        await asyncio.sleep(LAUNCH_NOTICE_S)
        one = self.__dict__.setdefault("_launching", {}).setdefault(int(appid), asyncio.Lock())
        async with one:  # (one that's over takes its mark off before the next one of the same game looks at them)
            await self._launch_tell(appid, opened)

    async def _launch_tell(self, appid: int, ses: dict | None):
        """ses: the session it's of. It's told only if, right before, it's still that very one and the shortcut still opens the game it began with; if not, the mark this one put is taken off, so that whoever's opened next has its own notice.
        (It stays, and a later launch tells the game's state instead, if it can't be taken off then, or something fails in between.)"""
        if ses is None or not self._still_open(appid, ses):
            return  # closed; or closed and opened again meanwhile, and that one has its own notice
        try:
            if ses.get("late"):  # already running when the plugin loaded: it was told at its launch
                return
            whose, at, put = _closed_whose(appid, ses), int(time.time()), False
            last = _get_last(appid) or {}
            if not last.get("preset") and not await asyncio.to_thread(_has_goals, appid):
                return  # nothing SweetSpot can optimize: no notice
            try:
                played = bool(json.loads(SESSIONS.read_text()).get(str(appid)))
            except (OSError, ValueError):
                played = False
            new = not last.get("preset") and not played
            try:
                seen = await asyncio.to_thread(self._launch_mark, appid, ses, whose, at)
                if seen is None:
                    return
                put = not seen.get("launch")
            except _ChangedHands:
                return
            except OSError as e:
                decky.logger.error(f"Launch notice {appid}: not noted now: {e}")
                if new:
                    return  # it may have been told already, or would be told again. (A later launch tells it, if no session is recorded by then)
                seen = {}  # (what's told below is told at every launch)
            if new and not seen:
                code, told = None, {"kind": "learning"}
            else:
                ev = await self._eval_safe(appid, light=True)
                code = (ev or {}).get("state", {}).get("code")
                told = None if code is None else {"kind": "status", "preset": last.get("goal_key") or last.get("preset"), "state": code,
                                                  "ok": code in ("applied", "configured", "optimized")}
            if not (self._still_open(appid, ses) and await self._surely_still(appid, whose) and self._still_open(appid, ses)):  # (one that's over doesn't wait for Steam's list. Nothing's awaited from here till it's told)
                decky.logger.info(f"Launch notice {appid}: not told, for it's closed, or the shortcut may be another game by now")
                if put:
                    await asyncio.to_thread(self._notice_unmark, appid, "launch", at)
                return
            if told:
                await self._notice(appid, {**told, "fps": _fps_now(appid), "watts": ses.get("power_w")} if code else told)
        except Exception as e:
            decky.logger.error(f"Launch notice {appid}: {e}")

    async def _close_notice(self, appid: int, whose: str | None = None):
        """After the first close of a game that hasn't been optimized: where to see how to optimize it. Once.
        whose: the game that was closed (_whose_record's; now's, if it isn't said). If the shortcut is another one by then, or that or what's noted can't be told, there's neither notice nor mark: it's for a later close. (A mark stays with nobody told, nor later, only if it's written right as it changes and then can't be taken off, or as the plugin is unloaded.)"""
        def there() -> bool:  # (never inside the records' turn: it may take locks that go before)
            return _whose_record(appid) == whose and _HANDS.get(int(appid), 0) == hands and not _changed_since(appid)
        try:
            whose, hands = _whose_record(appid) if whose is None else whose, _HANDS.get(int(appid), 0)
            if _its_marks(_read_whole(NOTICES), appid).get("close") or _read_whole(_last_file(appid)).get("preset") or not await asyncio.to_thread(_has_goals, appid) or (await asyncio.to_thread(_optimized_preset, appid))[0]:
                return
            await self._shortcuts_whole(appid)  # (Steam may be saving them just now)
            if not there():
                decky.logger.info(f"First close of {appid}: not told, for the shortcut may be another game by now")
                return
            at = int(time.time())
            if not await asyncio.to_thread(self._close_mark, appid, whose, at):  # (another process may have the records: the loop doesn't wait for it)
                return
            try:
                same = there()  # (on the loop, with nothing awaited from here till it's told)
            except OSError:
                same = False
            if not same:
                await asyncio.to_thread(self._notice_unmark, appid, "close", at)  # (it goes by the id alone: it'd be the other one's too)
                return
        except _ChangedHands:
            return
        except OSError as e:
            decky.logger.error(f"First close of {appid}: not told now: {e}")
            return
        await self._notice(appid, {"kind": "first_close"})

    async def _restore_stale_base(self):
        """The plugin stopped while a game had its own limit: once the watcher has looked, with no game left the
        limit from before comes back."""
        await asyncio.sleep(15)
        if self._tdp_base is not None and not getattr(self, "_sessions", {}):
            await asyncio.to_thread(self._power_reconcile)  # (unless one with its own has just opened)

    def _power_own(self):
        own = [(a, s) for a, s in getattr(self, "_sessions", {}).items() if s.get("power_w") and not s.get("power_user")]
        return own[0] if len(own) == 1 else (None, None)

    def _power_watch(self):
        """With SweetSpot's helper (no SteamOS Manager), every watcher tick while a game with its own power limit
        runs: a change by someone else wins for the rest of the session. With SteamOS Manager, Steam's settings
        tell it (steam_written)."""
        if not _POWER_LOCK.acquire(blocking=False):
            return  # SweetSpot is changing it right now: what's there may be its own, not noted yet. The next look will tell
        try:
            appid, ses = self._power_own()
            if ses is None or not self._native_ok():
                return
            n = ses.get("power_n", 0)
            if ses.get("power_tried", 0) != n:
                return  # one has just been accepted and isn't written yet: what's there is from before it
            cur = self._power_read().get("current")
            if cur is not None and getattr(self, "_power_set", None) is not None and cur != self._power_set:
                with _LIMIT_LOCK:
                    if ses.get("power_n", 0) != n:
                        return  # (the player has just accepted another one here)
                    ses["power_user"] = True
                decky.logger.info(f"Power limit {appid}: changed to {cur} W by the player; kept for this session")
        finally:
            _POWER_LOCK.release()

    async def native_tdp_state(self, appid: int) -> dict:
        """The game's own power limit when Power Control isn't on (SteamOS Manager or SweetSpot's helper)."""
        def read():
            ok = self._native_ok()
            st = self._power_read() if ok else {}
            return {"available": ok and st.get("current") is not None, "panel": _panel_active(),
                    "backend": self._power_backend(), "min": st.get("min"), "max": st.get("max"),
                    "current": st.get("current"), "watts": _steam_or_saved(appid, self._power_backend()),
                    "running": int(appid) in getattr(self, "_sessions", {}),
                    # what's really in force of the game's own: Steam said so, or the helper wrote it (block 02)
                    "held": (pw := _power_now(appid, self._power_backend()))["limit"], "waiting": pw["pending"]}
        return await asyncio.to_thread(read)

    async def set_native_tdp(self, appid: int, watts, asked: dict | None = None) -> bool:
        """Save the game's TDP (None = remove it). Applied now if the game is running; otherwise when it starts. asked: as
        set_fps_cap: looked at again once it's known that it can be written, right before it's kept."""
        if watts is not None and _moved_on(int(appid), asked):
            return False
        owner, turns = _standing(appid), self.__dict__.setdefault("_native_turns", {"last": 0, "kept": {}})
        turns["last"] = mine = turns["last"] + 1
        if not await asyncio.to_thread(self._native_ok):
            return False
        if int(appid) >= STEAM_SHORTCUT_MIN and _changed_since(appid, owner):
            if _ORDERED.get() == int(appid):
                raise _AnothersGame
            return False
        if watts is not None and _moved_on(int(appid), asked) or turns["kept"].get(int(appid), 0) > mine:
            return False  # (or one pressed later, a limit or none, is already kept)
        turns["kept"][int(appid)] = mine
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None and ses.get("closing"):
            ses = None  # kept for the next time
        with _LIMIT_LOCK:
            d = _native_get()
            self._accept_limit(int(appid), "watts", int(watts) if watts is not None else None, d.get(str(appid)))
            if watts is None:
                d.pop(str(appid), None)
            else:
                d[str(appid)] = int(watts)
            NATIVE_TDP.write_text(json.dumps(d))
            if ses is not None:
                self._accept_now(ses, int(watts) if watts is not None else None)
        if self._power_backend() == "steamos-manager":
            self._steam_want(int(appid), **({"watts": int(watts)} if watts is not None else {}))
            return True
        if ses is not None:
            if watts is None:
                await asyncio.to_thread(self._power_off, int(appid))
                return True
            return await asyncio.to_thread(self._put_limit, int(appid), ses, int(watts))
        return True

    def _power_off(self, appid: int):
        """A game drops its own limit."""
        if self._power_backend() == "steamos-manager":
            self._steam_want(appid)
        else:
            self._power_reconcile()

    def _som_mine(self, appid: int) -> int | None:
        """The game's own power limit when SweetSpot sets it through Steam's profile (SteamOS Manager, Power
        Control off)."""
        if self._power_backend() != "steamos-manager" or _panel_active():
            return None
        return _native_get().get(str(appid))

    def _limit_waits(self, appid: int, part: str) -> bool:
        """A limit accepted and not written yet: in Steam's profile, or by SweetSpot's helper."""
        last = _get_last(appid) or {}
        if part in (last.get("steam_pending") or {}):
            return True
        saved = _native_get().get(str(appid))
        return part == "watts" and bool(saved) and self._power_backend() == "helper" and _helper_waits(last, saved)

    def _accept_limit(self, appid: int, part: str, value, was, then=None, **with_it):
        """The player accepts a limit: noted what for (priority and FPS target) and what there was, until it's written.
        value None (a Restore): there's nothing to go out of date. with_it, and then(the record): what else is said in the same step, so that none is there without the others."""
        whose = _for_whom(appid)
        _hold_used(appid)
        if value:
            _hold_auto(appid, _game_goal(appid), whose)
            if part == "watts":
                _mark_watts(appid, value, whose)
        waits = bool(value) and self._limit_waits(appid, part)
        what = (_accepted_watts(appid) if part == "watts" else _accepted_for(appid)) if value else None

        def note(last):
            notes = dict(last.get("limits_for") or {})
            old = notes.pop(part, None)
            if value:
                # one still waiting never took effect: what there was is still what was there before it. A removal still
                # waiting (a Restore with the game closed) isn't written yet either: it's what comes back
                pend = last.get("steam_pending") or {}
                if old and waits:
                    keep = {k: old[k] for k in ("was", "off") if k in old}
                else:
                    keep = {"was": was, **({"off": True} if pend.get("off") or pend.get(part) == 0 else {})}
                notes[part] = {**what, **keep}
            last.update(with_it, limits_for=notes)
            if then:
                then(last)
        _change_last(appid, note, whose)

    def _drop_obsolete(self, appid: int):
        """The game opens: limits accepted for another priority or FPS target, never written, aren't handed over now. The
        game keeps the ones it had; the panel shows today's as still to apply."""
        for _ in range(3):
            if self._drop_limits(appid):
                break
        gone = False
        try:
            with _PDC_LOCK:
                d = self._pdc_read()
                e = d.get(str(appid))
                if isinstance(e, dict) and _limit_obsolete(appid, "watts", e.get("for"), e.get("watts"), e.get("fps")) \
                        and not _undecided(appid, e.get("for"), e.get("watts"), e.get("fps")):
                    d.pop(str(appid))
                    self._pdc_write(d)
                    gone = True
        except (OSError, ValueError) as err:  # (Steam's limits don't depend on it, and nothing obsolete is handed over from it)
            decky.logger.error(f"What waits for Power Control, {appid}: {err}")
        if gone:
            decky.logger.info(f"Power waiting for {appid} in Power Control: dropped, accepted for another priority or FPS target")

    def _drop_limits(self, appid: int) -> bool:
        """→ False: the player accepted another one, or took it away, as it was being looked at, or it's another game's by now: nothing's dropped, and it's to be looked at again."""
        try:
            return self._drop_limits_of(appid, _whose_record(appid))
        except _ChangedHands:
            return False

    def _drop_limits_of(self, appid: int, whose: str) -> bool:
        last = _get_last(appid) or {}
        notes = dict(last.get("limits_for") or {})
        value = {"fps": last.get("fps_cap"), "watts": _native_get().get(str(appid))}
        # (with Power Control there, the power is its: a limit of SweetSpot's own from before would land on top of what was
        # accepted for it since. A removal isn't one)
        out = [k for k in ("watts", "fps") if self._limit_waits(appid, k) and (
            _limit_obsolete(appid, k, notes.get(k), value[k]) and not (k == "watts" and _undecided(appid, notes.get(k), value[k]))
            or k == "watts" and value[k] and _panel_active())]
        if out:
            with _LIMIT_LOCK, _record_turn(appid, whose, LAST_WAIT_LOOP):
                d, now = _native_get(), _to_change(_last_file(appid))
                if d.get(str(appid)) != value["watts"] or (now.get("limits_for") or {}) != notes:
                    return False
                pend = {k: v for k, v in (now.get("steam_pending") or {}).items() if k not in out}
                if "fps" in out:
                    pend.pop("refresh", None)
                    _set_last(appid, fps_cap=notes["fps"].get("was"))
                if "watts" in out:
                    d.pop(str(appid), None)
                    if (notes.get("watts") or {}).get("was"):
                        d[str(appid)] = notes["watts"]["was"]
                    NATIVE_TDP.write_text(json.dumps(d))
                if not any(k in pend for k in ("watts", "fps", "refresh", "off")):
                    pend = {}
                _set_last(appid, steam_pending=pend, limits_for={k: v for k, v in notes.items() if k not in out})
            if any((notes.get(k) or {}).get("off") for k in out):
                # a removal was waiting when they were accepted: that's what's left to do
                back = {k for k in out if (notes.get(k) or {}).get("off")}
                self._steam_want(appid, **({"watts": 0} if "watts" in back else {}), **(self._fps_want(appid, None) if "fps" in back else {}))
            decky.logger.info(f"Limits waiting for {appid}: {out} not written, accepted for another priority or FPS target, or Power Control has the power now")
        return True

    def _steam_want(self, appid: int, **want):
        """SweetSpot changed the game's power or FPS limit (watts= / fps=, 0 = no limit): it goes into the game's
        Steam profile, once. Without either of SweetSpot's limits the game goes back to the profile every game
        shares. A change by the player on Steam's sliders is never written over: only what is pending here is."""
        if int(appid) >= STEAM_SHORTCUT_MIN:
            return  # (_steam_asking)
        whose = _for_whom(appid)
        if ask := self._steam_asking(appid, **want):
            _change_last(appid, ask, whose)
            self._steam_sync(appid)

    def _steam_asking(self, appid: int, **want):
        """_steam_want's change to the game's record, to be done in the same step as another one. None: there's nothing to ask of Steam."""
        if int(appid) >= STEAM_SHORTCUT_MIN:
            return None  # non-Steam shortcuts: their profile goes by a 64-bit game id (not handled; see fps_cap)
        mine = self._som_mine(appid)
        som = not mine and self._power_backend() == "steamos-manager" and not _panel_active()

        def ask(last):
            pend = {k: v for k, v in (last.get("steam_pending") or {}).items() if k not in ("off", "enable")}
            pend.pop("req", None)
            pend.update(want)
            if not mine:
                # no power limit of SweetSpot's (removed, or Power Control's job): none pending; one SweetSpot wrote
                # earlier is switched off in the game's profile
                pend.pop("watts", None)
                if som and (last.get("steam") or {}).get("watts") and not (last.get("steam_player") or {}).get("watts"):  # (the player's stays)
                    pend["watts"] = 0
            if not mine and not last.get("fps_cap"):
                pend = {"off": True} if last.get("steam") else {}
            elif pend and not last.get("steam"):
                pend["enable"] = True  # first write: Steam creates the game's profile and loads it a moment later
            if any(k in pend for k in ("watts", "fps", "refresh")):
                # each request numbered: only Steam's answer to this one (same number, same value) confirms it
                pend["req"] = last["steam_req"] = int(last.get("steam_req") or 0) + 1
            last["steam_pending"] = pend
        return ask

    def _trial_on(self, appid: int) -> bool:
        """A comparison of two limits has the game's power, or is still to give it back: what's there is its own."""
        try:
            return ((self._tr().get(appid) or {}).get("state") or "") in trial.WRITTEN
        except Exception:  # noqa: BLE001
            return False

    def _watts_undecided(self, appid: int) -> bool:
        return self._limit_waits(appid, "watts") and _undecided(appid, ((_get_last(appid) or {}).get("limits_for") or {}).get("watts"),
                                                                _native_get().get(str(appid)))

    def _hand_over(self, appid: int):
        """The limits that waited, now that it's known where the game is being played: written if they're still right."""
        try:
            self._drop_obsolete(appid)
            if _panel_active() and (loop := getattr(self, "_loop", None)) is not None:  # (Power Control's is the panel's to write)
                asyncio.run_coroutine_threadsafe(decky.emit("ally_event", "tdp_pending", int(appid), ""), loop)
            self._steam_sync(appid)
            w = _native_get().get(str(appid))
            if w and self._power_backend() == "helper" and self._limit_waits(appid, "watts"):
                with _LIMIT_LOCK:  # (still the one kept: the player may have accepted another, that's written by whoever does, or taken it away)
                    ses = getattr(self, "_sessions", {}).get(appid)
                    mine = ses is not None and not ses.get("closing") and _native_get().get(str(appid)) == w
                    if mine:
                        self._accept_now(ses, int(w))
                if mine:
                    self._put_limit(appid, ses, int(w))
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Limits waiting for {appid}: {e}")

    def _steam_sync(self, appid: int):
        """Now if the game is on screen, else the frontend waits until it is."""
        last = _get_last(appid) or {}
        if "steam_pending" not in last and "steam" not in last:
            # limits saved by an older version (gamescope's limit, SteamOS Manager): into the Steam profile once
            w = self._som_mine(appid)
            if w or last.get("fps_cap"):
                want = {"watts": int(w)} if w else {}
                if last.get("fps_cap"):
                    want["fps"] = int(last["fps_cap"])
                self._steam_want(appid, **want)
            return
        pend = last.get("steam_pending")
        if pend:
            self._steam_emit(appid, pend)

    async def steam_perf_check(self, appid: int, data: str) -> bool:
        """Asked by the frontend right before it writes a game's limits into Steam's profile (it keeps what it was handed
        until the game is on screen): whether that very request still stands. What the player no longer wants is dropped
        here, and whatever is left is handed over again."""
        d, appid = json.loads(data) if isinstance(data, str) else dict(data), int(appid)
        if _not_its_turn(appid):
            return False
        whose = _whose_record(appid)
        there, last = d.get("there") or {}, _get_last(appid) or {}
        if there.get("own") and there.get("watts") and not await asyncio.to_thread(self._trial_on, appid):
            if there["watts"] not in ((last.get("steam") or {}).get("watts"), last.get("steam_was")):
                # SweetSpot has no record of leaving that limit in the game's own profile: it counts as the player's. It may be the copy of
                # the general one that Steam makes for a new profile, but nothing tells a new one from one that was there, and being
                # the same watts proves nothing. Only the power is left alone: the FPS limit goes on
                _change_last(appid, lambda x: x.update(player_watts=there["watts"]), whose)
        await asyncio.to_thread(self._drop_obsolete, appid)
        if d.get("watts") and self._watts_undecided(appid):
            self.__dict__.setdefault("_undecided", set()).add(appid)
            decky.logger.info(f"Steam profile {appid}: {d} waits until the screen and the charger can be read")
            return False
        pend = (_get_last(appid) or {}).get("steam_pending") or {}
        ok = bool(pend) and d.get("req") == pend.get("req") and all(d.get(k) == pend.get(k) for k in ("watts", "fps", "refresh"))
        if not ok:
            decky.logger.info(f"Steam profile {appid}: {d} no longer stands, not written")
            if pend:
                self._steam_emit(appid, pend)
        return ok

    async def steam_written(self, appid: int, data: str) -> bool:
        """What is now in the game's Steam profile: written by SweetSpot, or changed by the player on Steam's
        sliders while the game was on screen (then it stays: Steam keeps it and it shows as "Yours" in the panel)."""
        try:
            return await self._steam_written(int(appid), json.loads(data) if isinstance(data, str) else dict(data), _whose_record(appid))
        except _ChangedHands:
            return True  # it was of the game the shortcut opened before

    async def _steam_written(self, appid: int, d: dict, whose: str) -> bool:
        if d.get("player") and d.get("watts") is not None:
            try:  # a trial's temporary limit: a value of the player's from now on is theirs (block U2.2)
                await asyncio.to_thread(self._tr().note_player, appid, d["watts"])
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Trial {appid}: {e}")
        if d.get("player"):
            ses = getattr(self, "_sessions", {}).get(appid)
            if ses is not None:
                if d.get("off"):
                    # the player turned the game's profile off: played at Steam's shared limits for a while
                    for k in ("fps_limit", "watts"):
                        if k not in ses.setdefault("varied", []):
                            ses["varied"].append(k)
                    ses["live_fps"] = []  # (nor do the in-game warning's readings from before go with what comes)
                    ses.pop("steam_fps", None)
                elif d.get("fps") is not None:
                    self._player_fps(appid, ses, int(d["fps"]))
                if d.get("watts") is not None:  # Steam's power limit moved by the player, SweetSpot's or not
                    self._note_ctx(appid, steam_watts=d["watts"])
            mine, was = self._som_mine(appid), _get_last(appid) or {}
            if d.get("own") is False:
                if was.get("player_watts"):
                    _change_last(appid, lambda x: x.update(player_watts=None), whose)  # the game goes by everybody's profile now: it has no limit of its own
            elif d.get("watts") is not None and not mine and (d.get("own") or was.get("steam")) and self._power_backend() == "steamos-manager" \
                    and not _panel_active() and not self._trial_on(appid):
                _change_last(appid, lambda x: x.update(player_watts=d["watts"] or None), whose)  # theirs, in the game's own profile: never written over (0: taken off)
            if d.get("profile"):
                # they turned the game's own profile off: nothing of what was in it is in force, SweetSpot's limits neither
                # (the watts too, only if they were in it: SweetSpot's helper and Power Control don't go by Steam's profile)
                with _record_turn(appid, whose):
                    was = _to_change(_last_file(appid))  # (others may have written since)
                    saved, notes = _native_get(), dict(was.get("limits_for") or {})
                    notes.pop("fps", None)
                    if mine:
                        saved.pop(str(appid), None)
                        notes.pop("watts", None)
                        NATIVE_TDP.write_text(json.dumps(saved))
                    w = (was.get("steam") or {}).get("watts")
                    # (the watts SweetSpot had in it: Steam may bring them back when it's turned on again, and they aren't the player's)
                    kept = w if w and not (was.get("steam_player") or {}).get("watts") else was.get("steam_was")
                    _set_last(appid, steam_was=kept)
                    _set_last(appid, steam={}, steam_player={}, steam_pending={}, player_watts=None, fps_cap=None,
                              limits_for=notes)
                decky.logger.info(f"Steam profile {appid}: turned off by the player")
                return True
            if not was.get("steam"):
                return True  # a profile SweetSpot doesn't keep: the session knows it changed, nothing else does
            if not mine:
                d.pop("watts", None)  # the power limit isn't SweetSpot's here (Power Control, or none of its own)
            if d.get("watts") is None and d.get("fps") is None:
                return True
        with _record_turn(appid, whose):  # (from what's there to what's left: what others write of it meanwhile isn't lost)
            last = _to_change(_last_file(appid))
            pend = dict(last.get("steam_pending") or {})
            if not d.get("player") and d.get("req") is not None:
                # A numbered answer: only one to the last request issued counts, and only for what that request still
                # waits for. An older request's answer (late), or a repeated one, changes nothing at all
                if d["req"] != last.get("steam_req"):
                    decky.logger.info(f"Steam profile {appid}: answer to an older request ignored {d}")
                    return True
                live = [k for k in ("watts", "fps", "refresh") if k in d and k in pend and pend[k] == d[k]]
                if not live:
                    decky.logger.info(f"Steam profile {appid}: answer already handled {d}")
                    return True
                d = {**{k: v for k, v in d.items() if k not in ("watts", "fps", "refresh")}, **{k: d[k] for k in live}}
            # Unnumbered (written by an older version of the frontend): as before, by value
            this_req = "req" not in pend or d.get("req") == pend.get("req")
            if d.get("failed"):
                # Steam refused the write: the parts stay unapplied (and pending, retried when the game is on screen)
                if this_req and not d.get("player"):
                    for k, part in (("fps", "fps_limit"), ("watts", "power")):
                        if k in d:
                            _op_set(appid, part, "steam_failed")
                decky.logger.info(f"Steam profile {appid}: write failed {d}")
                return True
            pend.pop("enable", None)
            confirmed = []
            if d.get("off"):
                st, pend = {}, {}
            else:
                st = {**(last.get("steam") or {}), **{k: d[k] for k in ("watts", "fps", "refresh") if d.get(k) is not None}}
                if not d.get("player") and this_req:
                    for k in ("watts", "fps", "refresh"):
                        if k in d and pend.get(k) == d[k]:
                            pend.pop(k)
                            confirmed.append(k)
                    if not any(k in pend for k in ("watts", "fps", "refresh")):
                        pend.pop("req", None)
            for k, part in (("fps", "fps_limit"), ("watts", "power")):
                if k in confirmed:
                    _op_set(appid, part, None)  # this very request is in Steam's profile: an earlier failure is over
                    if k == "watts":
                        _set_last(appid, player_watts=None, steam_was=None)
                    notes = {x: v for x, v in ((_get_last(appid) or {}).get("limits_for") or {}).items() if x != k}
                    _set_last(appid, limits_for=notes)  # written: from now on it's what there is
            who = dict(last.get("steam_player") or {})
            if d.get("off"):
                who = {}
            else:
                for k in ("watts", "fps"):
                    if d.get(k) is not None:
                        who[k] = bool(d.get("player"))  # the player's value counts as theirs, never as SweetSpot's
            _set_last(appid, steam=st, steam_pending=pend, steam_player=who)
        if "fps" in confirmed or d.get("off"):  # only now isn't what the player had set (_player_fps) what there is any more
            getattr(self, "_sessions", {}).get(appid, {}).pop("steam_fps", None)
        try:
            if d.get("player"):  # what the player set, even while a write of SweetSpot's is still pending
                self._note_ctx(appid, fps_limit=d.get("fps"))
            else:
                self._note_ctx(appid, **self._ctx_now(appid))
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session context {appid}: {e}")
        ses = getattr(self, "_sessions", {}).get(appid)
        if d.get("player"):
            if ses is not None and d.get("watts") is not None:
                ses["power_user"] = True
            decky.logger.info(f"Steam profile {appid}: changed by the player: {d}")
        else:
            decky.logger.info(f"Steam profile {appid}: {'back to the shared one' if d.get('off') else st}")
        return True

    async def steam_perf_ready(self) -> bool:
        """The frontend (re)loaded: anything a game's Steam profile still lacks."""
        for a in set(getattr(self, "_sessions", {})) | {int(k) for k in _native_get()}:
            try:
                self._steam_sync(a)
            except OSError as e:  # (one game's doesn't keep the others')
                decky.logger.error(f"Limits waiting for {a}: {e}")
        return True

    async def sample_fps(self, appid: int, seconds: float = 4.0) -> dict:
        """Measure the game's FPS for a few seconds: {fps, low, frames, windows} or {error}."""
        seconds = max(0.5, min(float(seconds), 20.0))
        return await asyncio.to_thread(_probe_fps, appid, seconds)

    async def live_check(self, appid: int, fps, unsaid=None) -> list:
        """In-game warnings (suggestions only; each one once per session). unsaid: the heat or battery ones of before that
        the panel couldn't show, with another game on screen: they're warned of if it's still so now."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None:
            return []
        ses["warned"] = [k for k in ses.get("warned", []) if k not in ("temp", "bat") or k not in (unsaid or [])]
        ses["cap"] = self._fps_on(appid, ses)
        if ses.get("target") and ses.get("preset"):  # the target as it is now: the player may have changed it mid-game
            ses["target"] = self._live_target(appid, ses)
        out = _live_warnings(ses, _played(ses), fps, _apu_temp(), _battery())
        for w in out:
            decky.logger.info(f"Live warning {appid}: {w['kind']} {ses.get('live_warn') if w['kind'] == 'fps' else ''}")
        return out

    async def dismiss_live(self, appid: int) -> bool:
        """«Leave it»: the in-game proposal leaves the panel for the rest of the session (learning still sees it)."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None or not ses.get("live_warn"):
            return False
        ses["live_warn"] = None
        return True

    def _live_target(self, appid: int, ses: dict) -> int:
        """The FPS target as it is now, at the priority the session was opened with."""
        return _game_fps(appid, optimal.GOAL_OF_PRESET.get(ses.get("preset"), ses.get("preset")))

    def _live_info_safe(self, appid: int) -> dict | None:
        try:
            return self._live_info(appid)
        except Exception as e:  # never let the warning card break the panel
            decky.logger.error(f"Live info {appid}: {e}")
            return None

    def _live_info(self, appid: int) -> dict | None:
        """The in-game FPS warning still open in this session, for the panel (dropped once the target changes);
        nolimit: the power limit is already the device's maximum, so there are no watts to offer."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        lw = (ses or {}).get("live_warn")
        if not lw:
            return None
        if lw["target"] != (now := self._live_target(appid, ses)):
            _live_for(ses, now, ses.get("cap"))
            return None
        hi = device.detect()["tdp_range"][1] if device.detect()["known"] else (self._power_range() or (0, 999))[1]
        limit = _steam_or_saved(appid, self._power_backend())
        if limit is None:
            limit = self._power_read().get("current")  # no per-game limit: what the device runs at now
        return {**lw, "nolimit": limit is not None and limit >= hi}

    def _note_ctx(self, appid: int, **vals):
        """What the running session is played with, noted when it may have changed: a value different from the one
        seen before marks it as changed for the rest of the session ("varied"), even if it later goes back (40 → 30
        → 40 played at two limits). The same value again (a repeated notice) changes nothing; a first value (None
        before: not known yet) is only noted."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None:
            return
        seen = ses.setdefault("seen", {})
        for k, v in vals.items():
            if v is None:
                continue
            if seen.get(k) is None:
                seen[k] = v
            elif seen[k] != v:
                seen[k] = v
                if k not in ses.setdefault("varied", []):
                    ses["varied"].append(k)
                if k == "fps_limit" and ses.get("live_for"):  # the in-game warning too: it may be back before the next reading
                    _live_for(ses, ses["live_for"][0], v)

    def _player_fps(self, appid: int, ses: dict, fps: int):
        """An FPS limit (0: none) that the player has just set in Steam with the game on screen: the one there is, whatever SweetSpot has saved or still waits for, until Steam
        confirms another. It's another one than before unless that's known to be the same: by Steam's word, or by the one saved of a shortcut. What an older version saved, or a
        request that waits, doesn't tell what there was, though it's the same number. Only this session knows it."""
        if "steam_fps" in ses:
            known, was = True, ses["steam_fps"]
        else:
            now = _fps_limit_now(appid)
            known, was = now["source"] in ("confirmed", "saved"), now["value"] or 0
        if not known or was != fps:
            if "fps_limit" not in ses.setdefault("varied", []):
                ses["varied"].append("fps_limit")
            ses["live_fps"] = []
        ses["steam_fps"] = fps
        self._note_ctx(appid, fps_limit=fps)

    @staticmethod
    def _fps_on(appid: int, ses: dict) -> int | None:
        """The FPS limit the in-game warning goes by: the player's of this session (_player_fps), else the last one Steam confirmed, though another waits; without either, what's saved or asked for."""
        if "steam_fps" in ses:
            return ses["steam_fps"] or None
        st = (_get_last(appid) or {}).get("steam") or {}
        return st["fps"] or None if "fps" in st else _fps_now(appid)

    def _ctx_now(self, appid: int) -> dict:
        """The limits in force that _note_ctx follows, as they are now. The priority and FPS target are a choice that
        changes nothing by itself while playing (compared at the warm-up and the close instead)."""
        cap = getattr(self, "_sessions", {}).get(int(appid), {}).get("steam_fps")  # (_player_fps: a request that waits isn't what there is)
        if cap is None:
            cap = _steam_meant(appid, "fps")
        if cap is None:  # a shortcut or no Steam write yet: the saved limit
            cap = int((_get_last(appid) or {}).get("fps_cap") or 0)
        return {"fps_limit": cap, "watts": _steam_meant(appid, "watts")}

    def _session_ctx(self, appid: int) -> dict:
        """What a session is played with (block U2), taken once the game is past its menus and again at its close:
        goal, explicit FPS target, the FPS limit Steam confirmed, power source and effective limit, whether it was
        plugged in, and the graphics' state and fingerprint."""
        goal = _game_goal(appid)
        return {"goal": goal, "target": _game_fps(appid, goal), "fps_limit": _fps_limit_now(appid),
                "plugged": _here()["plugged"], "power": _power_now(appid, self._power_backend()),
                "gfx": _gfx_now(appid, goal), "where": _where_now(appid), "version": _version_now(appid),
                **({"fg": fg} if (fg := _fg_now(appid)) else {})}

    def _played_ctx(self, appid: int) -> dict:
        """_session_ctx() with the game on screen. When SweetSpot knows of no power limit of the game's own (none, or one
        the player set in Steam), the one in force is noted apart ("watts_on"): it's what it's played with, and it can't
        be read once it's closed. A change made meanwhile is noted as any other ("varied")."""
        c = self._session_ctx(appid)
        pw = c["power"]
        if pw.get("limit") is None and not pw.get("pending") and pw.get("source") in ("steam", "helper"):
            try:
                c["watts_on"] = self._power_read().get("current")
                self._note_ctx(appid, steam_watts=c["watts_on"])  # (what a later change of the player's is told from)
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Power in force {appid}: {e}")
        return c

    def _learn_context(self, appid: int) -> dict:
        """What a session was played with, when it counts for learning the graphics: the game's own facts, not the
        panel's state (block U2): its graphics confirmed at the goal's values, the goal's FPS target, and, when a
        power limit was learned, that limit in effect. An improvement counts as applied once the file and the
        game's power limit hold it, panel open or not."""
        goal = _game_goal(appid)
        if goal not in PRESETS:
            return {}
        target = _game_fps(appid, goal)
        with _own_looks() as unread:
            g = _gfx_now(appid, goal)
        if unread:
            return {}  # whether they're the goal's with the player's own can't be told
        if g["state"] != "confirmed" or not g.get("at_goal"):
            return {}  # graphics unknown, opaque or not the goal's: nothing to learn about them
        fl = _fps_limit_now(appid)
        if fl["value"] != target:
            return {}  # the FPS limit isn't the target, or is still waiting for Steam
        gt = _tune_get(appid, goal, target)
        pw = _power_now(appid, self._power_backend())
        limit = pw["limit"]
        if gt.get("watts") and limit != gt["watts"]:
            return {}  # the learned power limit isn't the game's: not what was recommended
        if pw["source"] == "panel":
            limit = None  # Panel de Control sets the power (maybe by FPS target): learn graphics only
        return {"opt": goal, "target": target, "limit": limit, "build": _buildid(appid)}

    @staticmethod
    def _reconsider(appid: int, rec: dict, owner: str | None = None, opened=_AS_IT_IS):
        """owner: whose the session is (_standing, from before it was looked at). None: whose it is now. opened: what was learned as it was opened (_as_opened's; None, it isn't known); without it, what there is now.
        An offer that wasn't there then is another process's: this session is from before it, and doesn't take it back."""
        owner = _standing(appid) if owner is None else owner

        def mirrors(key):
            return next((r.get("also") or [] for r in rows if r["key"] == key), [])
        where = evidence.context(rec)
        seen = _as_opened(appid, rec["goal"], rec["target"], where, opened) if where else None
        if not (seen and seen.get("new") and _tune_get(appid, rec["goal"], rec["target"], where).get("new")):
            return
        with _own_looks() as unread:
            rows = _optimal_table(appid, rec["goal"], False).get("rows") or []
        if unread:
            return decky.logger.info(f"Learning {appid} ({rec['goal']}): {UNREAD_CLOSE}")
        if _update_tune(appid, rec["goal"], lambda gt: _same_offer(gt, seen) and _withdraw_spend(gt, rec, mirrors), rec["target"], where, owner=owner, opened=opened):
            decky.logger.info(f"Learning {appid} ({rec['goal']}): no longer holds, the proposal to spend its margin is off")

    async def _learn_from(self, appid: int, rec: dict, gone=None, said: dict | None = None, owner: str | None = None, opened=_AS_IT_IS):
        """A session played optimized: two in a row that agree change the goal's recommendation one step
        (advisor/learn.py). Nothing is applied: the panel shows the change and the player applies it. said: a dict to be told in what was decided and what with (_tell). owner, opened: as in _reconsider, by its name.
        What's recommended has to be, from there to the write, what the session was played with: if it's another by then, it isn't noted as in place, nor does the session vote on it."""
        owner = _standing(appid) if owner is None else owner
        goal = optimal.GOAL_OF_PRESET.get(rec["opt"], rec["opt"])
        where = evidence.context(rec)
        if where is None:
            return  # docked, unplugged or another resolution half way, or not known: it's nobody's lesson
        now = _tune_get(appid, goal, rec.get("target"), where)
        gt = _as_opened(appid, goal, rec.get("target"), where, opened)
        if gt is None or not _same_offer(now, gt):
            return decky.logger.info(f"Learning {appid} ({goal}): it isn't known to be what was recommended as it was opened: the session says nothing of it")
        played = {k: v for k, v in gt.items() if k not in ("new", "unspent")} if gt.get("new") else gt  # what there has to be as it votes (step)
        dev = device.detect()
        lo, hi = dev["tdp_range"]
        if not dev["known"]:  # the model's range is made up: the system's own word, or no step in the watts
            lo, hi = await asyncio.to_thread(self._power_range) or (None, None) if self._power_backend() and not _panel_active() else (None, None)
        power_ok = bool(((rec.get("ev") or {}).get("power") or {}).get("ok"))
        # without energy evidence the watts say nothing: the session can't be "power"-limited
        kind = learn.classify(rec if power_ok else {**rec, "w": None}, rec.get("target"),
                              rec.get("limit") if power_ok else None, hi)
        with _own_looks() as unread:  # (every look it's decided by: one that fails, and it's as if the player had set or captured nothing)
            table = await asyncio.to_thread(_optimal_table, appid, goal)
            scales = table.get("scales") or {}
            # Each step starts from what Optimize writes for the goal (a curated preset may differ from the column)
            prof = (await asyncio.to_thread(_load_profile, appid)) or {}
            pr = (prof.get("presets") or {}).get(goal) or {}
            written = {f["key"]: f.get("value") for f in pr.get("files") or []}
            mine = set(_load_overrides(appid).get(goal) or {})  # the player's own choices are never moved
            files, by_the_game = pr.get("files") or [], set((_get_last(appid) or {}).get("game_sets") or [])
            gfx_now, again = await asyncio.to_thread(_gfx_now, appid, goal), ((await asyncio.to_thread(_load_profile, appid) or {}).get("presets") or {}).get(goal) or {}
            prints = [((rec.get(c) or {}).get("gfx") or {}).get("print") for c in ("ctx0", "ctx1")]
            # the file is what Optimize writes, and the session was played with just that: else nobody can tell, this time, what it says of a step
            told = gfx_now["state"] == "confirmed" and bool(gfx_now.get("at_goal")) and prints[0] == gfx_now["print"] and prints[1] in (None, gfx_now["print"]) \
                and {f["key"]: f.get("value") for f in again.get("files") or []} == written
            in_file = await asyncio.to_thread(_read_values, appid, prof["capture"]) if prof.get("capture") else {}
        if unread:
            return decky.logger.info(f"Learning {appid} ({goal}): {UNREAD_CLOSE}")
        if now.get("new"):
            # played with the improvement in place, and the session is evidence: it's no longer new
            if await asyncio.to_thread(_confirm_new, appid, {"goal": goal, "fps": rec.get("target"), "ctx": where, "gt": gt}, owner, True, opened) is not True:
                return  # another one's on offer by now, and it wasn't played with that; or it couldn't be looked at, and nobody knows
        learned = gt.get("gfx") or {}
        rows, apart = [], False  # apart: some that go together were left out of a step, and could still go down
        spec = prof.get("capture") or {}
        generates = lambda k, v: _generates({"key": k, "value": v, "format": spec.get("format")}, prof.get("menus"))  # noqa: E731

        def could(r):  # some that go together, left out before they're looked at as a whole: whether any of them, not the player's, still could go down
            for k in [r["key"], *r["also"]] if r.get("also") else []:
                v = written.get(k, in_file.get(k))
                to = optimal.shift(scales.get(k), v, -1) if v is not None and k not in mine and (k in written or _tune_entry(spec, k, None)) else None
                if to is not None and not _same_value(to, v) and not generates(k, to):
                    return True
            return False
        second = _second_places(files)
        theirs, looked = [], set()  # the places of each row that the game writes any of, but the player's: Optimize takes no step of it; and all the rows' places
        rest_up = {}  # some that go together, raised as one, and the first is the player's by now: going back is for the rest, with what it was raised to
        for r in table.get("rows") or []:
            sc = scales.get(r["key"])
            if pr.get("captured_at"):
                continue
            if r["key"] in mine and r["key"] in learned and any(k not in mine and k in learned and k in written and _same_value(written[k], learned[k]) for k in r.get("also") or []):
                rest_up[r["key"]] = {"key": r["key"], "category": r["category"], "also": r["also"], "moves": (), "lowest": False, "highest": False, "rest": True,
                                     "optimal": learned[r["key"]], "label": r.get("label"), "optimal_text": optimal.text(sc, learned[r["key"]])}
            keys = [r["key"], *(r.get("also") or [])]
            goes_to = [e for k in keys if k not in written and (e := _tune_entry(spec, k, in_file.get(k)))]  # (this priority doesn't write it yet)
            places = _step_places(keys, files)
            places |= {_gkey(e) for e in goes_to}
            looked |= places
            games = bool(by_the_game & places)
            if games:
                # (a second place is the player's if its group is)
                theirs.append([(e, r["key"]) for e in [*(f for f in files if _gkey(f) in places), *goes_to] if not {e["key"], second.get(_gkey(e), e)["key"]} & mine])
            # (whether what the game writes any of could still go down is told by its file, and not by what Optimize would write: _all_least)
            if r["key"] not in written and not _tune_entry(prof.get("capture"), r["key"], None):
                apart |= not games and could(r)
                continue  # Optimize couldn't write it
            base = written.get(r["key"], in_file.get(r["key"]) if r.get("also") else r["optimal"])  # (some that go together: from what they have, that's what they'd go back to)
            down, up = (optimal.shift(sc, base, n) if base is not None else None for n in (-1, 1))
            if down is None or up is None:
                apart |= not games and could(r)
                continue  # can't move along its scale: not a candidate
            if any(generates(r["key"], v) for v in (down, up)):
                apart |= not games and could(r)
                continue  # a step of it would bring frame generation
            if told and r["key"] not in mine and any(k in learned and k not in mine and not (k in written and _same_value(written[k], learned[k])) for k in [r["key"], *(r.get("also") or [])]):
                apart |= not games and (not _same_value(down, base) or could(r))  # it was learned, and it isn't what Optimize writes: asking for it again wouldn't put it there
                continue
            moves, left = _as_a_whole(r, files, scales, mine, by_the_game, in_file, lambda k: bool(_tune_entry(prof.get("capture"), k, None)), generates)
            apart |= left and not games
            if games:
                moves = ()  # Optimize doesn't write it: it'd be noted as raised or lowered, and it never would be. Nor does one of some that go together move without it
            if r["key"] in mine:
                continue
            rows.append({"key": r["key"], "category": r["category"], "also": r.get("also") or [], "moves": moves,
                         "lowest": _same_value(down, base), "highest": _same_value(up, base), "optimal": base,
                         "label": r.get("label"), "optimal_text": optimal.text(sc, base)})
        # one with no row (its file doesn't have it, or it can't be told what its value is) isn't known to be at its lowest either
        for g in () if pr.get("captured_at") else by_the_game - looked:
            f, _, k = g.partition("::")
            its = next((x for x in files if _gkey(x) == g), None)
            e = its or ({"file": f, "format": spec.get("format"), "key": k} if f == spec.get("file") else None)
            name = e and (autoprofile._base_name(e["format"], k) or k)
            if e and not {k, second.get(g, e)["key"]} & {*mine, *(prof.get("not_in_menu") or [])} and (its or discovery.is_gfx(name)) and optimal.category(name):
                theirs.append([(e, k)])
        # What the game writes isn't out of the way because there's nothing left in it to lower, unless that's known: neither more watts nor fewer FPS for that
        apart = bool(apart or any(x and not known for x, known in [(x, await asyncio.to_thread(_all_least, appid, x, scales, by_the_game)) for x in theirs]))
        if goal == "equilibrado":  # Balanced raises graphics only up to the Image column's (Medium) values
            cal = {r["key"]: r["optimal"] for r in (await asyncio.to_thread(_optimal_table, appid, "calidad", False)).get("rows") or []}
            for r in rows:
                if r["key"] in cal:
                    r["cap"] = not _below(scales.get(r["key"]), r["optimal"], cal[r["key"]])
        lower = _fps_lower(rec.get("target") or 0)
        # Graphics learning doesn't authorise a power change: only a session that is evidence for energy (valid APU
        # telemetry, effective limit known and unchanged) may vote for one (plan U2)
        power_ev = bool(((rec.get("ev") or {}).get("power") or {}).get("ok"))
        sig = evidence.same_config(rec)
        ctx = {"limit": rec.get("limit"), "min_w": lo, "max_w": hi, "step_w": _tdp_step(), "rows": rows, "apart": apart,
               "fps_lower": lower, "priority": goal}

        def step(gt):
            if not _same_offer(gt, played):
                return False  # it waited, and something else is recommended by now: it wasn't played with that
            _tell(said, kind=None, decided=[], moved=[], watts=None, taken=None, voted=False, votes=[], check=None, dropped=None, unsettled=False, forgot=[], estimate=gt.get("inherited"))
            ver, at = evidence.version(rec), evidence.place(rec)
            gt["place"] = at
            if ver and not gt.get("build"):
                gt["build"] = ver  # not known until now (a shortcut's, before block 03): it isn't an update
            if ver and gt["build"] != ver:
                gt["votes"], gt["build"] = [], ver  # an update can change how the game runs: start over
                # (not what was raised or lowered: it's still in place, and if the update makes it too much, the way back)
                if said is not None:
                    _tell(said, dropped="version" if gt.get("check") else None, forgot=[k for k in ("settled", "cpu_limited", "checked", "note", "floor", "no_raise") if gt.get(k)])
                for k in ("settled", "settled_as", "check", "checked", "note", "cpu_limited", "floor", "no_raise", "unspent"):
                    gt.pop(k, None)
            for k in ("kinds", "fpss", "pws"):
                gt.pop(k, None)  # votes from before block 01: they don't say how smooth it was, nor played with what
            if kind in ("ok", "spare", "reached"):
                gt.pop("note", None)  # it reaches its target now
            ck = gt.get("check")
            if ck and ck.get("target") != rec.get("target"):
                gt.pop("check")  # no session here can finish it any more
                _tell(said, dropped="target")
                ck = None
            if ck:
                keys = [ck["key"], *(ck.get("also") or [])]
                places = _step_places(keys, files)
                if "rest" in ck and not told:
                    return None  # it can't be told this time: it isn't counted, and it's looked at with another
                there = {f["key"]: f.get("value") for f in files if _gkey(f) in places}
                g = gt.get("gfx") or {}
                alone = "rest" in ck and not mine & {*keys, *there} and not by_the_game & places and all(k in there and _same_value(there[k], g.get(k)) for k in keys) \
                    and all(_same_value(v, g.get(ck["key"])) for v in there.values()) and ck["rest"] == _rest_of(files, places)
                if not alone and ("rest" in ck or len({*keys, *there}) > 1 or mine & {*keys} or by_the_game & places):  # (one kept by an earlier version doesn't say it: of only one setting, and Optimize's, it's looked at as then)
                    gt.pop("check")  # what's compared isn't the step alone: it neither helped nor didn't
                    _tell(said, dropped="changed")
                    ck = None
            if ck:  # the first graphics step down is being checked: nothing else until it is
                return _check_session(gt, ck, rec, lower, goal, said, written)
            if not kind:
                return None  # says nothing: neither a vote nor a gap between two others
            # one entry a session, with all it's judged by, so nothing can get out of step
            gt["votes"] = ((gt.get("votes") or []) + [{"kind": kind, "fps": performance.judged_fps(rec), "by": "verdict",
                                                       "power": power_ev, "as": sig}])[-8:]
            # only the ones played just like this one; not knowing how it was played, none
            votes = [v for v in gt["votes"] if v.get("as") == sig] if sig else gt["votes"][-1:]
            _tell(said, voted=True)

            def used(n):  # the last n of them, by how many votes ago they were (0: this session's)
                back = [i for i, v in enumerate(reversed(gt["votes"])) if v.get("as") == sig] if sig else [0]
                return [{"ago": i, "vote": gt["votes"][-1 - i]} for i in back[:n]]
            if gt.get("settled"):
                if not sig:
                    return None  # it isn't known how it was played: neither another way of playing nor one of two that don't hold
                if gt.get("settled_as") == sig and not learn.broke([v["kind"] for v in votes]):
                    return None
                _tell(said, unsettled=True)
                gt.pop("settled", None)  # it no longer holds, or it was settled for another way of playing
                gt.pop("settled_as", None)
            # The last raise that can be taken back: one that's the player's by now doesn't stand for the ones before it, nor, while there's another, one that Optimize doesn't write
            can_undo = {x["key"]: x for x in [*rest_up.values(), *rows]}
            raised = [k for k in gt.get("raised") or [] if k in can_undo]
            back = ([k for k in raised if not by_the_game & _step_places([k, *can_undo[k]["also"]], files)] or raised or [None])[-1]
            ctx["last_raised"] = back
            ctx["rows"] = [*rows, rest_up[back]] if back in rest_up else rows
            ctx["last_lowered"] = (gt.get("lowered") or [None])[-1]
            ctx["undo_first"], ctx["floor"] = gt.get("spent"), gt.get("floor")
            for r in rows:
                r["cap"] = r.get("cap") or r["key"] in (gt.get("no_raise") or [])  # raised once, and it didn't hold
            # both sessions it decides on must be energy evidence to touch the watts
            ctx["power"] = len(votes) >= 2 and all(v.get("power") for v in votes[-2:])
            d = learn.decide([v["kind"] for v in votes], ctx)
            if not d:
                return None
            if said is not None:
                _tell(said, kind=d["kind"], votes=used(learn.SETTLED_AFTER if d["kind"] == "settled" else 2))
            if d["kind"] == "settled":
                gt["settled"], gt["settled_as"] = True, sig
                _tell(said, decided=[["settled"], ["settled_as"]])
                return None
            asked = [v["fps"] for v in votes[-2:] if v.get("fps") is not None]
            if d["kind"] == "gfx" and d["steps"] < 0 and gt.get("cpu_limited") and not d.get("undo_raise"):
                # lowering the graphics was shown not to help: say so instead (and offer the lower FPS step)
                d = {"kind": "cause_pending"}
                _tell(said, kind=d["kind"])
            spends = d["kind"] == "power" and d["watts"] < (rec.get("limit") or 0) or d["kind"] == "gfx" and d["steps"] > 0
            if spends and not evidence.certain(sig):
                _tell(said, kind=None, votes=[])
                return None  # room to spare, in two sessions that may not have been drawn at the same resolution: not spent
            gt["votes"] = []
            gt.pop("unspent", None)
            if spends:
                gt["unspent"] = {"as": evidence.same_config(rec, plug=False, build=False),
                                 "was": json.loads(json.dumps({k: gt[k] for k in SPENDS if k in gt}))}
            if d["kind"] == "power":
                gt["watts"], gt["new"] = d["watts"], ["watts"]
                gt["dir"] = "back" if d.get("undo_lower") else "up" if d["watts"] > (rec.get("limit") or 0) else "down"
                if gt["dir"] == "down":
                    gt["lowered"] = ((gt.get("lowered") or []) + [rec["limit"]])[-8:]  # where it held: the way back
                    gt["spent"] = "watts"
                    if said is not None:
                        _tell(said, decided=[["watts"], ["lowered", rec["limit"]], ["spent"]], watts=d["watts"], taken=["floor", d["watts"]] if gt.get("floor") == d["watts"] else None)
                elif gt["dir"] == "back":
                    _tell(said, decided=[["watts"], ["floor"]], watts=d["watts"], taken=["lowered", d["watts"]])
                    gt["lowered"] = (gt.get("lowered") or [])[:-1]
                    gt["floor"] = d["watts"]  # under it, it didn't hold: not offered again
                else:
                    _tell(said, decided=[["watts"]], watts=d["watts"])
                gt.pop("note", None)
                return {**d, "from": rec.get("limit")}
            if d["kind"] == "gfx":
                r = next(x for x in ctx["rows"] if x["key"] == d["key"])
                v = optimal.shift(scales.get(r["key"]), r["optimal"], d["steps"])
                if v is None or _same_value(v, r["optimal"]):
                    _tell(said, kind=None)  # (its votes are gone all the same)
                    return None
                g = gt.setdefault("gfx", {})
                was = dict(g) if said is not None else {}
                for k in [r["key"]] + r["also"]:
                    g[k] = v
                if said is not None:
                    up = [["raised", r["key"]], *([["mirrors", r["key"]]] if r["also"] else []), ["spent"]] if d["steps"] > 0 else [["no_raise", r["key"]]] if d.get("undo_raise") else []
                    _tell(said, decided=[*(["gfx", k] for k in [r["key"]] + r["also"]), *up], moved=_moved([r["key"]] + r["also"], was, g, written if r.get("rest") else {**written, r["key"]: r["optimal"]}),
                          taken=["raised", r["key"]] if d.get("undo_raise") else None)
                gt["new"], gt["dir"] = [r["key"]], "up" if d["steps"] > 0 else "back" if d.get("undo_raise") else "down"
                if d.get("undo_raise"):
                    gt["no_raise"] = ((gt.get("no_raise") or []) + [r["key"]])[-20:]
                gt.pop("note", None)
                if d["steps"] > 0:
                    gt["raised"] = ((gt.get("raised") or []) + [r["key"]])[-8:]
                    if r["also"]:  # the keys that go with it: raised too
                        gt["mirrors"] = {**(gt.get("mirrors") or {}), r["key"]: r["also"]}
                    gt["spent"] = "gfx"
                else:  # lowered (an undo or not): no longer a raise to undo
                    gt["raised"] = [k for k in gt.get("raised") or [] if k != r["key"]]
                if d["steps"] < 0 and not d.get("undo_raise") and not gt.get("checked") and len(asked) == 2:
                    gt["check"] = {"key": r["key"], "also": r["also"], "before": r["optimal"], "steps": d["steps"],
                                   "base": round(sum(asked) / 2, 1), "target": rec.get("target"),
                                   "limit": rec.get("limit"), "label": r["label"], "from": r["optimal_text"],
                                   "to": optimal.text(scales.get(r["key"]), v), "after": [],
                                   "rest": _rest_of(files, _step_places([r["key"], *r["also"]], files)),
                                   **({"by": "verdict"} if all(v.get("by") == "verdict" for v in votes[-2:]) else {})}  # (one from before doesn't say which FPS it has)
                    _tell(said, check={"event": "started", **{k: gt["check"][k] for k in ("key", "also", "before", "base", "after")}, "used": []})
                return {**d, "label": r["label"], "from": r["optimal_text"],
                        "to": optimal.text(scales.get(r["key"]), v)}
            note = {"kind": d["kind"], "avg": rec.get("fps"), "target": rec.get("target")}
            if d["kind"] == "cause_pending" and gt.get("cpu_limited"):
                note.update(via="check", **gt["cpu_limited"])
                if lower:
                    note.update(fps=lower, goal=goal)
            if d["kind"] == "cant_reach":
                if not rows:
                    return None  # no known graphics to lower: "everything at its lowest" can't be said
                if lower:  # below 30 there's no lower stop: the note alone
                    note.update(fps=lower, goal=goal)
            same = (gt.get("note") or {}).get("kind") == note["kind"]
            gt["note"] = note
            return None if same else note

        if gone and await gone():
            return
        change = await asyncio.to_thread(_update_tune, appid, goal, step, rec.get("target"), where, owner=owner, opened=opened)
        if change is False:
            return decky.logger.info(f"Learning {appid} ({goal}): something else is there since it was looked at, or opened: the session says nothing of that")
        decky.logger.info(f"Learning {appid} ({goal}): session {kind}, change {change}")
        if not change:
            return
        if not await self._surely_still(appid, owner):  # (that one learned nothing. The panel offers it with its game)
            return decky.logger.info(f"Learning {appid} ({goal}): not told, for the shortcut may be another game by now")
        await self._notice(appid, {"kind": "improve", "preset": goal, "change": change})

    @staticmethod
    def _perf(ses: dict, rec: dict, rt: dict | None = None) -> dict:
        """The session's verdict (performance.py), once its record says what it was played with. rt: a trial's session,
        judged over its own window."""
        fl = (rec.get("ctx0") or {}).get("fps_limit") or {}
        start = max(WARMUP_S, (rt or {}).get("w0") or 0)
        return performance.judge(ses.get("fps") or [], rec.get("target"), start, evidence.perf_block(rec),
                                 fl.get("value") if fl.get("source") != "pending" else None)

    @staticmethod
    def _whole(appid: int) -> dict | None:
        try:
            return _whole_now(appid, _game_goal(appid))
        except Exception as e:  # noqa: BLE001  (without it the session is what it's always been)
            decky.logger.error(f"Whole print of {appid}: {type(e).__name__}")
            return None

    async def _identify(self, appid: int):
        """Gives the session just opened its identity (identity.opened). One found when it had been open for a while wasn't seen from its start."""
        ses = getattr(self, "_sessions", {}).get(appid)
        if ses is None:
            return
        try:
            start = getattr(self, "_starts", {}).get(appid)
            ses["id"] = await asyncio.to_thread(_open_session, appid, start, bool(ses.get("late")) or start is None or _up_for(start) > OPENED_S, ses)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session identity {appid}: {e}")
            ses["id"] = identity.opened(None, late=True)
        if getattr(self, "_sessions", {}).get(appid) is not ses:  # it ended meanwhile
            _session_closed(appid, ses)

    def _still_that_launch(self, appid: int, gone: bool = False):
        """Looked at each time the watcher does: closed and opened again between two looks, or gone for a moment, it goes on as one session, and if it isn't
        known to be the same launch there may be two in it: it's no longer one seen whole. gone: it wasn't there the last time."""
        ses = getattr(self, "_sessions", {}).get(appid)
        if ses is None or not ses.get("id") or ses["id"]["doubt"]:
            return
        start = getattr(self, "_starts", {}).get(appid)
        if (start is not None or gone) and (_launch_of(start) or "") != ses["id"]["launch"]:
            ses["id"]["doubt"] = "unseen"

    def _close_session(self, appid: int):
        ses = getattr(self, "_sessions", {}).pop(appid, None)
        if not ses:
            return
        whose = ses["owner"] if "owner" in ses else _standing(appid)  # (what's noted from here on is of the game that was played)
        _session_closed(appid, ses)
        if self._trial_dirty(ses) and "watts" not in ses.setdefault("varied", []):
            ses["varied"].append("watts")  # its power limit isn't known for the whole session
        # The session's context at the close, while the panel's last observation still holds; then it goes old
        ctx1 = None
        try:
            ctx1 = self._session_ctx(appid)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session context at close {appid}: {e}")
        try:
            if ((_get_last(appid) or {}).get("obs") or {}).get("power", {}).get("backend") == "panel":
                _obs_stale(appid)  # the player may have moved Panel de Control's limit while playing
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Observation {appid}: {e}")
        secs = _played(ses)
        if secs >= MIN_SESSION_S and not _slept(ses):
            try:
                _note_measures(ses)
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Measurements seen {appid}: {e}")
        if secs < MIN_SESSION_S or len(ses["fps"]) < 5:
            # (APU watts aren't needed: a session with FPS only is still history, block U2)
            decky.logger.info(f"Session {appid} not recorded ({round(secs)} s, {len(ses['fps'])} samples)")
            return
        smp, _ = performance.readings(ses["fps"])
        warm = len(smp) < performance.MIN_READINGS
        if warm:  # it ended too close to its menus: kept as history, with what was read, and said so
            smp, _ = performance.readings(ses["fps"], 0)
        if not smp:
            decky.logger.info(f"Session {appid} not recorded: no FPS reading makes sense")
            return
        fps = performance._median([x["fps"] for x in smp])  # median: pauses and menus don't move it
        rec = {"preset": ses["preset"], "min": round(secs / 60), "fps": round(fps, 1),
               "low": min(performance.tenth([x["low"] or x["fps"] for x in smp]), round(fps, 1)),
               "w": round(ses["apu_s"] / ses["apu_n"], 1) if ses.get("apu_n") else None,
               "at": time.strftime("%Y-%m-%d %H:%M"), "build": ses.get("build"), "tool": ses.get("tool"),
               "situ": ses.get("situ"), "v0": ses.get("version"), "fps_n": len(ses["fps"]), "apu_n": ses.get("apu_n") or 0}
        # What it was played with, past the menus and at the close (block U2): evidence for what, and why not
        rec["ctx0"] = ses.get("ctx0")
        rec["ctx1"] = ctx1
        if warm:
            rec["warm"] = True
        if ses.get("varied"):
            rec["varied"] = sorted(ses["varied"])  # changed at some point while playing, even if back by the close
        if ses.get("lost"):
            rec["lost"] = ses["lost"]  # couldn't be read at some point while playing
        if ses.get("power_user"):
            rec["power_user"] = True
        rt = self._tr().session(appid) if (ses.get("trial") or {}).get("id") else None
        if rt is not None:
            self._trial_out = {appid: self._trial_record(appid, ses, rec, ctx1, rt)}
        elif ses.get("trial"):
            rec["trial"] = ses["trial"]
        if (ses.get("gpu_n") or 0) >= evidence.MIN_APU_SAMPLES:
            rec["gpu"] = round(ses["gpu_s"] / ses["gpu_n"])  # a GPU reading only with enough of them
        rec["gpu_n"] = ses.get("gpu_n") or 0
        if ses.get("learn") and rt is None:  # a trial's session is an observation: nothing is learned from it
            rec.update({k: v for k, v in ses["learn"].items() if k != "build"})  # goal, FPS target and power limit when played optimized
        if ctx1:
            # The priority and FPS target it was played at, whatever graphics preset was applied (a game with no
            # profile too): the same at the start and at the close, or attributed to neither (None)
            g0 = (ses.get("ctx0") or {}).get("goal") or ses.get("goal0")
            t0 = (ses.get("ctx0") or {}).get("target") or ses.get("target0")
            g1, t1 = ctx1.get("goal"), ctx1.get("target")
            g0, g1 = (optimal.GOAL_OF_PRESET.get(g, g) if g else g for g in (g0, g1))
            rec["goal"] = g1 if g1 and g0 == g1 else None
            rec["target"] = t1 if t1 and t0 == t1 else None
        elif not rec.get("target") and ses.get("target"):
            rec["target"] = ses["target"]  # the FPS target it was played at, optimized or not (Measure groups by it)
        if {"fps_limit", "goal", "target"} & set(ses.get("varied") or []):
            # played at two FPS limits, priorities or targets: attributed to none, learned from by none
            rec["mixed"] = True
            rec["goal"] = None if "goal" in ses["varied"] else rec.get("goal")
            rec["target"] = None
        if ses.get("mixed"):
            rec["mixed"] = True  # its FPS target or limit changed mid-game: listed, but averaged with neither
        if ses.get("t_n"):
            rec["temp"] = round(ses["t_s"] / ses["t_n"])
            rec["tmax"] = round(ses["t_max"])
        b1 = _battery()
        if not _slept(ses) and not ses.get("plug0") and not ses.get("plugged_any") and b1["status"] == "Discharging" \
                and ses.get("bat0") and b1["pct"] is not None:
            rec["bat"] = round(ses["bat0"] - b1["pct"])  # % of battery used during the session
        try:
            rec["perf"] = self._perf(ses, rec, rt)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session verdict {appid}: {e}")
        try:
            rec["ev"] = evidence.assess(rec)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session evidence {appid}: {e}")
        if rt is not None:
            try:
                self._trial_out[appid] = self._trial_judge(appid, rec, self._trial_out[appid], ses.get("trial_read"))
                rec["trial"]["ok"] = self._trial_out[appid]["ok"]
                rec["trial"]["why"] = self._trial_out[appid].get("why")
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Trial session {appid}: {e}")
        try:
            if _rec_goal(rec) and rec.get("target") == _game_fps(appid, _rec_goal(rec)) and (
                    ((rec.get("ctx0") or {}).get("gfx") or {}).get("at_goal") or _graphics_used(appid, _rec_goal(rec), rec["target"])):
                # played with them, put there by whoever: what's learned from it is about these. Or in use from before, and only an
                # old session says so, that the history will let go of
                _hold_gfx(appid, _rec_goal(rec), whose)
            if _rec_goal(rec):
                rec["gfx_of"] = _gfx_marks(appid, _rec_goal(rec)).get(rec.get("target")) or _rec_goal(rec)
            _hold_auto(appid, _rec_goal(rec), whose)  # (first: a session at a number of the player's doesn't make it the automatic one)
        except OSError as e:
            decky.logger.error(f"Automatic FPS of {appid}: {e}")
        noted = identity.noted(rec, ses.get("id"), ses.get("whole0"), ses.get("whole1"))  # (what's learned and shown goes on with rec)
        waiting = self.__dict__.setdefault("_unfiled", [])
        if waiting and "filed_for" in ses:  # (the ones before it go first)
            ses["waits"] = _Unfiled((appid, noted, ses["filed_for"]))
            waiting.append(ses["waits"])
            return rec
        try:
            ses["filed"] = _file_closed(appid, noted, ses.get("filed_for"))
        except OSError as e:
            if e.errno == errno.EBUSY and "filed_for" in ses:  # (whoever looks at the close files it, off the event loop)
                ses["waits"] = _Unfiled((appid, noted, ses["filed_for"]))
                waiting.append(ses["waits"])
                return rec
            decky.logger.error(f"Session {appid} couldn't be saved, and what there was is as it was: {e}")
            return rec
        if ses["filed"]:
            decky.logger.info(f"Session {appid} recorded: {rec}")
        return rec

    def _file_waiting(self, closing: "tuple | bool | None" = None) -> bool | None:
        """The closed sessions that another process kept from being filed, in their order. Not on the event loop: it waits, twice TUNE_WAIT at most in all. If they still can't, they go on waiting, in memory, for the next close: the last UNFILED.
        closing: the one of the close that asks (True: the last one there is now). → what was said of that one as it was its turn, by this or by whoever got to it first; None: it isn't filed, or there's none.
        One that waited isn't dropped because whose it is can't be told right now: it stays in its place, and so do the ones behind it of the same game and owner, that would go in before it. Other games' don't wait for it.
        Each is taken out as it's done, whoever asked for it is still there or not."""
        waiting, held, out, i = self.__dict__.setdefault("_unfiled", []), set(), None, 0
        if closing is True:
            closing = waiting[-1] if waiting else None
        with _WAITING_LOCK:
            until = time.monotonic() + TUNE_WAIT
            while i < len(waiting):  # (others are only added, behind)
                one = waiting[i]
                appid, rec, owner = one
                if (appid, owner) in held:
                    i += 1
                    continue
                done = None
                try:
                    if time.monotonic() > until:
                        raise OSError(errno.EBUSY, "it's been waited for long enough")
                    done = (_file_closed if one is closing else _file_late)(appid, rec, owner)
                    if done:
                        decky.logger.info(f"Session {appid} recorded, once another process let it")
                except NotKnown as e:
                    decky.logger.error(f"Session {appid} goes on waiting to be saved, whose it is can't be told: {e}")
                    held.add((appid, owner))
                    i += 1
                    continue
                except Exception as e:  # noqa: BLE001  (whatever's wrong with one, the ones behind it aren't kept waiting for it)
                    if isinstance(e, OSError) and e.errno == errno.EBUSY:
                        decky.logger.error(f"{len(waiting)} sessions wait to be saved, the last one of {waiting[-1][0]}: {e}")
                        break
                    decky.logger.error(f"Session {appid} couldn't be saved, and what there was is as it was: {type(e).__name__}: {e}")
                if isinstance(one, _Unfiled):
                    one.said = done
                if one is closing:
                    out = done
                del waiting[i]
            if len(waiting) > UNFILED:
                decky.logger.error(f"{len(waiting) - UNFILED} sessions, the oldest of the ones that waited, aren't saved")
                del waiting[:-UNFILED]
        return closing.said if isinstance(closing, _Unfiled) else out

    # ----- Updates (advisor/updater.py): GitHub releases, installed with Decky's own installer from the panel
    def _upd_state(self) -> dict:
        try:
            return json.loads(UPDATER_FILE.read_text())
        except (OSError, ValueError):
            return {}

    def _upd_save(self, st: dict):
        try:
            _write_atomic(UPDATER_FILE, json.dumps(st))
        except OSError as e:
            decky.logger.error(f"Saving update state: {e}")

    async def update_info(self, force: bool = False, startup: bool = False) -> dict:
        """What the panel shows: this version, newer releases (checked once per plugin load, again on a Steam start
        if the last check is over 10 min old, or now with force), the version the player chose not to hear about,
        and whether an update just finished."""
        st = self._upd_state()
        current = _plugin_version()
        just = None
        if st.get("pending"):
            if st["pending"] == current:
                just = current  # the new version reports its own update, after the reload
            if st["pending"] == current or not updater.newer_than(st["pending"], current):
                st.pop("pending", None)
                self._upd_save(st)
        enabled = st.get("enabled", True)
        out = {"current": current, "test": updater.is_test_build(current), "enabled": enabled,
               "skip": st.get("skip"), "just_updated": just}
        cache = getattr(self, "_upd_cache", None)
        # A failed check (Steam often starts before the Wi-Fi) is tried again when the panel opens, at most every 2 min
        # Steam restarted without the plugin (startup): the last check may be hours old, check again past 10 min
        age = time.time() - cache["at"] if cache is not None else 0
        stale = cache is not None and ((cache["error"] and age > 120) or (startup and age > 600))
        if (enabled or force) and (cache is None or force or stale):
            # "api" in updater.json, honoured only by test builds: a local releases list to try an update end to end
            # (docs/RELEASING.md). Never in a release: that file is writable without root and Decky installs as root.
            test_api = st.get("api") if updater.is_test_build(current) else None
            try:
                releases = await asyncio.to_thread(_http_json, test_api or updater.API)
                newer = updater.pending(releases, current, "http://127.0.0.1:" if test_api else updater.DOWNLOADS)
                cache = {"newer": newer, "error": None, "at": int(time.time())}
            except Exception as e:  # noqa: BLE001 — the panel says which, and offers to retry
                decky.logger.info(f"Update check failed: {e}")
                err = "github" if isinstance(e, (urllib.error.HTTPError, ValueError)) else "network"
                cache = {"newer": (cache or {}).get("newer", []), "error": err, "at": int(time.time())}
            self._upd_cache = cache
        if cache:
            out.update(newer=cache["newer"], error=cache["error"], checked_at=cache["at"])
        return out

    async def update_settings(self, enabled: bool | None = None, skip: str | None = None) -> bool:
        st = self._upd_state()
        if enabled is not None:
            st["enabled"] = bool(enabled)
        if skip is not None:
            st["skip"] = skip or None
        self._upd_save(st)
        return True

    async def update_prepare(self, version: str) -> dict:
        """Downloads that release and checks it against its published hash before Decky is asked to install it,
        so "no network" and "damaged download" can be told apart. Decky downloads and checks it again."""
        rel = next((r for r in (getattr(self, "_upd_cache", None) or {}).get("newer", []) if r["version"] == version),
                   None)
        if not rel:
            return {"ok": False, "error": "unknown"}
        try:
            sha = updater.parse_sha((await asyncio.to_thread(_http_bytes, rel["sha_url"])).decode("utf-8", "replace"))
            # a whole-download limit too: urllib's timeout is per read, a trickling link would never end
            blob = await asyncio.wait_for(asyncio.to_thread(_http_bytes, rel["zip"], 60), 180)
        except Exception as e:  # noqa: BLE001
            decky.logger.info(f"Update {version}: download failed: {e}")
            return {"ok": False, "error": "network"}
        got = hashlib.sha256(blob).hexdigest()
        if not sha or got != sha:
            decky.logger.warning(f"Update {version}: hash mismatch ({got} vs {sha})")
            return {"ok": False, "error": "corrupt"}
        st = self._upd_state()
        st["pending"] = version
        self._upd_save(st)
        decky.logger.info(f"Update {version}: downloaded and checked, handing it to Decky")
        return {"ok": True, "url": rel["zip"], "sha256": sha, "version": version}

    async def get_sessions(self, appid: int, goal: str | None = None, fps: int | None = None) -> dict:
        """Per-profile average of recorded sessions (weighted by minutes); with goal and fps, also the sessions played
        at that priority and FPS target ("group", the Measure tab); "live" is the session being played."""
        try:
            lst = json.loads(SESSIONS.read_text()).get(str(appid), [])
        except Exception:
            lst = []
        kept = lst if isinstance(lst, list) else []
        both = [(r, x) for r in kept if (x := evidence.legible(r)) is not None]  # one that's damaged doesn't take the rest of the history with it
        lst, sids = [x for _, x in both], evidence.sids([r for r, _ in both])  # (by what's kept, as energy_evidence names them)
        by: dict = {}
        for r in lst:
            if isinstance(r, dict) and r.get("preset"):
                by.setdefault(r["preset"], []).append(r)
        # each metric over the sessions that have it: a session with FPS only adds no watts (None, never 0)
        out = {pk: {"min": sum(r.get("min") or 0 for r in rs), "n": len(rs), "fps": _wavg(_drawn(rs), "fps"),
                    "low": _wavg(_drawn(rs), "low"), "w": _wavg(rs, "w")} for pk, rs in by.items()}
        cur = getattr(self, "_sessions", {}).get(int(appid))
        live = None
        if cur:
            live = {"preset": cur["preset"], "min": round(_played(cur) / 60), "samples": len(cur["fps"]),
                    "target": cur.get("target"), **_live_stats(cur),
                    # block U2.1: when the APU starts being read and when the session is saved, from the rules here
                    "warmup_min": WARMUP_S // 60, "save_min": MIN_SESSION_S // 60}
        return {"presets": out, "live": live, "history": _timeline(int(appid), lst, sids), "regress": _regression(kept, goal, fps),
                "sids": sids,  # every session's identity (block U2.1): history shows the latest 12
                "appid": int(appid), "goal": goal, "fps": fps,
                "group": _session_group(lst, goal, fps) if goal and fps else None}

    async def get_lab(self, appid: int) -> dict:
        try:
            return json.loads(LAB_FILE.read_text()).get(str(appid), {})
        except Exception:
            return {}

    async def get_battery(self, appid: int) -> dict:
        """Battery and measured power draw for this game per profile (average W, minutes)."""
        try:
            await asyncio.to_thread(self._surely_theirs, appid)  # (it may wait for a save)
            log = getattr(self, "_power_log", None)
        except OSError:
            log = None  # whose what's in memory is isn't known now: the file's is of who they're of
        if log is None:
            try:
                log = _power_logged()
            except (OSError, ValueError):
                log = {}  # (only what's shown)
        by = log.get(str(appid))
        measured = {p: {"w": round(e["wh"] * 3600 / e["secs"], 1), "min": round(e["secs"] / 60)}
                    for p, e in (by if isinstance(by, dict) else {}).items() if isinstance(e, dict) and isinstance(e.get("wh"), (int, float)) and isinstance(e.get("secs"), (int, float)) and e["secs"] >= 60}
        return {**_battery(), "measured": measured}

    async def _wait_closed(self, appid: int) -> bool:
        """True once no process of the game or its Wine prefix has been alive for CLOSED_QUIET_S seconds and
        the watcher has finished its close. Immediate when the game was closed long ago; waits up to
        CLOSED_WAIT_S for a game that is still closing."""
        deadline = time.monotonic() + CLOSED_WAIT_S
        while True:
            busy = appid in getattr(self, "_watch_active", set()) or await asyncio.to_thread(_game_running, appid)
            if busy:
                self._last_seen = {**getattr(self, "_last_seen", {}), appid: time.monotonic()}
            elif time.monotonic() - getattr(self, "_last_seen", {}).get(appid, -1e9) >= CLOSED_QUIET_S:
                return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(1)

    def _gfx_start(self, appid: int):
        """At launch: compare with what was written. New differences already here came from outside the game.
        If the plugin started with the game already running, nothing can be said about who changed what."""
        if not hasattr(self, "_gfx"):
            self._gfx = {}
        due = self.__dict__.setdefault("_gfx_due", set())
        due.discard(appid)
        try:
            self._surely_theirs(appid)
        except OSError as f:  # (it's begun at the next look instead)
            self._power_failed(f"of {appid} not looked at yet", f)
            self._gfx.pop(appid, None)
            due.add(appid)
            return
        rec = _get_applied(appid)
        if not rec:
            self._gfx.pop(appid, None)
            return
        t0 = _game_t0(appid) or time.time()
        late = time.time() - t0 > 20  # detected late (plugin restart): launch-time state unknown
        rows = _compare_applied(appid, rec)
        known = rec.get("known") or {}
        pre = {} if late else {r["key"]: "pre" for r in rows
                               if not r["kept"] and known.get(r["gkey"]) != str(r["now"])}
        if pre:
            decky.logger.info(f"Graphics {appid}: {len(pre)} settings already differ at launch: {sorted(pre)}")
        self._gfx[appid] = {"t0": None if late else t0, "first": pre, "times": _write_times(appid, rec)}

    def _watch_graphics(self, appid: int):
        """While playing: when a written file (or registry section) is rewritten, note which settings now differ
        and when they were written (who changed them), that the game uses that file, and the values seen."""
        if appid in getattr(self, "_gfx_due", ()):
            return self._gfx_start(appid)
        owner = _standing(appid)
        if not self._still_theirs(appid):
            return
        g = getattr(self, "_gfx", {}).get(appid)
        if g and _not_its_turn(appid):
            return  # what's played may be another game
        rec = _get_applied(appid) if g else None
        if not g or not rec:
            return
        now_t = _write_times(appid, rec)
        touched = {p: tm for p, tm in now_t.items() if tm is not None and tm != g["times"].get(p)}
        if not touched:
            return
        g["times"] = now_t
        rows = _compare_applied(appid, rec)
        if _changed_since(appid, owner):
            return
        _mark_confirmed(appid, touched, owner)
        by_key = {c["key"]: _place(appid, c) for c in _known_changes(rec)}
        for r in rows:
            if not r["kept"] and r["key"] not in g["first"]:
                when = touched.get(by_key.get(r["key"])) or time.time()
                g["first"][r["key"]] = when
                since = f"{int(when - g['t0'])} s after launch" if g["t0"] else "(launch time unknown)"
                decky.logger.info(f"Graphics {appid}: {r['key']} {r['applied']} → {r['now']} {since}")
        seen = _load_seen(appid)
        if keeper.remember_seen(seen, {r["key"]: r["now"] for r in rows}):
            _save_seen(appid, seen)

    async def _check_graphics(self, appid: int, gone=None) -> bool:
        """At every close: does the file still hold what SweetSpot wrote? Emits the result. True: it was noted, and told if the
        shortcut is still that game. False if nothing was applied, or it was applied during this session (the game hasn't used it yet)."""
        if not self._still_theirs(appid):
            return False
        whose, rec = _whose_record(appid), _get_applied(appid)
        g = getattr(self, "_gfx", {}).pop(appid, None)
        when = _applied_when(rec or {})
        if not rec or (g and g["t0"] and (when or 0) >= g["t0"]) or (not g and (when or 0) > time.time() - 60):
            return False
        if g:
            self._gfx[appid] = g  # last look: a change written on exit counts from now
            try:
                await asyncio.to_thread(self._watch_graphics, appid)
            finally:
                self._gfx.pop(appid, None)
        rows = await asyncio.to_thread(_compare_applied, appid, rec)
        if gone and await gone():
            return False
        if len(_known_changes(rec)) < len(rec.get("changes") or []):
            return False  # part of it can't be read back: neither changed nor as it was left can be said of the whole
        known = rec.get("known") or {}
        # Differences already reported (same value as last time) are not reported again
        new_rows = [r for r in rows if r["kept"] or known.get(r["gkey"]) != str(r["now"])]
        split = keeper.classify(new_rows, (g or {}).get("first") or {}, (g or {}).get("t0"))
        game_now = {r["gkey"] for r in split["game"]}
        conf = keeper.confidence(_load_profile(appid), rec.get("preset"))

        def noted(last):
            """(In the records' turn: neither of them changes till both are written.)"""
            now = _get_applied(appid)
            if not _same_applied(now, rec):
                return None  # restored or applied again since it was looked at: it says nothing of what there is now
            theirs = now["known"] or {}
            other = {k for k in known.keys() | theirs.keys() if known.get(k) != theirs.get(k)}  # another process's check has already said of these
            # The game resetting a setting at launch counts once as a suspicion; if it does it again after being
            # written again, it is the game's own doing: not written any more. Written again is another application, and that both can be told apart
            suspects, seen_in = set(last.get("game_suspects") or []), last.get("suspected_at")
            seen_in = {k: v for k, v in (seen_in if isinstance(seen_in, dict) else {}).items() if k in suspects}
            sets = set(last.get("game_sets") or [])
            for k in sorted(game_now - sets):  # (also one that another look noted: it may not have seen who changed it, and the same application isn't counted twice)
                before = _applied_when({"at": seen_in.get(k)})
                if before is not None and when is not None and before != when:
                    sets.add(k)
                    suspects.discard(k)
                    seen_in.pop(k)
                else:  # the first time, or it can't be told that it isn't
                    suspects.add(k)
                    if before is None and when is not None:
                        seen_in[k] = when
            if sets != set(last.get("game_sets") or []):
                last["game_sets"] = sorted(sets)
            last.update(game_suspects=sorted(suspects), suspected_at=seen_in)
            its = {r["gkey"] for r in rows} & sets  # (what's compared leaves out those it already was known to set)
            kept = len([r for r in rows if r["kept"] and r["gkey"] not in its])
            last.update(verified=kept, total=len(rows) - len(its), confidence=conf, checked_at=time.strftime("%d/%m %H:%M"))
            now["known"] = {**{r["gkey"]: str(r["now"]) for r in rows if not r["kept"] and r["gkey"] not in other | sets},
                            **{k: v for k, v in theirs.items() if k in other - sets}}
            now.pop("migrated", None)
            return its, now, kept
        try:
            with _record_turn(appid, whose):  # (what was looked at was this one's)
                done = _change_last(appid, noted, whose)
                if done is None:
                    decky.logger.info(f"Graphics {appid}: applied or restored as it was checked, or it can't be read now; left for the next close")
                    return False
                confirmed_game, now, kept = done
                _write_own(_applied_file(appid), json.dumps(now))
        except _ChangedHands:
            return False
        if confirmed_game:
            decky.logger.info(f"Graphics {appid}: the game sets {sorted(confirmed_game)} itself; not written again")
        counted = len(rows) - len(confirmed_game)
        decky.logger.info(f"Graphics check {appid}: {kept}/{counted} kept, game {sorted(game_now)}, "
                          f"menu {[r['key'] for r in split['menu']]}, outside {[r['key'] for r in split['outside']]}, "
                          f"already known {len(rows) - len(new_rows)}")
        m = i18n.display_map(_read_profile_file(appid))
        lab = lambda rs: [i18n.tx(r["label"], m) for r in rs][:3]  # noqa: E731
        by = "user" if split["menu"] else "outside" if split["outside"] else "game" if split["game"] else "ok"
        if not await self._surely_still(appid, whose):
            decky.logger.info(f"Graphics check {appid}: noted and not told, for the shortcut may be another game by now")
            return True
        await decky.emit("ally_event", "status", appid, json.dumps({
            "preset": rec.get("preset"), "total": counted, "kept": kept, "confidence": conf,
            "changed": lab(split["menu"]), "outside": lab(split["outside"]), "game": lab(split["game"]),
            "n_game": len(split["game"]), "n_menu": len(split["menu"]), "n_outside": len(split["outside"]),
            "game_dropped": bool(confirmed_game), "by": by}))
        return True

    async def _surely_still(self, appid: int, whose: str) -> bool:
        """Right before telling something of a game: the shortcut is still the one it's of (whose: _whose_record's), for all that can be told. What's told bears the name of whichever it opens by then."""
        await self._shortcuts_whole(appid)  # (Steam may be saving them just now)
        try:
            return _whose_record(appid) == whose and not _changed_since(appid, whose)
        except OSError:
            return False

    async def _shortcuts_whole(self, appid: int):
        """Steam may be writing its shortcuts just when a game opens or closes: a moment to let it finish."""
        for _ in range(SHORTCUTS_WAIT):
            if int(appid) < STEAM_SHORTCUT_MIN or installs.shortcuts(STEAM).sure:
                return
            await asyncio.sleep(1)

    @_settled
    async def _on_start(self, appid: int):
        await self._shortcuts_whole(appid)
        decky.logger.info(f"Game started: {appid}")
        if self._learning_app() == appid:  # opened by "Learn this game": no session, no checks, no caps
            lr = getattr(self, "_learn", None)
            if lr and lr.get("active") and lr["appid"] == appid:
                lr["started"].set()
            else:  # opened late, or still open after a plugin restart: close it, its exit restores the file
                self._learn_owner = {"appid": appid, "until": None}
                asyncio.get_event_loop().create_task(self._learn_orphan(appid, 30))
            return
        if not hasattr(self, "_sessions"):
            self._sessions = {}
        failed, start = self._sessions.get(appid), getattr(self, "_starts", {}).get(appid)  # (failed: one closed isn't there. A first time that failed half way, and this is the watcher's next try; or what another launch left)
        b0 = _battery()
        # t0: wall clock, to compare with log file times; m0/boot0: monotonic and boot clocks, for time played and sleep
        self._sessions[appid] = {"who": _tenant(_who(appid)), "owner": _session_owner(appid), "start": start, "t0": time.time(), "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME), "preset": (_get_last(appid) or {}).get("preset") or "sin_perfil",
                                 "fps": [], "apu_s": 0.0, "apu_n": 0, "build": _buildid(appid), "version": _version_now(appid),
                                 "bat0": b0["pct"], "plug0": b0["status"] != "Discharging", "situ": _situation()}
        try:
            self._sessions[appid]["roots"] = _root_leads(appid)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Where {appid} was opened: {e}")
        try:  # the priority and FPS target at launch: a session whose context is missing still knows them
            g0 = _game_goal(appid)
            self._sessions[appid].update(goal0=g0, target0=_game_fps(appid, g0))
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session goal {appid}: {e}")
        try:
            self._drop_obsolete(appid)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Limits waiting for {appid}: {e}")
        try:  # what it's played with, or against: whatever's offered from now on says nothing of it, nor it of that
            # (already open when the plugin was loaded: what there is now isn't that; what was noted then is looked for in _open_session)
            if failed is None or None not in (start, failed.get("start")) and start != failed["start"]:
                self._sessions[appid]["tune0"] = _tune_kept(appid) if getattr(self, "_watch_ticked", False) else None
            else:  # the same launch, or there's no telling: what the first try saw, if it was the same game's, and never what there is by now
                self._sessions[appid]["tune0"] = failed.get("tune0") if start is not None and start == failed.get("start") and failed.get("who") == self._sessions[appid]["who"] else None
        except Exception as e:  # noqa: BLE001  (without it the session teaches nothing)
            decky.logger.error(f"What was learned of {appid} as it was opened: {e}")
        self._steam_sync(appid)
        try:  # a controlled trial's session (armed before the game opened), or a restoration due at launch
            late = not getattr(self, "_watch_ticked", False)
            trig = getattr(self, "_boot_trigger", "start") if late else f"launch:{appid}:{int(time.time() * 1000)}"
            tag = await asyncio.to_thread(self._tr().launch, appid, self._trial_ctx(appid), trig)
            tr = await asyncio.to_thread(self._tr().get, appid) or {}  # (never on the event loop: it may be waiting for the console)
            if (tr.get("state") or "") in trial.RESTORE:
                # the second limit may still be in the game's profile: this session's power isn't the one recorded
                # until the restoration is read back (normally in seconds, inside the warm-up)
                self._sessions[appid]["trial_restoring"] = True
            if tag:
                self._sessions[appid]["trial"] = {**tag, "scene": tr.get("scene"), "graphics": tr.get("graphics"),
                                                  "confirmed": bool(tr.get("confirmed"))}
                self._sessions[appid]["apu_t"] = []
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Trial at launch {appid}: {e}")
        try:  # what it starts with: the profile SweetSpot is handing to Steam now, not an older one
            st = _get_last(appid) or {}
            self._note_ctx(appid, screen=_screen_now(),
                           plugged=_plugged_now(b0),
                           steam_watts=(st.get("steam") or {}).get("watts"), **self._ctx_now(appid))
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Session context {appid}: {e}")
        if not getattr(self, "_watch_ticked", False):
            self._sessions[appid]["late"] = True  # already running when the plugin loaded
        ses = self._sessions[appid]

        def kept():
            w = _native_get().get(str(appid)) if not _not_its_turn(appid) else None
            if w and self._power_backend() == "helper" and self._watts_undecided(appid):
                self.__dict__.setdefault("_undecided", set()).add(appid)
                w = None
            return w
        if kept() and await asyncio.to_thread(self._native_ok):
            if self._power_backend() == "helper":
                try:
                    self._drop_obsolete(appid)  # (the player may have chosen something else since)
                except Exception as e:  # noqa: BLE001
                    decky.logger.error(f"Limits waiting for {appid}: {e}")
            with _LIMIT_LOCK:
                w = kept() if self._sessions.get(appid) is ses and not ses.get("closing") else None
                new = bool(w) and ses.get("power_w") != int(w)  # (else it has just been accepted here, and is being written)
                if new:
                    self._accept_now(ses, int(w))
            if new and self._power_backend() == "helper":  # with SteamOS Manager, Steam applies the game's profile itself
                await asyncio.to_thread(self._put_limit, appid, ses, int(w))
        await decky.emit("ally_event", "started", appid, "")
        await self._identify(appid)
        asyncio.get_event_loop().create_task(self._launch_notice(appid))
        try:
            await asyncio.to_thread(self._gfx_start, appid)
        except Exception as e:
            decky.logger.error(f"Graphics check at launch {appid}: {e}")
        profile = _load_profile(appid)
        ses = self._sessions[appid]
        ses["target"] = (((profile or {}).get("presets") or {}).get(ses["preset"]) or {}).get("target_fps")
        spec = (profile or {}).get("capture")
        LEARN_DIR.mkdir(parents=True, exist_ok=True)
        if spec:
            vals = await asyncio.to_thread(_read_values, appid, spec)
            (LEARN_DIR / f"{appid}.last.json").write_text(json.dumps(vals))
            return
        if ((profile or {}).get("unsupported") or {}).get("file"):
            return  # it's known which file it is, and it can't be read: none is looked for in its place
        # without a prefix it may be native: the folders looked at when it closes are recorded now too
        sc = await asyncio.to_thread(_search_scope, appid, True)
        snap = await asyncio.to_thread(discovery.snapshot, sc["prefix"], sc["install"], sc["native"])
        (LEARN_DIR / f"{appid}.passive.json").write_text(json.dumps(snap))

    async def _session_lost(self, appid: int, who: str) -> str:
        """The shortcut stands for another game than the one that was open, or it can't be told: nothing more of the
        session is kept. What was queued waits for its game."""
        decky.logger.info(f"{appid} opens another program since it was started: the session isn't kept")
        _session_closed(appid, getattr(self, "_sessions", {}).pop(appid, None) or {})
        try:
            if self._tr().session(appid) is not None:  # its trial's session ends too, not valid
                (getattr(self, "_trial_out", None) or {}).pop(appid, None)
                await asyncio.to_thread(self._tr().close, appid, {"ok": False, "why": "short"})
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Trial at close {appid}: {e}")
        lock = self.__dict__.setdefault("_file_locks", {}).setdefault(appid, asyncio.Lock())

        async def settle():
            async with lock:
                try:
                    self._settle_install(appid)
                except Exception as e:  # noqa: BLE001  (another process is writing its files, there's no room, or whose it is can't be read: it's done the next time it's looked at)
                    decky.logger.error(f"What belongs to {appid}'s program: {e}")
                    self.__dict__.setdefault("_queue_stuck", set()).add(appid)  # what was queued goes on waiting
                    return
                _claims_again(appid, who)
        if lock.locked():  # an Optimize pressed meanwhile may be waiting for this very close to end
            asyncio.get_event_loop().create_task(settle())
        else:
            await settle()
        if int(appid) >= STEAM_SHORTCUT_MIN and (_get_last(appid) or {}).get("gfx_pending"):
            try:
                now = _whose_record(appid)  # (what's found of its turn is of this one)
                if _not_its_turn(appid):
                    _change_last(appid, lambda x: x.update(gfx_waits=True) if x.get("gfx_pending") else None, now)
            except OSError as e:
                self.__dict__.setdefault("_queue_stuck", set()).add(appid)  # (it goes on waiting, noted or not)
                decky.logger.error(f"What waits for {appid}: {e}")
        return "lost"

    async def _on_exit(self, appid: int):
        done = None
        try:
            done = await self._look_at_close(appid)
        finally:
            pend = (_get_last(appid) or {}).get("gfx_pending") if done not in ("lost", "learning") else None
            if pend:
                # In its own task, and only now: apply_graphics keeps the game's files to itself while it waits until the
                # watcher has finished this close
                asyncio.get_event_loop().create_task(self._apply_queued(appid, pend))

    async def _look_at_close(self, appid: int) -> str | None:
        """What a session leaves. → "learning" (a preset learning run's), "lost" (_session_lost) or None."""
        decky.logger.info(f"Game closed: {appid}")
        closed = _closed_whose(appid, getattr(self, "_sessions", {}).get(appid))  # (before anything's waited for)
        if self._learning_app() == appid:
            lr = getattr(self, "_learn", None)
            if lr and lr.get("active") and lr["appid"] == appid:
                lr["closed"].set()
            else:
                self._learn_owner = None
                try:
                    await asyncio.to_thread(_learn_restore, appid)
                except Exception as e:
                    decky.logger.error(f"Learning {appid}, restoring after exit: {e}")
            return "learning"
        if (ses := getattr(self, "_sessions", {}).get(appid)) is not None:
            ses["closing"] = True  # from here its limits aren't the console's any more
        await asyncio.to_thread(self._power_closed)
        await self._shortcuts_whole(appid)
        ses = getattr(self, "_sessions", {}).get(appid)
        if ses and (ses.get("who") != _tenant(_who(appid)) or _not_its_turn(appid)):
            # the shortcut was changed while the game was open, or it isn't known which game it opened: this session is
            # nobody's to judge
            return await self._session_lost(appid, ses["who"])
        _another_now(appid)  # (notes whose it is, if nothing did)
        who, owner, patience = _tenant(_who(appid)), _standing(appid), True

        async def gone():  # it changed while this close was being looked at: the rest isn't this game's
            nonlocal patience
            if patience:
                await self._shortcuts_whole(appid)
                patience = not _unknown_owner(appid)  # (still cut after a wait: the rest of the close doesn't wait again)
            return bool(_changed_since(appid, owner))
        if ses and ses.get("m0") and time.monotonic() - ses["m0"] >= SHORT_S:
            # (only what led to the same folder as it was opened and as it's closed: a link turned meanwhile says nothing of where it was played, nor
            # does a game that was already open when the plugin loaded)
            try:
                now = {} if ses.get("late") else await asyncio.to_thread(_root_leads, appid)
                await asyncio.to_thread(_search_scope, appid, True, {k: x[0] for k, x in now.items() if (ses.get("roots") or {}).get(k) == x})
            except Exception as e:  # noqa: BLE001  (a disk that can't be read now: the session is filed all the same)
                decky.logger.error(f"Where {appid} was played: {e}")
        if getattr(self, "_power_dirty", 0):
            self._save_power_log()
        try:
            crash = self._check_crash(appid)
            if crash:
                await decky.emit("ally_event", "crash", appid, json.dumps(crash, ensure_ascii=False))
        except Exception as e:
            decky.logger.error(f"Crash detection {appid}: {e}")
        rec = None
        ses = getattr(self, "_sessions", {}).get(appid)
        played = time.monotonic() - ses["m0"] if ses and ses.get("m0") else 0
        unread: set = set()  # (of the player's own values, by any look at what it was played with: it's kept, but nothing's learned from it)
        if ses is not None:
            try:
                # judged at the close: Steam writes the game's profile a few seconds after it starts
                with _own_looks(unread):
                    ses["learn"] = {} if ses.get("mixed") or (ses.get("trial") or {}).get("id") or self._trial_dirty(ses) \
                        or {"fps_limit", "goal", "target"} & set(ses.get("varied") or []) \
                        else await asyncio.to_thread(self._learn_context, appid)
            except Exception as e:
                decky.logger.error(f"Learning context {appid}: {e}")
        if ses is not None and ses.get("whole0"):
            ses["whole1"] = await asyncio.to_thread(self._whole, appid)
        if ses is not None and (ses.get("trial") or {}).get("n") == 2:  # (what its second session is judged by)
            for again in (True, False):  # never on the event loop: it may be waiting for the console. Whether it's cancelled meanwhile is looked at after
                try:
                    ses["trial_read"] = await asyncio.to_thread(self._tr().get, appid) or {}
                    break
                except Exception as e:  # noqa: BLE001
                    decky.logger.error(f"Trial at close {appid}: {e}")
                    if again:
                        await asyncio.sleep(TRIAL_AGAIN_S)
        if await gone():
            return await self._session_lost(appid, who)
        try:
            if ses is not None:
                ses["filed_for"] = owner
            with _own_looks(unread):
                rec = self._close_session(appid)
            if self.__dict__.get("_unfiled") or "waits" in (ses or {}):  # (another close may have got to it already)
                filed = await asyncio.to_thread(self._file_waiting, (ses or {}).get("waits"))
                if ses is not None and "waits" in ses:  # (what's said of this one, and not of another's; one too short to be kept isn't among them)
                    ses["filed"] = filed
        except Exception as e:
            decky.logger.error(f"Session recording {appid}: {e}")
        if ses is not None and ses.get("filed") is False:  # (another process has given its data to another game, or it can't be told)
            return await self._session_lost(appid, who)
        try:
            # the trial's session ends (recorded or too short), then its temporary limit's recovery
            if self._tr().session(appid) is not None:
                out = (getattr(self, "_trial_out", None) or {}).pop(appid, None)
                if out is not None and rec is not None:
                    out["sid"] = evidence.sid(rec)
                await asyncio.to_thread(self._tr().close, appid, out or {"ok": False, "why": "short"})
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Trial at close {appid}: {e}")
        if rec and unread:
            decky.logger.info(f"Learning {appid}: {UNREAD_CLOSE}")
        if rec and not unread and rec.get("goal") in optimal.GOALS and rec.get("target"):
            try:
                with _own_looks(unread):
                    await asyncio.to_thread(self._reconsider, appid, rec, owner, ses.get("tune0"))
            except Exception as e:  # noqa: BLE001
                decky.logger.error(f"Reconsidering what was learned {appid}: {e}")
        if rec and not unread and rec.get("opt") and ((rec.get("ev") or {}).get("graphics") or {}).get("ok"):
            try:
                await self._learn_from(appid, rec, gone, owner=owner, opened=ses.get("tune0"))
            except Exception as e:
                decky.logger.error(f"Learning from the session {appid}: {e}")
        if await gone():
            return await self._session_lost(appid, who)
        try:
            await self._check_graphics(appid, gone)
        except Exception as e:
            decky.logger.error(f"Verification {appid}: {e}")
        try:
            await self._close_notice(appid, closed)
        except Exception as e:
            decky.logger.error(f"Close notice {appid}: {e}")
        if await gone() and not _unknown_owner(appid):
            return await self._session_lost(appid, who)
        passive = LEARN_DIR / f"{appid}.passive.json"
        if _unknown_owner(appid):
            passive.unlink(missing_ok=True)  # whose settings changed can't be told
        if passive.exists():
            before = json.loads(passive.read_text())
            passive.unlink()
            sc = await asyncio.to_thread(_search_scope, appid, True)
            if await gone():
                return await self._session_lost(appid, who)
            if not sc["prefix"].exists():
                if not sc["is_native"]:
                    return
                if played >= SHORT_S:
                    _install_note(appid, native=True)
            if played >= SHORT_S:
                (LEARN_DIR / f"{appid}.closes").write_text(str(_closes(appid) + 1))
            res = await asyncio.to_thread(discovery.learn, before, sc["prefix"], sc["install"], True,
                                          sc["native"])
            # a file the game changed while playing is its own, if it really holds graphics settings
            # (a copy the game refreshes on its own, a template or backup, isn't its settings: only Learn, where the
            # player changes the graphics on purpose, may show that such a file is the one in use)
            best = discovery.passive_pick(res)
            if not best:
                found = await asyncio.to_thread(_discover, sc)
                best, _ = discovery.choose(found, sc["hints"], _closes(appid))
            if await gone():
                return await self._session_lost(appid, who)
            if best and not _found_unread(appid):
                (LEARN_DIR / f"{appid}.closes").unlink(missing_ok=True)
                spec = _save_discovered(appid, best, "automático")
                await decky.emit("ally_event", "detected", appid, str(len(spec["keys"])))
            return
        last = LEARN_DIR / f"{appid}.last.json"
        spec = (_load_profile(appid) or {}).get("capture")
        if spec and last.exists():
            before = json.loads(last.read_text())
            after = await asyncio.to_thread(_read_values, appid, spec)
            if await gone():
                return await self._session_lost(appid, who)
            last.unlink()
            try:
                pk = _preset_key(spec)
                if pk and before.get(pk) != after.get(pk):  # the game wrote it, not SweetSpot
                    _record_preset_snapshot(appid, spec, after)
            except Exception as e:
                decky.logger.error(f"Preset snapshot {appid}: {e}")
            seen = _load_seen(appid)
            if keeper.remember_seen(seen, before) | keeper.remember_seen(seen, after):
                _save_seen(appid, seen)
            changed = [k for k in after if before.get(k) != after[k]]
            if before and changed and not _get_last(appid):  # with a profile applied, _check_graphics already notifies
                await decky.emit("ally_event", "changed", appid, str(len(changed)))

    async def _main(self):
        USER_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        self._loop = asyncio.get_event_loop()
        if CAP_MARK.exists():  # left over from an older version that set gamescope's limit itself
            _gamescope_cap(0)
        try:
            # On the event loop on purpose: no call from the panel is served until the data is in its new shape
            _migrate_data()
        except Exception as e:
            decky.logger.error(f"Migrating saved data: {e}")
        try:
            self._pdc_heal()
        except OSError as e:
            decky.logger.error(f"Setting aside what waited for Power Control: {e}")
        self._settle_installs()
        running = set()
        try:
            running = _running_appids()
            for f in LEARN_DIR.glob("*.orig.json") if LEARN_DIR.exists() else []:
                a = int(f.name.split(".")[0])  # a "Learn this game" run was cut short
                if a in running:
                    self._learn_owner = {"appid": a, "until": None}  # restored when the game quits
                else:
                    _learn_restore(a)
        except Exception as e:
            decky.logger.error(f"Restoring after an interrupted learning run: {e}")
        try:
            # a write to a game's files cut short (the plugin or the console stopped): undone now if the game is closed,
            # else before the next Optimize or Restore of that game
            await self._recover_pending(running)
        except Exception as e:
            decky.logger.error(f"Recovering an interrupted write: {e}")
        try:
            # graphics queued by Optimize for a game that closed while the plugin wasn't running
            for f in APPLIED_DIR.glob("*.last.json") if APPLIED_DIR.exists() else []:
                a = f.name.split(".")[0]
                pend = (json.loads(f.read_text()) or {}).get("gfx_pending") if a.isdigit() else None
                if pend and int(a) not in running:
                    asyncio.get_event_loop().create_task(self._apply_queued(int(a), pend))
        except Exception as e:
            decky.logger.error(f"Queued graphics at load: {e}")
        self._load_base()
        if self._tdp_base is not None and await asyncio.to_thread(self._power_backend) == "steamos-manager":
            # left by an older version: with SteamOS Manager the limits live in each game's Steam profile now
            self._tdp_base = None
            POWER_BASE.unlink(missing_ok=True)
        if self._tdp_base is not None:
            asyncio.get_event_loop().create_task(self._restore_stale_base())
        try:
            # controlled trials first (block U2.2): a session cut short doesn't count; a temporary limit that may
            # still be in a game's profile is checked now if the game runs, else when it next opens
            self._boot_trigger = f"start:{int(time.time() * 1000)}"
            await asyncio.to_thread(self._tr().start, self._boot_trigger, running)
        except Exception as e:  # noqa: BLE001
            decky.logger.error(f"Trials at load: {e}")
        self.watch_task = asyncio.get_event_loop().create_task(self._watch())
        self.older_task = asyncio.get_event_loop().create_task(self._yield_to_newer())
        decky.logger.info("SweetSpot loaded")

    async def _yield_to_newer(self):
        """A backend Decky lost track of stops watching games once a newer one runs: it stays idle, without exiting
        (Decky v4 hangs when a plugin process it no longer tracks closes its connection), until Decky restarts."""
        while True:
            await asyncio.sleep(STALE_CHECK_S)
            newer = await asyncio.to_thread(_newer_backends)
            if newer:
                if getattr(self, "watch_task", None):
                    self.watch_task.cancel()
                for task in list(getattr(self, "_following", {}).values()):
                    task.cancel()
                self._sessions = {}
                if self.__dict__.get("_unfiled"):  # (it has no more closes to file them at)
                    await asyncio.to_thread(self._file_waiting)
                decky.logger.warning(f"A newer SweetSpot backend runs next to this one (pid {newer[0]}): this one is idle")
                return

    async def _unload(self):
        for task in (getattr(self, "watch_task", None), getattr(self, "older_task", None),
                     *getattr(self, "_following", {}).values()):  # (still queued: the next start writes it)
            if task is not None:
                task.cancel()
        self._leaving = True
        for s in list(getattr(self, "_sessions", {}).values()):
            s["closing"] = True  # (one still being written doesn't come after it)
        await asyncio.to_thread(self._native_restore)
        if _TDP_HELPER is not None:
            try:
                _TDP_HELPER.stdin.close()
                _TDP_HELPER.wait(timeout=2)
            except Exception:
                _TDP_HELPER.kill()
        decky.logger.info("SweetSpot unloaded")

    async def _uninstall(self):
        pass


for _name, _fn in list(vars(Plugin).items()):  # every method the panel calls about one game (see _settled)
    if not _name.startswith("_") and asyncio.iscoroutinefunction(_fn) \
            and list(inspect.signature(_fn).parameters)[1:2] == ["appid"]:
        setattr(Plugin, _name, _settled(_fn))
del _name, _fn
