"""A clean install, simulated: one run of SweetSpot's backend against fictional games, printed as JSON.

Run by tests/test_clean_install.py in its own process, once per device and variant:

    python3 tests/clean_env.py rog_ally_x|steam_deck_lcd bare|dist|history

Everything happens in a temporary directory (fake sysroot, Decky dirs, HOME and Steam library from
tests/test_device.py). The network, every subprocess (busctl, gamescopectl, Claude...) and the host's power and
display state are replaced by doubles, so the result doesn't depend on the machine running it and nothing outside the
temporary directory is written. Variants:

- bare: no bundled profiles, no per-game scale catalogue and no Ludusavi index.
- dist: what the published zip ships (profiles, catalogue, the index if it was generated).
- history: dist, and the same cases are run twice: the second run starts from the data the first one left.

The script reports what it observes; tests/test_clean_install.py decides what is required and what is a known defect.
"""
import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

DEVICE, VARIANT = sys.argv[1], sys.argv[2]
assert DEVICE in ("rog_ally_x", "steam_deck_lcd") and VARIANT in ("bare", "dist", "history"), sys.argv
if os.geteuid() == 0:
    raise SystemExit("Run it without root")

BLOCKED = []


def _blocked(name):
    def f(*a, **k):
        cmd = a[0] if a else k.get("args")
        BLOCKED.append(f"{name}:{Path(str(cmd[0] if isinstance(cmd, (list, tuple)) else cmd)).name}")
        raise OSError(f"{name} blocked in tests")
    return f


subprocess.run = _blocked("subprocess.run")
subprocess.Popen = _blocked("subprocess.Popen")
subprocess.check_output = _blocked("subprocess.check_output")
socket.socket.connect = _blocked("socket.connect")
socket.create_connection = _blocked("socket.create_connection")

import atexit  # noqa: E402
import tempfile  # noqa: E402

# macOS has no CLOCK_BOOTTIME, which SteamOS's sleep detection uses. Tests only: a boot clock that doesn't sleep
# (time spent asleep is never simulated here). SWEETSPOT_TEST_NO_BOOTTIME simulates its absence on Linux.
if os.environ.get("SWEETSPOT_TEST_NO_BOOTTIME") and hasattr(time, "CLOCK_BOOTTIME"):
    del time.CLOCK_BOOTTIME
if not hasattr(time, "CLOCK_BOOTTIME"):
    _clock_gettime = getattr(time, "clock_gettime", None)
    time.CLOCK_BOOTTIME = -7  # never a real clock id

    def _gettime(clk, _real=_clock_gettime):
        if clk == time.CLOCK_BOOTTIME:
            return time.monotonic()
        return _real(clk)
    time.clock_gettime = _gettime

# SWEETSPOT_TEST_MINUTE ("2031-05-06 07:08"): the hour every session saved in this run says, whatever the wall clock does meanwhile. Two runs to
# be compared (tests/test_package.py) share it: without it, a session one of them saves just after the minute changes says another. Only the format
# sessions are saved with: everything else goes on by the real clock.
if os.environ.get("SWEETSPOT_TEST_MINUTE"):
    _strftime, _minute = time.strftime, time.strptime(os.environ["SWEETSPOT_TEST_MINUTE"], "%Y-%m-%d %H:%M")

    def _at_that_minute(fmt, *t):
        return _strftime(fmt, _minute) if fmt == "%Y-%m-%d %H:%M" and not t else _strftime(fmt, *t)
    time.strftime = _at_that_minute

# SWEETSPOT_TEST_LATE: halfway through each session trial_flow plays, the machine takes 0.6 s, enough for a whole second more once rounded, and the clock that goes on
# asleep, 6 s, what SweetSpot takes for a sleep. They go on by themselves, and nobody waits.
_LATE = [0.0, 0.0]
if os.environ.get("SWEETSPOT_TEST_LATE"):
    _mono, _clock = time.monotonic, time.clock_gettime
    time.monotonic, time.clock_gettime = lambda: _mono() + _LATE[0], lambda c: _clock(c) + (_LATE[1] if c == time.CLOCK_BOOTTIME else 0)

# Path.home() and DECKY_PLUGIN_SETTINGS_DIR are read at import by some modules (ludusavi.FRESH, the native
# placeholders): point both into a temporary home before importing anything of SweetSpot's
OWN = Path(tempfile.mkdtemp(prefix="sweetspot-clean-"))
os.environ["HOME"] = str(OWN / "home")
os.environ["DECKY_PLUGIN_SETTINGS_DIR"] = str(OWN / "settings")
os.environ.pop("XDG_CONFIG_HOME", None)
os.environ.pop("XDG_DATA_HOME", None)
(OWN / "home").mkdir()
atexit.register(shutil.rmtree, OWN, True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_device as t  # noqa: E402  (builds the fake sysroots in its own temporary directory)

atexit.register(shutil.rmtree, t.TMP, True)

os.environ["SWEETSPOT_SYSROOT"] = str(t.ROOTS[DEVICE])
m = t.import_main()
for d in (m.STEAM, m.HOME, m.DISCOVERED_DIR, m.BACKUP_DIR, m.RESEARCH_LOCAL.parent, m.SESSIONS.parent):
    if not d.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError(f"not isolated: {d}")
for d in (Path.home(), m.ludusavi.FRESH):
    if not d.resolve().is_relative_to(OWN.resolve()):
        raise RuntimeError(f"not isolated: {d}")

# Host state the backend would otherwise read from the real machine
REAL_SIZE = m._size_set  # these made-up games don't say their resolution: taken as said, except where that's what's looked at
m._size_set = lambda *a, **k: [1920, 1080]
m.DRM = Path(tempfile.mkdtemp(prefix="sweetspot-drm-"))  # a made-up console's own screen, connected; nothing outside
atexit.register(shutil.rmtree, m.DRM, True)
for _c, _s in (("card0-eDP-1", "connected"), ("card0-DP-1", "disconnected"), ("card0-Writeback-1", "unknown")):
    (m.DRM / _c).mkdir()
    (m.DRM / _c / "status").write_text(_s + "\n")
m._situation = lambda: "bateria"
m._game_running = lambda a: False
m._http_json = lambda *a, **k: None
m.research.claude_bin = lambda home: None  # no Claude Code on a clean install

if VARIANT == "bare":
    empty = t.TMP / "no-profiles"
    empty.mkdir()
    m.PROFILES_DIR = empty
    m.optimal.CATALOGUE.clear()
    m.ludusavi.DATA = t.TMP / "no-index.json.gz"
    m.ludusavi._index = m.ludusavi._stamp = None
INDEX = len(m.ludusavi._load().get("steam") or {})  # entries of the index in use (0: none)

TEXT = ("[Video]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nEffectsQuality=High\n"
        "VSync=true\nMusicVolume=73\n")
UE = ("[/Script/Engine.GameUserSettings]\nbUseVSync=True\n[ScalabilityGroups]\nsg.ShadowQuality=3\n"
      "sg.TextureQuality=3\nsg.EffectsQuality=3\nsg.ReflectionQuality=3\n")
JSON = json.dumps({"ShadowQuality": "High", "TextureQuality": "High", "ReflectionQuality": "High",
                   "EffectsQuality": "High", "MusicVolume": 73})

# name: (file under the game's settings folder, contents, kind). Steam app ids are fictional (no profile, no
# catalogue entry, no Ludusavi entry); 31000000xx are non-Steam shortcuts.
CASES = {
    "Empty": (None, "", "steam"),
    "INI": ("settings.ini", TEXT, "steam"),
    "JSON": ("settings.json", JSON, "steam"),
    "Numbers": ("settings.ini", TEXT.replace("High", "3").replace("VSync=true\n", ""), "steam"),
    "Unreal": ("Saved/Config/Windows/GameUserSettings.ini", UE, "steam"),
    "Small": ("settings.ini", "[Video]\nShadowQuality=High\nTextureQuality=High\n", "steam"),
    "Binary": ("settings.bin", b"\0\1" * 200, "steam"),
    "Native": ("settings.ini", TEXT, "native"),
    "Shortcut": ("settings.ini", TEXT, "shortcut"),
    "Decoy": ("settings.ini", TEXT, "steam"),  # with a template and another game's file next to it
}
IDS = {name: (3100000099 if kind == "shortcut" else 1999900 + i)
       for i, (name, (_, _, kind)) in enumerate(CASES.items())}


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def place(name):
    fn, data, kind = CASES[name]
    a = IDS[name]
    lib = m.STEAM / "steamapps"
    folder = lib / "common" / name
    folder.mkdir(parents=True, exist_ok=True)
    if kind != "shortcut":
        (lib / f"appmanifest_{a}.acf").write_text(f'"AppState"\n{{\n"appid" "{a}"\n"buildid" "1"\n"name" "{name}"\n'
                                                  f'"installdir" "{name}"\n}}\n')
    if not fn:
        return None, {}
    base = folder if kind == "native" else lib / f"compatdata/{a}/pfx/drive_c/users/steamuser/AppData/Local" / name
    f = base / fn
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(data if isinstance(data, bytes) else data.encode())
    if kind == "native":
        (folder / "native.x86_64").write_bytes(b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x03\x00" + bytes(64))
    decoys = {}
    if name == "Decoy":
        # A template that looks richer than the game's own file (more graphics keys), a copy in a subfolder and
        # another game's file in another prefix (never searched: a negative control, not coverage)
        richer = TEXT.replace("VSync=true\n", "VSync=true\nAntiAliasingQuality=High\nFoliageQuality=High\n"
                                                "PostProcessQuality=High\n")
        for d, text in ((base / "DefaultSettings.ini", richer), (base / "Templates/settings.ini", TEXT),
                        (lib / "compatdata/1999998/pfx/drive_c/users/steamuser/AppData/Local/Other/settings.ini",
                         TEXT)):
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_text(text)
            decoys[str(d.relative_to(t.TMP))] = sha(d)
    return f, decoys


def values(path: Path):
    """key=value pairs of an INI or the JSON object, to compare what changed."""
    raw = path.read_text(errors="replace")
    if path.suffix == ".json":
        return {k: str(v) for k, v in json.loads(raw).items()}
    return dict(line.split("=", 1) for line in raw.splitlines() if "=" in line)


async def one(p, name, files, decoys):
    a = IDS[name]
    f = files[name]
    before = f.read_bytes() if f else None
    vals0 = values(f) if f and f.suffix in (".ini", ".json") else None
    d = await p.get_game(a)
    pr = ((d["profile"] or {}).get("presets") or {}).get("equilibrado") or {}
    out = {
        "appid": a,
        "detected": d["can_capture"],
        "can_apply": d["can_apply_graphics"],
        "manual": bool(d["gfx_manual"]),
        "keys": len(pr.get("files") or []),
        "watts": pr.get("tdp_w"),
        "fps_cap_available": d["fps_cap"]["available"],
        "research_available": d["research"]["available"],
        "file": ((d["profile"] or {}).get("capture") or {}).get("file"),
    }
    if d["can_apply_graphics"]:
        r = await p.apply_graphics(a, "equilibrado")
        out["apply_ok"] = bool(r.get("ok"))
        out["apply_error"] = r.get("error")
        out["file_changed"] = before != f.read_bytes()
        out["decoys_untouched"] = all(sha(t.TMP / k) == v for k, v in decoys.items()) if decoys else None
        if vals0 is not None:
            vals1 = values(f)
            out["changed_keys"] = sorted(k for k in set(vals0) | set(vals1) if vals0.get(k) != vals1.get(k))
        if r.get("ok"):
            rr = await p.restore_last(a)
            out["restore_ok"] = bool(rr.get("ok"))
            out["restored_identical"] = before == f.read_bytes()
    elif f:
        out["file_changed"] = before != f.read_bytes()
    if decoys:
        out["decoys_after_restore"] = all(sha(t.TMP / k) == v for k, v in decoys.items())
    if name == "Native":
        loc = m._find_app(a)
        out["native_direct_candidates"] = len(m.discovery.discover(Path(loc["prefix"]), loc["install_dir"]))
    return out


class FakeProvider:
    """Stands in for Claude Code: records each request it started, answers a fixed proposal. Never a process or the
    network. `hold`: an Event the answer waits for; `stubborn`: seconds it keeps going after being stopped."""
    id, name = "claude_code", "Claude Code"

    def __init__(self, installed=True, hold=None, stubborn=0.0):
        self.installed, self.hold, self.stubborn, self.requests = installed, hold, stubborn, []

    def available(self, home):
        return self.installed

    def run(self, request, home, gate):
        gate.unless_stopped(lambda: self.requests.append(request))
        while self.hold is not None and not self.hold.wait(0.02):
            if gate.stopped:
                time.sleep(self.stubborn)
                raise RuntimeError("stopped")
        label = request["settings"][0]["label"]
        return {"confidence": "media", "sources": ["https://example.invalid/guide"],
                "presets": {g: {"changes": [{"key": label, "value": "Low", "label": "Sombras", "text": "Bajo"},
                                            {"key": "NotSent", "value": "1"}],
                                "summary": "s", "tdp_w": 12, "target_fps": 60}
                            for g in ("bateria", "equilibrado", "calidad")}}


async def research_gate(p):
    """The optional AI research (U3): consent, the request, every race between starting, cancelling and revoking, and
    the proposals on disk. A fake provider, temporary files, no network."""
    import threading
    a, other = IDS["INI"], IDS["JSON"]
    ai = m.aiprovider
    real, real_read, real_emit = dict(ai.PROVIDERS), m._read_values, m.decky.emit
    f = FILES["INI"]
    out, events = {}, []

    async def emit(*args):
        events.append(args)

    def last_event():
        return json.loads(events[-1][3]) if events else {}

    async def look(tag):
        g = await p.get_game(a)
        st = await p.get_research_settings()
        out[tag] = {"available": g["research"]["available"], "enabled": st["enabled"],
                    "card": {k: g["research"][k] for k in ("enabled", "provider", "file")},
                    "provider_available": st["provider_available"], "legacy_marker": st["legacy_marker"],
                    "can_apply_graphics": g["can_apply_graphics"],
                    "graphics": ((g.get("eval") or {}).get("caps") or {}).get("graphics", {}).get("status")}

    async def until(cond, secs=5.0):
        t0 = time.monotonic()
        while not cond():
            if time.monotonic() - t0 > secs:
                raise TimeoutError("condition not reached")
            await asyncio.sleep(0.01)

    async def settle():  # every research task has ended
        tasks = [j["task"] for j in p._jobs().values() if j.get("task")]
        if tasks:
            await asyncio.wait(tasks, timeout=10)

    def blocking_read():
        entered, release = threading.Event(), threading.Event()

        def read(appid, spec):
            entered.set()
            release.wait(10)
            return real_read(appid, spec)
        m._read_values = read
        return entered, release

    async def preview():
        pv = await p.research_preview(a, "INI")
        return pv["digest"]

    profiles = m.USER_PROFILES_DIR
    m.decky.emit = emit
    try:
        ai.PROVIDERS["claude_code"] = FakeProvider(installed=False)
        await look("absent")
        out["absent_run"] = (await p.research_game(a, "INI", "x")).get("code")

        # The development builds' hidden file: noted, never consent (with or without Claude Code)
        m.RESEARCH_LOCAL.parent.mkdir(parents=True, exist_ok=True)
        m.RESEARCH_LOCAL.touch()
        await look("marker_no_claude")
        fake = FakeProvider()
        ai.PROVIDERS["claude_code"] = fake
        await look("marker_with_claude")
        out["marker_run"] = (await p.research_game(a, "INI", "x")).get("code")
        m.RESEARCH_LOCAL.unlink()
        await look("claude_no_consent")
        out["no_consent_run"] = (await p.research_game(a, "INI", "x")).get("code")
        out["stale_grant"] = (await p.set_research(True, ai.CONSENT_VERSION - 1)).get("code")
        await look("after_stale_grant")

        # Granted: nothing is sent until a game is researched
        blocked0, file0 = len(BLOCKED), sha(f)
        out["grant"] = (await p.set_research(True, ai.CONSENT_VERSION))["enabled"]
        out["grant_sent_nothing"] = not fake.requests and len(BLOCKED) == blocked0
        await look("granted")

        # The preview is the request: same data, nothing asked
        pv = await p.research_preview(a, "INI")
        out["preview"] = {"ok": pv["ok"], "sent": pv["sent"], "removed": pv["removed"], "asked": len(fake.requests),
                          "keys": sorted(pv["request"])}
        out["without_preview"] = (await p.research_game(a, "INI")).get("code")
        r = await p.research_game(a, "INI", pv["digest"])
        await settle()
        req = fake.requests[-1]
        prompt = m.research.prompt_for(req)
        out["granted_run"] = r.get("ok")
        out["request_is_preview"] = req == pv["request"]
        out["prompt_private"] = any(x in prompt for x in (str(t.TMP), "/home/", "steamuser", "compatdata"))
        out["granted_result"] = {k: last_event().get(k) for k in ("ok", "presets", "dropped")}
        prof = json.loads((profiles / f"{a}.json").read_text())
        out["proposal"] = {"adapter_verified": prof["adapter_verified"], "provenance": prof.get("provenance"),
                           "research": bool(prof.get("research"))}
        out["proposal_applied_nothing"] = sha(f) == file0 and not (m._get_last(a) or {}).get("preset")
        await look("with_proposal")
        out["runs_counted"] = (await p.get_research_settings())["runs"]
        (profiles / f"{a}.json").unlink()

        # The file changed after the preview: refused, nothing sent
        digest = await preview()
        f.write_text(f.read_text().replace("ShadowQuality=High", "ShadowQuality=Low"))
        n0 = len(fake.requests)
        out["changed_after_preview"] = {"code": (await p.research_game(a, "INI", digest)).get("code"),
                                        "asked": len(fake.requests) - n0}
        f.write_text(f.read_text().replace("ShadowQuality=Low", "ShadowQuality=High"))

        async def race(name, act):
            """Start a research held while reading the file, act, then let the read finish."""
            digest = await preview()
            n0 = len(fake.requests)
            entered, release = blocking_read()
            try:
                task = asyncio.ensure_future(p.research_game(a, "INI", digest))
                await until(entered.is_set)
                extra = await act()
            finally:
                release.set()
                m._read_values = real_read
            r = await task
            await settle()
            out[name] = {"code": r.get("code"), "ok": r.get("ok"), "asked": len(fake.requests) - n0,
                         "slots": len(p._jobs()), "saved": (profiles / f"{a}.json").exists(), **(extra or {})}

        async def second():  # two requests in the same window: only one slot
            return {"same_game": (await p.research_game(a, "INI", "x")).get("code"),
                    "other_game": (await p.research_game(other, "JSON", "x")).get("code")}
        await race("double_request", second)
        await settle()
        (profiles / f"{a}.json").unlink(missing_ok=True)

        async def revoke():
            off = await p.set_research(False)
            return {"enabled_after": off["enabled"]}
        await race("revoked_while_preparing", revoke)

        async def revoke_regrant():  # turned off and on again: the old request stays invalid
            await p.set_research(False)
            await p.set_research(True, ai.CONSENT_VERSION)
            return {}
        await p.set_research(True, ai.CONSENT_VERSION)
        await race("regranted_while_preparing", revoke_regrant)

        async def cancel():
            return {"cancel": (await p.cancel_research(a))["ok"]}
        await race("cancelled_while_preparing", cancel)

        async def running(name, act, provider):
            ai.PROVIDERS["claude_code"] = provider
            await p.set_research(True, ai.CONSENT_VERSION)
            r = await p.research_game(a, "INI", await preview())
            await until(lambda: provider.requests)
            extra = await act()
            provider.hold.set()
            await settle()
            out[name] = {"start": r.get("ok"), "event": last_event().get("code"), "slots": len(p._jobs()),
                         "saved": (profiles / f"{a}.json").exists(), **(extra or {})}

        async def cancel_running():
            return {"cancel": (await p.cancel_research(a))["ok"], "slots_after_cancel": len(p._jobs())}
        await running("cancelled_while_running", cancel_running, FakeProvider(hold=threading.Event()))

        async def revoke_running():
            off = await p.set_research(False)
            return {"enabled_after": off["enabled"], "running_after": off["running"]}
        await running("revoked_while_running", revoke_running, FakeProvider(hold=threading.Event()))

        async def regrant_elsewhere():  # the consent file changed under it (revoked and given again): not saved
            await asyncio.to_thread(ai.revoke, m.RESEARCH_CONSENT)
            await asyncio.to_thread(ai.grant, m.RESEARCH_CONSENT, ai.CONSENT_VERSION)
            return {}
        await running("regranted_while_running", regrant_elsewhere, FakeProvider(hold=threading.Event()))

        # A provider slow to stop keeps the slot until its thread ends: no second research meanwhile
        stubborn = FakeProvider(hold=threading.Event(), stubborn=0.5)
        ai.PROVIDERS["claude_code"] = stubborn
        await p.set_research(True, ai.CONSENT_VERSION)
        await p.research_game(a, "INI", await preview())
        await until(lambda: stubborn.requests)
        cancel_task = asyncio.ensure_future(p.cancel_research(a))
        await asyncio.sleep(0.1)
        during = (await p.research_game(other, "JSON", "x")).get("code")
        await cancel_task
        out["slow_provider"] = {"busy_while_stopping": during, "slots_after": len(p._jobs()),
                                "event": last_event().get("code")}
        stubborn.hold.set()

        # Cancelled or revoked right after starting, with no pause: the task never ran its body, the slot is freed
        immediate = FakeProvider(hold=threading.Event())
        ai.PROVIDERS["claude_code"] = immediate
        for name, stop in (("cancelled_at_once", lambda: p.cancel_research(a)),
                           ("revoked_at_once", lambda: p.set_research(False))):
            await p.set_research(True, ai.CONSENT_VERSION)
            start = await p.research_game(a, "INI", await preview())
            await stop()
            out[name] = {"start": start.get("ok"), "slots": len(p._jobs()), "asked": len(immediate.requests),
                         "next_game": (await p.research_game(other, "JSON", "x")).get("code"),
                         "event": last_event().get("code")}
            await settle()
        immediate.hold.set()
        await p.set_research(True, ai.CONSENT_VERSION)

        # Deleting and discarding refuse while a research runs
        held = FakeProvider(hold=threading.Event())
        ai.PROVIDERS["claude_code"] = held
        await p.research_game(a, "INI", await preview())
        await until(lambda: held.requests)
        out["while_running"] = {"delete": (await p.delete_research_results()).get("code"),
                                "discard": (await p.discard_research(a)).get("code")}
        await p.cancel_research(a)
        held.hold.set()

        await p.set_research(False)
        await look("revoked")
        out["revoked_run"] = (await p.research_game(a, "INI", "x")).get("code")
    finally:
        m.decky.emit = real_emit
        m._read_values = real_read
        ai.PROVIDERS.clear()
        ai.PROVIDERS.update(real)
        m.RESEARCH_LOCAL.unlink(missing_ok=True)
        m.RESEARCH_CONSENT.unlink(missing_ok=True)
    out["store"] = await research_store(p)
    return out


async def research_panel(p):
    """What the research panel is told (#79): a game whose checked bundled profile wins spends nothing; proposals kept
    after turning off stay named, marked and deletable without consent or Claude Code; a second research that is
    cancelled leaves the proposal in force. Fake provider, temporary files."""
    import threading
    a = IDS["INI"]
    ai = m.aiprovider
    real = dict(ai.PROVIDERS)
    out = {}
    # The bundled profile goes in a temporary folder of this run: PROFILES_DIR may be the repository's own folder,
    # shared with the suite's other processes
    real_dir = m.PROFILES_DIR
    m.PROFILES_DIR = t.TMP / "panel-profiles"
    m.PROFILES_DIR.mkdir(exist_ok=True)
    user, bundled = m.USER_PROFILES_DIR / f"{a}.json", m.PROFILES_DIR / f"{a}.json"

    async def settle():
        tasks = [j["task"] for j in p._jobs().values() if j.get("task")]
        if tasks:
            await asyncio.wait(tasks, timeout=10)

    async def research_now():
        pv = await p.research_preview(a, "INI")
        r = await p.research_game(a, "INI", pv.get("digest", ""))
        await settle()
        return r

    try:
        await p.delete_research_results()
        fake = FakeProvider()
        ai.PROVIDERS["claude_code"] = fake
        await p.set_research(True, ai.CONSENT_VERSION)

        # 1. A checked bundled profile: nothing offered, preview and start refused by the backend, zero calls
        spec = ((await p.get_game(a))["profile"] or {}).get("capture") or {}
        bundled.write_text(json.dumps({"appid": a, "adapter_verified": True, "mapping_verified": "menu",
                                       "provenance": {"source": "bundled", "adapter_checked": True},
                                       "presets": {"bateria": {"files": [{"file": spec.get("file", "x"),
                                                                          "format": "ini", "key": "A/B", "value": "1"}]}}}))
        user.parent.mkdir(parents=True, exist_ok=True)
        user.write_text(json.dumps({"appid": a, "presets": {}, "mine": True}))
        before = sha(user)
        g = (await p.get_game(a))["research"]
        out["checked_card"] = {k: g[k] for k in ("available", "checked", "enabled", "done")}
        out["checked_preview"] = (await p.research_preview(a, "INI")).get("code")
        out["checked_start"] = (await p.research_game(a, "INI", "anything")).get("code")
        out["checked_calls"] = len(fake.requests)
        out["checked_profile_same"] = sha(user) == before
        out["checked_slot_free"] = not p._jobs()
        # an older proposal stored for it is shown as unused and can still be discarded
        user.write_text(json.dumps({"appid": a, "presets": {}, "research": {"at": "2026-12-01", "by": "ai"}}))
        g = (await p.get_game(a))["research"]
        out["checked_stored"] = {"done": bool(g["done"]), "used": g["used"]}
        out["checked_discard"] = (await p.discard_research(a))["ok"]
        bundled.unlink()
        user.unlink(missing_ok=True)

        # 2. A proposal kept after turning off, then Claude Code gone: named, marked, counted and deletable
        out["made"] = (await research_now()).get("ok")
        at = json.loads(user.read_text())["research"]["at"]
        # 3. A second research cancelled: the proposal in force stays
        held = FakeProvider(hold=threading.Event())
        ai.PROVIDERS["claude_code"] = held
        pv = await p.research_preview(a, "INI")
        await p.research_game(a, "INI", pv["digest"])
        t0 = time.monotonic()
        while not held.requests and time.monotonic() - t0 < 5:
            await asyncio.sleep(0.01)
        await p.cancel_research(a)
        await settle()
        gg = await p.get_game(a)
        g = gg["research"]
        out["second_cancelled"] = {"same": json.loads(user.read_text())["research"]["at"] == at,
                                   "done": bool(g["done"]), "used": g["used"]}
        await p.set_research(False, 0)  # revoke, keeping the proposals
        ai.PROVIDERS["claude_code"] = FakeProvider(installed=False)
        st = await p.get_research_settings()
        gg = await p.get_game(a)
        g = gg["research"]
        out["kept_off"] = {"enabled": st["enabled"], "provider": st["provider_available"], "proposals": st["proposals"],
                           "done": bool(g["done"]), "used": g["used"], "available": g["available"],
                           "ai_rows": any(r.get("ai") for rows in (gg.get("diffs") or {}).values() for r in rows)}
        d = await p.delete_research_results()
        out["delete_off"] = {"ok": d["ok"], "games": d.get("games"), "left": (await p.get_research_settings())["proposals"],
                             "file": user.exists()}
        g = (await p.get_game(a))["research"]
        out["after_delete"] = {"done": g["done"], "ai_rows": any(r.get("ai") for rows in
                                                                  ((await p.get_game(a)).get("diffs") or {}).values()
                                                                  for r in rows)}
    finally:
        ai.PROVIDERS.clear()
        ai.PROVIDERS.update(real)
        bundled.unlink(missing_ok=True)
        m.PROFILES_DIR = real_dir
        await p.set_research(False, 0)
        await p.delete_research_results()
    return out


async def research_store(p):
    """AI proposals on disk: saving keeps the player's own profile, deleting and discarding put it back."""
    d = m.USER_PROFILES_DIR
    d.mkdir(parents=True, exist_ok=True)
    for x in d.iterdir():
        x.unlink()
    out = {}
    ai_prof = lambda a: json.dumps({"appid": a, "research": {"at": "x"}, "presets": {}})  # noqa: E731
    own = lambda a, tag: json.dumps({"appid": a, "presets": {}, "mine": tag})  # noqa: E731

    # Saving twice in the same second over the player's own profile: two copies, none overwritten
    (d / "71.json").write_text(own(71, "first"))
    m._research_store(71, {"appid": 71, "research": {"at": "1"}})
    m._research_store(71, {"appid": 71, "research": {"at": "2"}})
    baks = sorted(x.name for x in d.glob("71.*.bak"))
    out["same_second"] = {"copies": len(baks), "own_kept": any(json.loads((d / b).read_text()).get("mine") == "first"
                                                                for b in baks)}
    # A failed write leaves the previous profile as it was
    real_dumps = m.json.dumps
    m.json.dumps = lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    try:
        m._research_store(71, {"appid": 71, "research": {"at": "3"}})
        out["failed_write"] = "no error"
    except OSError:
        out["failed_write"] = json.loads((d / "71.json").read_text())["research"]["at"]
    finally:
        m.json.dumps = real_dumps
    out["no_temp_left"] = not list(d.glob(".*.tmp"))
    # Discard brings back the newest of the player's own
    r = await p.discard_research(71)
    out["discard"] = {"ok": r["ok"], "restored_own": r["restored_own"],
                      "now": json.loads((d / "71.json").read_text()).get("mine"),
                      "ai_copies_left": sum(1 for x in d.glob("71.*.bak") if m._is_ai(x)),
                      "again": (await p.discard_research(71)).get("code")}
    for x in d.iterdir():
        x.unlink()

    # Delete and discard at the same time (Codex review of af8f6e8): delete paused right after reading that the profile
    # is the AI's. The panel's calls exclude each other, and research too ...
    import threading
    real_backups = m._profile_backups

    def paused(entered, release):
        first = []

        def backups(appid):
            if not first:
                first.append(1)
                entered.set()
                release.wait(10)
            return real_backups(appid)
        return backups

    def setup():
        for x in d.iterdir():
            x.unlink()
        (d / "1.json").write_text(own(1, "mine"))
        m._research_store(1, {"appid": 1, "research": {"at": "x"}, "presets": {}})

    setup()
    entered, release = threading.Event(), threading.Event()
    m._profile_backups = paused(entered, release)
    try:
        task = asyncio.ensure_future(p.delete_research_results())
        while not entered.is_set():
            await asyncio.sleep(0.01)
        during = {"discard": (await p.discard_research(1)).get("code"),
                  "delete": (await p.delete_research_results()).get("code"),
                  "research": (await p.research_game(1, "x", "x")).get("code")}
    finally:
        release.set()
        m._profile_backups = real_backups
    r = await task
    out["concurrent_calls"] = {**during, "delete_ok": r["ok"], "restored": r["restored"],
                               "profile": json.loads((d / "1.json").read_text()).get("mine")}
    # ... and underneath, the two cleanups themselves are serialised: the second decides on what the first left
    setup()
    entered, release = threading.Event(), threading.Event()
    m._profile_backups = paused(entered, release)
    results = {}
    try:
        t1 = threading.Thread(target=lambda: results.setdefault("delete", m._research_cleanup(1, False)))
        t2 = threading.Thread(target=lambda: results.setdefault("discard", m._research_cleanup(1, True)))
        t1.start()
        entered.wait(10)
        t2.start()
        t2.join(0.3)
        waited = t2.is_alive()
    finally:
        release.set()
        m._profile_backups = real_backups
    t1.join(10)
    t2.join(10)
    out["concurrent_cleanups"] = {"second_waited": waited, "delete": results["delete"], "discard": results["discard"],
                                  "profile": json.loads((d / "1.json").read_text()).get("mine")
                                  if (d / "1.json").exists() else None}
    for x in d.iterdir():
        x.unlink()

    # The mix: an AI proposal over an own copy, an AI copy alone, an own profile, an AI proposal alone, an unreadable copy
    (d / "1.json").write_text(ai_prof(1))
    (d / "1.20261221-090000.bak").write_text(own(1, "one"))
    (d / "2.20261221-090000.bak").write_text(ai_prof(2))
    (d / "3.json").write_text(own(3, "three"))
    (d / "4.json").write_text(ai_prof(4))
    (d / "5.20261221-090000.bak").write_text("{broken")
    st = await p.get_research_settings()
    r = await p.delete_research_results()
    out["delete"] = {**r, "counted_before": st["proposals"], "files": sorted(x.name for x in d.iterdir()),
                     "one_is_own": json.loads((d / "1.json").read_text()).get("mine") if (d / "1.json").exists() else None}
    # A folder it can't write: reported, nothing lost
    (d / "6.json").write_text(ai_prof(6))
    d.chmod(0o555)
    try:
        r = await p.delete_research_results()
        out["delete_unwritable"] = {"ok": r["ok"], "failed": r["failed"], "kept": (d / "6.json").exists()}
    finally:
        d.chmod(0o755)
    for x in d.iterdir():
        x.unlink()
    return out


def fake_session(p, a, fps, low, gpu, watts, minutes=12, apu=True, plugged=False, source="gamescope"):
    """A session as the backend's sampler leaves it: one FPS reading a minute, read by gamescope."""
    now = time.monotonic()
    secs = minutes * 60
    ses = {"t0": time.time() - secs, "m0": now - secs, "boot0": time.clock_gettime(time.CLOCK_BOOTTIME) - secs,
           "preset": (m._get_last(a) or {}).get("preset") or "sin_perfil", "fps": [],
           "apu_s": 0.0, "apu_n": 0, "build": m._buildid(a), "version": m._version_now(a), "bat0": 100, "plug0": plugged, "situ": "bateria"}
    for i in range(minutes):
        ses["fps"].append([fps, low, 8, 60 * (i + 1), source, 0])
    if apu:  # the sampler reads the GPU only together with the APU watts (_sample_power)
        ses["apu_s"], ses["apu_n"] = watts * 10, 10
        ses["gpu_s"], ses["gpu_n"] = gpu * 10, 10
    p._sessions = getattr(p, "_sessions", {})
    p._sessions[a] = ses
    g0 = m._game_goal(a)
    ses.update(goal0=g0, target0=m._game_fps(a, g0))  # as _on_start notes them
    p._note_ctx(a, plugged=plugged, **p._ctx_now(a))
    ses["ctx0"] = p._played_ctx(a)  # as the sampler takes it once past the warm-up


async def close(p, a):
    """As the backend closes a game (main.py, _on_exit): learning only from a session that is evidence for it."""
    ses = p._sessions[a]
    ses["learn"] = {} if ses.get("mixed") else p._learn_context(a)
    rec = p._close_session(a)
    if rec and rec.get("goal") and rec.get("target"):
        p._reconsider(a, rec)
    if rec and rec.get("opt") and ((rec.get("ev") or {}).get("graphics") or {}).get("ok"):
        await p._learn_from(a, rec)
    return rec


def kinds_of(tune):
    """The votes learning keeps, oldest first, in one word each."""
    return [v["kind"] for v in tune.get("votes") or []]


async def sessions(p):
    """Learning between sessions on a fictional game with no profile: optimized for Balanced at its FPS target."""
    out = {}
    a = IDS["INI"]
    goal = "equilibrado"
    r = await p.apply_graphics(a, goal)
    target = m._game_fps(a, goal)
    await p.set_game_goal(a, goal)
    await p.set_fps_cap(a, target)
    await steam_answer(p, a, {"fps": target})  # Steam confirmed the game's FPS limit
    out["apply_ok"] = bool(r.get("ok"))
    out["target"] = target
    out["context"] = p._learn_context(a)
    recs = []
    for _ in range(2):
        fake_session(p, a, fps=target, low=target - 2, gpu=55, watts=10)
        recs.append(await close(p, a))
    out["recorded"] = [bool(x) for x in recs]
    out["learned_from"] = [bool(x and x.get("opt")) for x in recs]
    tune = m._tune_get(a, goal, target)
    out["tune_after_two"] = {**{k: tune.get(k) for k in ("new", "watts", "settled")}, "kinds": kinds_of(tune)}
    # Same game, a session whose FPS target changed mid-game: recorded, never learned from
    fake_session(p, a, fps=target, low=target - 2, gpu=55, watts=10)
    p._sessions[a]["mixed"] = True
    rec = await close(p, a)
    out["mixed_recorded"] = bool(rec)
    out["mixed_learned"] = bool(rec and rec.get("opt"))
    # A session on a device that reads FPS but no APU watts
    b = IDS["Binary"]
    fake_session(p, b, fps=50, low=44, gpu=90, watts=0, apu=False)
    out["no_watts_recorded"] = bool(await close(p, b))
    # The game with nothing editable, marked optimized by the panel with its FPS limit on (audit, point 1)
    e = IDS["Empty"]
    m._set_last(e, panel={"state": "optimized", "goal": goal}, fps_cap=m._game_fps(e, goal))
    out["empty_context"] = p._learn_context(e)
    restore = await p.restore_last(a)
    out["restore_ok"] = bool(restore.get("ok"))
    # With a power limit the backend can read (15 W, as SteamOS Manager would report it), Battery, and two sessions
    # at 55 of 60 FPS with the GPU at 60 % (plan, block 01)
    u = IDS["Unreal"]
    old = m._power_now
    m._power_now = lambda appid, backend: {"source": "steam", "limit": 15, "pending": False}
    try:
        await p.apply_graphics(u, "bateria")
        t60 = m._game_fps(u, "bateria")
        await p.set_game_goal(u, "bateria")
        await p.set_fps_cap(u, t60)
        await steam_answer(p, u, {"fps": t60})
        out["power_context"] = p._learn_context(u)
        for _ in range(2):
            fake_session(p, u, fps=round(t60 * 55 / 60, 1), low=round(t60 * 50 / 60, 1), gpu=60, watts=14.5)
            await close(p, u)
        tune = m._tune_get(u, "bateria", t60)
        out["power_after_two"] = {"target": t60, "watts": tune.get("watts"), "new": tune.get("new"),
                                  "kinds": kinds_of(tune)}
    finally:
        m._power_now = old
    await p.restore_last(u)
    return out


class Interrupted(BaseException):
    """The plugin or the console stopping halfway: not an error any code handles."""


def _fail_on(target: Path, kind: str):
    """filesafe.IO patched so that writing target fails the way kind says."""
    io = m.filesafe.IO
    orig = {k: getattr(io, k) for k in ("replace", "copy2", "write_bytes", "disk_usage")}

    def replace(src, dst):
        if Path(dst) == target:
            if kind == "replace":
                raise OSError(5, "simulated I/O error")
            if kind == "interrupt":
                orig["replace"](src, dst)  # the file is replaced, the operation never ends
                raise Interrupted()
        return orig["replace"](src, dst)

    def copy2(src, dst):
        if kind == "backup" and Path(src) == target:
            raise OSError(5, "simulated copy error")
        return orig["copy2"](src, dst)

    def write_bytes(path, data, fd=None):
        its = Path(path).parent == target.parent and Path(path).name.startswith(f".{target.name}.")
        if kind == "write" and its:
            raise OSError(5, "simulated write error")
        if kind == "full" and its:
            raise OSError(28, "No space left on device")
        return orig["write_bytes"](path, data, fd)

    def disk_usage(path):
        if kind == "no_space":
            return shutil._ntuple_diskusage(10 ** 9, 10 ** 9, 0)
        return orig["disk_usage"](path)

    io.replace, io.copy2 = staticmethod(replace), staticmethod(copy2)
    io.write_bytes, io.disk_usage = staticmethod(write_bytes), staticmethod(disk_usage)
    return lambda: [setattr(io, k, staticmethod(v)) for k, v in orig.items()]


async def partial(p):
    """Writes that can't happen. The game's file must stay as it was, no copy may be left behind as the next
    Restore's target, no temporary file or pending journal may remain, and the result says what happened."""
    out = {}
    name = "JSON"
    a, f = IDS[name], FILES[name]
    await p.get_game(a)
    tmps = lambda: sorted(x.name for x in f.parent.iterdir() if x.name.endswith(".sweetspot-tmp"))  # noqa: E731

    async def attempt(case, call, chmod=None, kind=None):
        before = f.read_bytes()
        copies = [c["stamp"] for c in m._backup_list(a)]
        undo, mode = None, None
        if chmod is not None:
            chmod.mkdir(parents=True, exist_ok=True)
            mode = chmod.stat().st_mode
            chmod.chmod(0o555)
        if kind:
            undo = _fail_on(f, kind)
        raised = None
        try:
            r = await call()
        except BaseException as e:  # noqa: BLE001  (Interrupted included)
            r, raised = {}, type(e).__name__
        finally:
            if chmod is not None:
                chmod.chmod(mode)
            if undo:
                undo()
        out[case] = {"ok": bool(r.get("ok")), "code": r.get("code"), "error": bool(r.get("error")), "raised": raised,
                     "file_identical": before == f.read_bytes(),
                     "copies_same": copies == [c["stamp"] for c in m._backup_list(a)],
                     "journal_left": m._journal(a).exists(), "temps_left": tmps()}
        return r

    optimize = lambda: p.apply_graphics(a, "bateria")  # noqa: E731
    await attempt("game_folder_read_only", optimize, chmod=f.parent)
    await attempt("backup_dir_read_only", optimize, chmod=m.BACKUP_DIR / str(a))
    for kind in ("backup", "write", "full", "replace", "no_space"):
        await attempt(f"{kind}_fails", optimize, kind=kind)
    # Interrupted after the game's file was replaced: the journal stays and the next operation puts the file back
    original = f.read_bytes()
    copies = [c["stamp"] for c in m._backup_list(a)]
    await attempt("interrupted", optimize, kind="interrupt")
    out["interrupted"]["recovered"] = bool((m._recover(a) or {}).get("rolled_back"))
    out["interrupted"]["copies_after_recovery_same"] = copies == [c["stamp"] for c in m._backup_list(a)]
    out["interrupted"]["after_recovery_identical"] = f.read_bytes() == original
    out["interrupted"]["journal_after_recovery"] = m._journal(a).exists()
    # Interrupted, and the journal can't be read: Optimize says so once, Restore still goes back to the copy
    await attempt("interrupted_again", optimize, kind="interrupt")
    m._journal(a).write_text("{not json")
    r = await p.apply_graphics(a, "bateria")
    r2 = await p.apply_graphics(a, "bateria")
    out["unreadable_journal"] = {"first": r.get("code"), "second_ok": bool(r2.get("ok")),
                                 "journal_left": m._journal(a).exists(),
                                 "set_aside": len(list(m._journal(a).parent.glob("journal.failed-*.json"))) == 1}
    r = await p.restore_last(a)
    r = r if not r.get("ok") else await p.restore_last(a)  # the second Optimize's copy, then the interrupted one's
    out["unreadable_journal"]["restore_ok"] = bool(r.get("ok"))
    out["unreadable_journal"]["identical"] = f.read_bytes() == original
    # Two operations on the same game at once (an Optimize queued at close and one from the panel)
    copies = len(m._backup_list(a))
    rs = await asyncio.gather(p.apply_graphics(a, "bateria"), p.apply_graphics(a, "equilibrado"))
    out["concurrent"] = {"ok": [bool(x.get("ok")) for x in rs], "journal_left": m._journal(a).exists(),
                         "new_copies": len(m._backup_list(a)) - copies}
    for _ in rs:
        await p.restore_last(a)
    out["concurrent"]["identical"] = f.read_bytes() == original
    # Interrupted, then the player changes the file in the game: recovery leaves it, and keeps the copy
    copies = [c["stamp"] for c in m._backup_list(a)]
    await attempt("interrupted_then_played", optimize, kind="interrupt")
    played = f.read_bytes().replace(b"Low", b"Medium").replace(b"High", b"Medium") + b" "
    f.write_bytes(played)
    r = m._recover(a) or {}
    out["played_after_interrupt"] = {"rolled_back": r.get("rolled_back"), "clean": r.get("clean"),
                                     "players_file_kept": f.read_bytes() == played,
                                     "copy_kept": len(m._backup_list(a)) == len(copies) + 1}
    await p.restore_last(a)  # back to the player's settings through the copy kept
    out["played_after_interrupt"]["restored"] = f.read_bytes() == original
    # At plugin start: a journal of another live process of the plugin (a reload) or of a running game is left alone,
    # an abandoned one is recovered
    await attempt("interrupted_before_start", optimize, kind="interrupt")
    j = json.loads(m._journal(a).read_text())
    m._journal(a).write_text(json.dumps({**j, "owner": {**j["owner"], "pid": os.getppid()}}))
    other_process = await p._recover_pending(set())
    running_now = m._game_running
    m._game_running = lambda x: x == a
    game_open = await p._recover_pending(set())
    m._game_running = running_now
    m._journal(a).write_text(json.dumps({**j, "owner": {**j["owner"], "pid": 2 ** 22 + 7}}))
    late = await p._recover_pending(set())
    out["startup"] = {"other_process_left": other_process == [], "game_open_left": game_open == [],
                      "recovered": [x[0] for x in late] == [a], "identical": f.read_bytes() == original,
                      "journal_left": m._journal(a).exists()}
    # filesafe failing in a way it doesn't report (a raw error): the files may have changed, so the copy stays
    copies = len(m._backup_list(a))
    real_commit = m.filesafe.commit
    m.filesafe.commit = lambda *x, **k: (_ for _ in ()).throw(OSError(5, "raw"))
    try:
        r = await p.apply_graphics(a, "bateria")
    finally:
        m.filesafe.commit = real_commit
    out["raw_error"] = {"code": r.get("code"), "copy_kept": len(m._backup_list(a)) == copies + 1}
    await p.restore_last(a)
    # A restore that fails: the optimized file stays, and so does the copy to go back to
    r = await p.apply_graphics(a, "bateria")
    out["restore_target"] = bool(r.get("ok"))
    await attempt("restore_replace_fails", lambda: p.restore_last(a), kind="replace")
    r = await p.restore_last(a)
    out["restore_after"] = {"ok": bool(r.get("ok")), "identical": f.read_bytes() == original}
    return out


async def editions(p):
    """A bundled adapter: Diablo IV's two editions (Steam, Battle.net shortcut), a shortcut with another id and the
    same file, and Forza with no settings file yet."""
    out = {}
    spec = json.loads((t.PLUGIN / "profiles/2446852746.json").read_text())
    text = "".join(f"{k} {v}\n" for k, v in {f["key"]: f["value"] for pr in spec["presets"].values()
                                            for f in pr.get("files") or []}.items())
    # both open the store's installer; only the first one has the game's program in its own prefix, and so does the
    # third with an id nobody has seen
    exe = m.HOME / "Downloads/Battle.net-Setup.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"MZ" + bytes(64))
    vdf = b"\0shortcuts\0"
    for i, a in enumerate((2446852746, 3100000098, 3100000097)):
        vdf += b"\0%d\0\x02appid\0" % i + a.to_bytes(4, "little") + b"\x01AppName\0Diablo IV\0\x01Exe\0" \
            + f'"{exe}"'.encode() + b"\0\x08"
        if a != 3100000098:
            g = m._expand("{prefix}/drive_c/Program Files (x86)/Diablo IV/Diablo IV.exe", a)
            g.parent.mkdir(parents=True, exist_ok=True)
            g.write_bytes(b"MZ" + bytes(64))
    f = m.STEAM / "userdata/1/config/shortcuts.vdf"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(vdf + b"\x08\x08")
    for a in (2344520, 2446852746, 3100000098, 3100000097, 2483190):
        if a != 2483190:
            path = m._expand("{user}/Documents/Diablo IV/LocalPrefs.txt", a)
            if not path.resolve().is_relative_to(t.TMP.resolve()):
                raise RuntimeError("outside the test directory")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        d = await p.get_game(a)
        r = await p.apply_graphics(a, "equilibrado")
        out[str(a)] = {"profile": (d["profile"] or {}).get("name"), "can_apply": d["can_apply_graphics"],
                       "rows": len(d["diffs"].get("equilibrado", [])), "apply_ok": bool(r.get("ok")),
                       "apply_error": bool(r.get("error"))}
        if r.get("ok"):
            await p.restore_last(a)
    return out


async def legacy_template(p):
    """A game an earlier version detected on its template (the spec saved then has no evidence fields): Optimize now
    refuses to write the template and leaves it untouched."""
    a = IDS["Decoy"]
    spec_file = m.DISCOVERED_DIR / f"{a}.json"
    spec = json.loads(spec_file.read_text())
    tpl = FILES["Decoy"].parent / "DefaultSettings.ini"
    before = tpl.read_bytes()
    spec_file.write_text(json.dumps({**{k: v for k, v in spec.items() if k not in ("template", "observed")},
                                     "file": spec["file"].replace("settings.ini", "DefaultSettings.ini")}))
    try:
        r = await p.apply_graphics(a, "equilibrado")
    finally:
        spec_file.write_text(json.dumps(spec))
    return {"ok": bool(r.get("ok")), "code": r.get("code"), "error": bool(r.get("error")),
            "template_identical": tpl.read_bytes() == before}



def game(name, a, files):
    """A Proton game of its own: {relative path under AppData/Local/<name>: text} → its folder."""
    lib = m.STEAM / "steamapps"
    (lib / "common" / name).mkdir(parents=True, exist_ok=True)
    (lib / f"appmanifest_{a}.acf").write_text(f'"AppState"\n{{\n"appid" "{a}"\n"buildid" "1"\n"name" "{name}"\n'
                                              f'"installdir" "{name}"\n}}\n')
    base = lib / f"compatdata/{a}/pfx/drive_c/users/steamuser/AppData/Local" / name
    for rel, text in files.items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text)
    return base


KEYS5 = ["Video/ShadowQuality", "Video/TextureQuality", "Video/ReflectionQuality", "Video/EffectsQuality", "Video/VSync"]


def old_spec(a, rel, name, **extra):
    """What a version before 00B saved for a file it found: no rev, template or observed fields."""
    m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(
        {"file": f"{{user}}/AppData/Local/{name}/{rel}", "format": "ini", "keys": KEYS5, "engine": None,
         "method": "auto", "source": "búsqueda", **extra}))


async def upgrade(p):
    """Updating from an earlier version: its guesses are judged again with today's rules. A guess on a template or
    backup folder, or on a copy the game doesn't use, is set aside (kept for diagnosis); the real file is then
    written and the copy untouched. Earlier copies, the applied record and the player's choices stay."""
    out = {}
    for i, rel in enumerate(("Backup/settings.ini", "Templates/settings.ini", "Config.bak/settings.ini",
                             "Backup_2023/settings.ini")):
        a, name = 1999960 + i, f"Upg{i}"
        base = game(name, a, {"settings.ini": TEXT, rel: TEXT})
        old_spec(a, rel, name)
        real, copy = base / "settings.ini", base / rel
        r0, c0 = real.read_bytes(), copy.read_bytes()
        d = await p.get_game(a)
        r = await p.apply_graphics(a, "equilibrado")
        out[rel.split("/")[0]] = {"file": ((d.get("profile") or {}).get("capture") or {}).get("file", "").split("/")[-2:],
                                  "ok": bool(r.get("ok")), "copy_untouched": copy.read_bytes() == c0,
                                  "real_written": real.read_bytes() != r0,
                                  "aside": len(list((m.DISCOVERED_DIR / "superseded").glob(f"{a}.template-*.json")))}
    # a copy in the install folder taken before; the game's own file (user folder) is in use
    a, name = 1999965, "UpgInstall"
    base = game(name, a, {"settings.ini": TEXT})
    inst = m.STEAM / "steamapps/common" / name / "settings.ini"
    inst.write_text(TEXT)
    m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(
        {"file": "{install}/settings.ini", "format": "ini", "keys": KEYS5, "engine": None, "method": "auto"}))
    i0 = inst.read_bytes()
    d = await p.get_game(a)
    r = await p.apply_graphics(a, "equilibrado")
    out["install_copy"] = {"file": ((d.get("profile") or {}).get("capture") or {}).get("file", ""),
                           "ok": bool(r.get("ok")), "install_untouched": inst.read_bytes() == i0}
    # a legacy guess on a backup folder, already applied by that version: the copies and the record stay, and
    # Restore puts the backup-folder file back
    a, name = 1999966, "UpgApplied"
    base = game(name, a, {"settings.ini": TEXT, "Backup/settings.ini": TEXT})
    old_spec(a, "Backup/settings.ini", name, rev=2)  # as if written by this version, to apply it
    bk = base / "Backup/settings.ini"
    b0 = bk.read_bytes()
    m._load_profile(a)
    spec = json.loads((m.DISCOVERED_DIR / f"{a}.json").read_text())
    spec.pop("rev")
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({**spec, "observed": True}))
    applied = await p.apply_graphics(a, "equilibrado")  # the earlier version wrote it
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(spec))  # ... and saved no evidence
    copies = m._stamps(a)
    await p.get_game(a)
    restore = await p.restore_last(a)
    out["applied_before"] = {"applied": bool(applied.get("ok")), "copies_kept": m._stamps(a)[:1] == copies[:1],
                             "restore_ok": bool(restore.get("ok")), "backup_back": bk.read_bytes() == b0}
    # what the player or the game showed is kept: a Learn choice in a backup folder, a manual one
    for method in ("aprendizaje", "manual"):
        a, name = 1999967 + (method == "manual"), f"Upg{method}"
        game(name, a, {"settings.ini": TEXT, "Backup/settings.ini": TEXT})
        old_spec(a, "Backup/settings.ini", name, method=method)
        await p.get_game(a)
        out[method] = ((m._load_discovered(a) or {}).get("file") or "").split("/")[-2:]
    return out


async def ambiguity(p):
    """Two profile folders whose settings both changed in a session, same keys, same time: neither is taken, at
    close (passive) or in Learn, and nothing is written; then a game with one clear file is taken as before."""
    out = {}
    for n, (a, how) in enumerate(((1999970, "close"), (1999971, "learn"))):
        name = f"Prof{n}"
        base = game(name, a, {"profileA/settings.ini": TEXT, "profileB/settings.ini": TEXT})
        old = time.time() - 3600
        for f in base.rglob("*.ini"):
            os.utime(f, (old, old))
        loc = m._find_app(a)
        m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
        if how == "close":
            snap = m.discovery.snapshot(Path(loc["prefix"]), loc["install_dir"])
            (m.LEARN_DIR / f"{a}.passive.json").write_text(json.dumps(snap))
        else:
            await p.learn_start(a)
        t = time.time()
        for f in base.rglob("*.ini"):
            f.write_text(TEXT.replace("High", "Low"))
            os.utime(f, (t, t))
        files0 = {f: f.read_bytes() for f in base.rglob("*.ini")}
        r = await p._on_exit(a) if how == "close" else await p.learn_finish(a)
        a2 = await p.apply_graphics(a, "equilibrado")
        out[how] = {"spec": (m._load_discovered(a) or {}).get("file"),
                    "code": (r or {}).get("code") if how == "learn" else None,
                    "written": any(f.read_bytes() != b for f, b in files0.items()), "apply": bool(a2.get("ok"))}
    return out


async def lifecycle(p):
    """An Optimize stopped at each boundary of its life: after its copy, after its journal, after its files, after
    the copy is confirmed. The game's file ends as it was, or as written with its copy listed; never a listed copy
    that holds the current settings (Restore would do nothing) and never a removed copy that's needed."""
    out = {}
    a = 1999975
    f = game("Life", a, {"settings.ini": TEXT}) / "settings.ini"
    await p.get_game(a)
    await p.apply_graphics(a, "calidad")  # a first copy, the original settings
    fs = m.filesafe

    class Stop(BaseException):
        pass

    def at(obj, name, when="before"):
        real = getattr(obj, name)

        def stop(*x, **k):
            if when == "after":
                real(*x, **k)
            raise Stop()
        setattr(obj, name, stop)
        return lambda: setattr(obj, name, real)

    stops = {
        "after_copy": lambda: at(fs, "_write_journal"),
        "after_journal": lambda: at(fs.Temps, "make"),
        "after_files": lambda: at(fs, "promote"),
        "after_confirmed": lambda: journal_unlink_stops(),
    }

    def journal_unlink_stops():  # the copy is confirmed (listed), the journal not yet removed
        real = fs._quiet

        def quiet(fn, *x):
            if getattr(fn, "__name__", "") == "unlink" and getattr(fn, "__self__", None) == m._journal(a):
                raise Stop()
            return real(fn, *x)
        fs._quiet = quiet
        return lambda: setattr(fs, "_quiet", real)
    for where, arm in stops.items():
        before, listed = f.read_bytes(), m._stamps(a)
        undo = arm()
        try:
            await p.apply_graphics(a, "bateria")
        except Stop:
            pass
        finally:
            undo()
        stopped = {"listed": m._stamps(a) != listed, "file_same": f.read_bytes() == before,
                   "provisional": len([d for d in (m.BACKUP_DIR / str(a)).iterdir() if fs.provisional(d)])}
        rec = m._recover(a)
        newer = [s for s in m._stamps(a) if s not in listed]
        out[where] = {**stopped, "recovered": bool(rec), "file_back": f.read_bytes() == before,
                      "new_listed": len(newer),
                      "dirs": len([d for d in (m.BACKUP_DIR / str(a)).iterdir() if d.is_dir()])}
    # an unconfirmed copy left behind: removed once old, only when no journal refers to it, and none when a journal
    # there can't be read (it might refer to it)
    left = fs.orphans(m.BACKUP_DIR / str(a), 0)
    out["orphans_now"] = len(left)
    old = time.time() - 7200
    for d in left:
        os.utime(d / fs.PENDING, (old, old))
    bad = m.BACKUP_DIR / str(a) / "journal.failed-x.json"
    bad.write_text("{not json")
    m._recover(a)
    out["kept_with_unreadable_journal"] = len(fs.orphans(m.BACKUP_DIR / str(a), 0)) == 0 and all(d.exists() for d in left)
    bad.unlink()
    m._recover(a)
    out["orphans_after"] = sum(d.exists() for d in left)
    # Restore's target is the copy before the last confirmed Optimize: it differs from the current file
    out["restore_differs"] = not m._same_as_copy(a, m._stamps(a)[-1], [f])
    r = await p.restore_last(a)
    out["restore_ok"] = bool(r.get("ok"))
    return out


def failing_record(*paths):
    """main._write_own fails for these records (the others are written): a record step that fails halfway."""
    real = m._write_own

    def write(path, text):
        if Path(path) in [Path(x) for x in paths]:
            raise OSError(5, "simulated record failure")
        return real(path, text)
    m._write_own = write
    return lambda: setattr(m, "_write_own", real)


async def after_write(p):
    """A step after the write fails (the record of what was applied, the game's state, a restore's record): the
    write is undone and the records too, or, if the files can't go back, the result says so and the copy is
    listed for Restore."""
    out = {}
    a = IDS["JSON"]
    f = FILES["JSON"]
    await p.get_game(a)
    for name, target in (("applied", m._applied_file(a)), ("state", m._last_file(a))):  # first, second record
        before, listed = f.read_bytes(), m._stamps(a)
        meta = {x: x.read_bytes() if x.exists() else None for x in (m._applied_file(a), m._last_file(a))}
        undo = failing_record(target)
        try:
            r = await p.apply_graphics(a, "equilibrado")
        finally:
            undo()
        out[name] = {"code": r.get("code"), "rolled_back": r.get("rolled_back"), "file_same": f.read_bytes() == before,
                     "copies_same": m._stamps(a) == listed,
                     "records_same": all((x.read_bytes() if x.exists() else None) == v for x, v in meta.items())}
    # and a record can't go back either: partial, never "rolled back", the copy listed for Restore
    before, listed = f.read_bytes(), m._stamps(a)
    real_put = m.filesafe._put_meta
    undo = failing_record(m._last_file(a))
    m.filesafe._put_meta = lambda meta, after: (list(meta or {}), [])
    try:
        r = await p.apply_graphics(a, "equilibrado")
    finally:
        undo()
        m.filesafe._put_meta = real_put
    out["undo_fails"] = {"code": r.get("code"), "rolled_back": r.get("rolled_back"), "file_back": f.read_bytes() == before,
                         "copy_listed": len(m._stamps(a)) == len(listed) + 1}
    r = await p.restore_last(a)
    out["undo_fails"]["restore_ok"] = bool(r.get("ok")) and f.read_bytes() == before
    # Restore whose record fails: the restore is undone (the optimized file stays, its copy listed)
    ok = await p.apply_graphics(a, "equilibrado")
    optimized, listed = f.read_bytes(), m._stamps(a)
    undo = failing_record(m._last_file(a))
    try:
        r = await p.restore_last(a)
    finally:
        undo()
    out["restore_record"] = {"applied": bool(ok.get("ok")), "code": r.get("code"),
                             "file_same": f.read_bytes() == optimized, "copies_same": m._stamps(a) == listed,
                             "applied_kept": m._applied_file(a).exists()}
    r = await p.restore_last(a)
    out["restore_record"]["then_ok"] = bool(r.get("ok"))
    return out



async def transaction(p):
    """The whole of an Optimize on two files: write, record, confirm. Stopped between write and record, or with the
    record failing and the undo itself stopped after the first file, recovery puts back files and records alike;
    running it again changes nothing; a later change by the player is left alone and the copy kept."""
    out = {}
    a = 1999976
    base = game("Tx", a, {"settings.ini": TEXT, "Engine.ini": "[Video]\nShadowQuality=High\nTextureQuality=High\n"
                                                              "EffectsQuality=High\nReflectionQuality=High\n"})
    paths = [base / "settings.ini", base / "Engine.ini"]
    fs = m.filesafe

    class Stop(BaseException):
        pass

    def state():
        return ([x.read_bytes() for x in paths],
                [x.read_bytes() if x.exists() else None for x in (m._applied_file(a), m._last_file(a))])

    m._save_applied(a, {"preset": "calidad", "changes": []})
    m._set_last(a, preset="calidad")
    targets = {x: x.read_bytes().replace(b"High", b"Low") for x in paths}

    def recover_twice():
        r1 = m._recover(a)
        after1 = state()
        r2 = m._recover(a)
        return r1, after1, r2

    # 1. stopped between the write and its record
    before = state()
    real_done = fs.done
    fs.done = lambda *x: (_ for _ in ()).throw(Stop())
    try:
        m._commit(a, dict(targets), "optimize", "bateria", None, lambda: {m._applied_file(a): {"preset": "bateria"}})
    except Stop:
        pass
    finally:
        fs.done = real_done
    mid = state()
    r1, after1, r2 = recover_twice()
    out["stop_before_done"] = {"written_and_recorded": mid != before, "rolled_back": (r1 or {}).get("rolled_back"),
                               "back": after1 == before, "again_nothing": r2 is None, "still": state() == before,
                               "copies": len(m._stamps(a))}
    # 2. record fails, the undo stops after the first file; then recovery finishes it
    before = state()
    real_replace = fs.IO.replace
    calls = {"n": 0}

    def replace(src, dst):
        real_replace(src, dst)
        if Path(dst) in paths and str(src).endswith(".sweetspot-tmp"):
            calls["n"] += 1
            if calls["n"] == 3:  # 1-2: the write; 3: the undo's first file
                raise Stop()

    def record():  # the applied record is written, the state's fails
        return {m._applied_file(a): {"preset": "bateria"}, m._last_file(a): {"preset": "bateria"}}
    fs.IO.replace = staticmethod(replace)
    undo = failing_record(m._last_file(a))
    try:
        m._commit(a, dict(targets), "optimize", "bateria", None, record)
    except Stop:
        pass
    finally:
        fs.IO.replace = staticmethod(real_replace)
        undo()
    mid = state()
    r1, after1, r2 = recover_twice()
    out["undo_stopped"] = {"half": mid[0] == [before[0][0], targets[paths[1]]],  # first back, second still written
                           "rolled_back": (r1 or {}).get("rolled_back"), "back": after1 == before,
                           "again_nothing": r2 is None, "copies": len(m._stamps(a))}
    # 3. stopped again inside the recovery itself, then recovered: the same end
    before = state()
    fs.done = lambda *x: (_ for _ in ()).throw(Stop())
    try:
        m._commit(a, dict(targets), "optimize", "bateria", None, lambda: {m._applied_file(a): {"preset": "bateria"}})
    except Stop:
        pass
    finally:
        fs.done = real_done
    real_put = fs._put_meta
    fs._put_meta = lambda *x: (_ for _ in ()).throw(Stop())
    try:
        m._recover(a)
    except Stop:
        pass
    finally:
        fs._put_meta = real_put
    journal_kept = m._journal(a).exists()
    r1, after1, r2 = recover_twice()
    out["recovery_stopped"] = {"journal_kept": journal_kept, "rolled_back": (r1 or {}).get("rolled_back"),
                               "back": after1 == before, "again_nothing": r2 is None}
    # 4. the player changed one file before the recovery: that file stays theirs, the copy stays
    before = state()
    fs.done = lambda *x: (_ for _ in ()).throw(Stop())
    try:
        m._commit(a, dict(targets), "optimize", "bateria", None, lambda: {m._applied_file(a): {"preset": "bateria"}})
    except Stop:
        pass
    finally:
        fs.done = real_done
    paths[1].write_bytes(b"[Video]\nShadowQuality=Epic\n")
    copies = list((m.BACKUP_DIR / str(a)).iterdir())
    r1 = m._recover(a)
    out["player_changed"] = {"clean": (r1 or {}).get("clean"), "rolled_back": (r1 or {}).get("rolled_back"),
                             "first_back": paths[0].read_bytes() == before[0][0],
                             "players_kept": paths[1].read_bytes() == b"[Video]\nShadowQuality=Epic\n",
                             "records_back": state()[1] == before[1],
                             "copy_kept": all(c.exists() for c in copies if c.is_dir()),
                             "copy_listed": len(m._stamps(a)) == out["undo_stopped"]["copies"] + 1}
    # 5. a record that can't go back: never reported as rolled back
    paths[1].write_bytes(before[0][1])
    fs.done = lambda *x: (_ for _ in ()).throw(Stop())
    try:
        m._commit(a, dict(targets), "optimize", "bateria", None, lambda: {m._applied_file(a): {"preset": "bateria"}})
    except Stop:
        pass
    finally:
        fs.done = real_done
    fs._put_meta = lambda meta, after: (list(meta or {}), [])
    try:
        r1 = m._recover(a)
    finally:
        fs._put_meta = real_put
    out["record_fails"] = {"rolled_back": (r1 or {}).get("rolled_back"), "clean": (r1 or {}).get("clean")}
    return out



async def later_choices(p):
    """An operation stopped before its records, recovery put off while the game runs, the player then cancels the
    queued Optimize and picks another goal and FPS limit: recovery puts the files back and keeps every later choice
    (never a cancelled queue back). For an Optimize and for a Restore."""
    out = {}

    class Stop(BaseException):
        pass

    def stop():
        raise Stop()

    for n, kind in enumerate(("optimize", "restore")):
        a = 1999977 + n
        f = game(f"Later{n}", a, {"settings.ini": TEXT}) / "settings.ini"
        before = f.read_bytes()
        m._set_last(a, goal_key="bateria", fps_target=40, gfx_pending="bateria")
        try:
            m._commit(a, {f: before.replace(b"High", b"Low")}, kind, "bateria" if kind == "optimize" else None,
                      None, stop)
        except Stop:
            pass
        pending = m._journal(a).exists()
        running = m._game_running
        m._game_running = lambda x: x == a
        put_off = await p._recover_pending(set())
        m._game_running = running
        await p.queue_graphics(a, None)
        await p.set_game_goal(a, "equilibrado")
        await p.set_fps_target(a, 45)
        want = ("equilibrado", 45, None)
        await p._recover_pending(set())
        last = m._get_last(a)
        got = (last.get("goal_key"), last.get("fps_target"), last.get("gfx_pending"))
        await p._recover_pending(set())
        again = m._get_last(a)
        out[kind] = {"pending": pending, "put_off": put_off == [], "choices_kept": got == want,
                     "file_back": f.read_bytes() == before, "journal_left": m._journal(a).exists(),
                     "again_same": (again.get("goal_key"), again.get("fps_target"), again.get("gfx_pending")) == want}
    return out


FILES = {}


async def capabilities_scenario(p):
    """U1 (docs/CAPABILITIES.md): what the backend decides for fictional games with no history, through the real
    endpoints: unknown capabilities, an external power owner, a failed part, a quick change of game, and which
    measurements this device's sessions gave."""
    out = {}
    def st(ev):
        return {"code": ev["state"]["code"], "graphics": ev["caps"]["graphics"]["status"],
                "power": ev["caps"]["power"]["status"], "fps_limit": ev["caps"]["fps_limit"]["status"],
                "measure": sorted({c["status"] for c in ev["caps"]["measure"].values()}),
                "optimize": next((a["parts"] for a in ev["state"]["actions"] if a["id"] == "optimize"), [])}
    e, i, s = IDS["Empty"], IDS["INI"], IDS["Shortcut"]
    out["empty"] = st((await p.get_game(e))["eval"])
    out["shortcut"] = st((await p.get_game(s))["eval"])
    # The panel saw Panel de Control owning the power limit of one game, and SweetSpot's own backend for another,
    # one right after the other: each keeps its own observation
    # (Panel de Control on, as the panel saw it: one game's limit is Panel's own, the other's SweetSpot may write)
    panel_was = m._panel_active
    m._panel_active = lambda: True
    try:
        a = await p.game_state(e, {"power": {"backend": "panel", "writable": False, "current": 15, "own": False}})
        b = await p.game_state(i, {"power": {"backend": "panel", "writable": True, "current": 15, "own": False}})
        out["quick"] = {"a": st(a), "b": st(b), "a_again": st((await p.get_game(e))["eval"]),
                        "external_line": any(l.get("code") == "external" for l in a["state"]["lines"])}
    finally:
        m._panel_active = panel_was
    # Panel de Control turned off since: its old observation no longer describes this console
    out["stale_dropped"] = (await p.get_game(e))["eval"]["caps"]["power"]["status"] != "external"
    # A part the panel couldn't apply stays until it is applied, in the list too
    nb = p._power_backend()  # this console's own backend (none on the simulated devices)
    await p.game_state(i, {"power": {"backend": nb, "writable": True}})
    await p.record_apply(i, {"power": {"ok": False, "reason": "rejected"}})
    listed = {x["appid"]: x for x in await p.list_games()}
    out["incomplete"] = {"panel": (await p.game_state(i, {"power": {"backend": nb, "writable": True}}))["state"]["code"],
                         "list": ((listed.get(i) or {}).get("eval") or {}).get("state", {}).get("code"),
                         "status": (await p.game_status(i))["eval"]["state"]["code"]}
    await p.record_apply(i, {"power": {"ok": True}})
    out["incomplete"]["after_ok"] = (await p.game_state(i, {"power": {"backend": nb, "writable": True}}))["state"]["code"]
    # Measuring, per metric, on a device with no session yet: a long session with FPS but no APU watts
    if not m.MEASURE_SEEN.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("outside the test directory")
    m.MEASURE_SEEN.unlink(missing_ok=True)
    before = sorted({c["status"] for c in (await p.get_game(e))["eval"]["caps"]["measure"].values()})
    fake_session(p, e, 41, 35, 0, 0, minutes=12, apu=False)
    p._close_session(e)
    ms = (await p.get_game(e))["eval"]["caps"]["measure"]
    out["measure"] = {"before": before, "fps": ms["fps"]["status"], "apu_w": ms["apu_w"]["status"],
                      "temp": ms["temp"]["status"]}
    return out


async def surfaces(p, a) -> dict:
    """The game's state on every surface, through the methods that feed each: the panel (get_game, and game_state
    with no new observation), the library label (game_status), the game list (list_games) and, with the game open,
    the launch notice."""
    out = {"panel": (await p.get_game(a))["eval"]["state"]["code"],
           "library": (await p.game_status(a))["eval"]["state"]["code"],
           "list": next(((x.get("eval") or {}).get("state", {}).get("code") for x in await p.list_games()
                         if x["appid"] == a), None)}
    if a in getattr(p, "_sessions", {}):
        got, was, wait = [], p._notice, m.LAUNCH_NOTICE_S

        async def keep(appid, d):
            got.append(d)
        p._notice, m.LAUNCH_NOTICE_S = keep, 0
        late = p._sessions[a].pop("late", None)
        try:
            await p._launch_notice(a)
        finally:
            p._notice, m.LAUNCH_NOTICE_S = was, wait
            if late is not None:
                p._sessions[a]["late"] = late
        out["notice"] = next((d.get("state") for d in got if d.get("kind") == "status"), None)
    return out


async def steam_answer(p, a, d: dict):
    """Steam's answer as the frontend sends it (src/steamperf.ts): with the number of the request it wrote."""
    req = ((m._get_last(a) or {}).get("steam_pending") or {}).get("req")
    return await p.steam_written(a, {**d, **({"req": req} if req is not None else {})})


def fit(w):
    """Watts of a scenario written for the Ally X, on the console it runs on: a Deck takes no more than 15."""
    return w if DEVICE == "rog_ally_x" else {30: 15, 25: 13, 22: 14, 17: 14, 16: 14}[w]


def wants(a, w, *goals):
    """Makes w the watts proposed for these goals of a game at its FPS target now, through the old lab's file (None: no longer)."""
    try:
        d = json.loads(m.LAB_FILE.read_text())
    except (OSError, ValueError):
        d = {}
    for g in goals:
        d.setdefault(str(a), {}).pop(g, None)
        if w is not None:
            d[str(a)][g] = {"best": w, "target": m._game_fps(a, g)}
    m.LAB_FILE.write_text(json.dumps(d))


def _detail(ev) -> dict:
    c = ev["config"]
    return {"code": ev["state"]["code"],
            "waiting": sorted((l["when"], tuple(l["parts"])) for l in ev["state"]["lines"] if l["code"] == "waiting"),
            "applied": next((l["parts"] for l in ev["state"]["lines"] if l["code"] == "applied"), []),
            "optimize": next((a["parts"] for a in ev["state"]["actions"] if a["id"] == "optimize"), []),
            "fps": {k: (c.get("fps_limit") or {}).get(k) for k in ("recommended", "current", "matches", "applied", "wait")},
            "power": c.get("power")}


async def sequences(p):
    """Codex's review of #72 as real sequences on one fictional game, every surface checked at each step: apply with
    the game closed, open it and Steam confirms, the player moves Steam's FPS slider, the FPS target and the goal
    change, apply with the game open, it closes and the graphics are written, another game in between."""
    i, e = IDS["INI"], IDS["Empty"]
    out = {}
    m._game_running = lambda a: a in getattr(p, "_sessions", {})
    goal = "bateria"
    await p.set_game_goal(i, goal)
    await p.set_fps_target(i, None)
    fps = m._game_fps(i, goal)
    # 1. Optimize with the game closed: graphics written now, the FPS limit waits for the launch
    out["gfx_closed"] = (await p.apply_graphics(i, goal)).get("ok")
    await p.set_fps_cap(i, fps)
    out["closed"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # 2. The game opens: until Steam confirms the write, it still waits; then it is applied
    fake_session(p, i, fps, fps - 5, 60, 0, minutes=1, apu=False)
    out["opened"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    await steam_answer(p, i, {"fps": fps})
    out["confirmed"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # 3. The player moves Steam's FPS slider: neither matching nor applied by SweetSpot
    await p.steam_written(i, {"player": True, "fps": fps + 10})
    out["player_fps"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # ... and back to the recommended value: it matches, but it's the player's, not SweetSpot's
    await p.steam_written(i, {"player": True, "fps": fps})
    out["player_back"] = _detail((await p.get_game(i))["eval"])
    # 4. A new FPS target, then a new goal: the old comparison is never reused
    await p.set_fps_target(i, 60 if fps != 60 else 45)
    out["new_target"] = _detail((await p.get_game(i))["eval"])
    goal2 = "calidad"
    await p.set_game_goal(i, goal2)
    await p.set_fps_target(i, None)
    fps2 = m._game_fps(i, goal2)
    out["new_goal"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # 5. Optimize with the game open: graphics at the close, the FPS limit as soon as Steam confirms
    out["queued_ok"] = await p.queue_graphics(i, goal2)
    await p.set_fps_cap(i, fps2)
    out["open_apply"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # 6. Another game in between, then back
    await p.get_game(e)
    await p.game_state(e, {"power": {"backend": None}})
    out["back"] = _detail((await p.get_game(i))["eval"])
    # 7. It closes before Steam confirmed: the queued graphics are written; the FPS limit waits for the next launch
    p._sessions.pop(i, None)
    await p._apply_queued(i, goal2)
    out["closed_after"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    await steam_answer(p, i, {"fps": fps2})
    out["all_written"] = {**await surfaces(p, i), **_detail((await p.get_game(i))["eval"])}
    # 8. A failure while queueing stays as an incomplete application, everywhere
    out["queue_bad"] = await p.queue_graphics(i, "not_a_goal")
    out["queue_failed"] = await surfaces(p, i)
    await p.apply_graphics(i, goal2)
    out["queue_cleared"] = (await p.get_game(i))["eval"]["state"]["code"]

    # Power through Panel de Control: values, stamped with the goal and FPS target they were seen at
    panel_was = m._panel_active
    m._panel_active = lambda: True
    try:
        out["panel_silent"] = (await p.game_state(i, {}))["caps"]["power"]["status"]
        wants(i, 12, goal2)
        await p.panel_left(i, {"watts": 12, "fps": None})
        ev = await p.game_state(i, {"power": {"backend": "panel", "writable": True, "current": 12, "own": True}})
        out["panel_match"] = _detail(ev)["power"]
        await p.set_game_goal(i, goal)
        out["panel_after_goal"] = _detail((await p.get_game(i))["eval"])["power"]
        await p.set_game_goal(i, goal2)
        await p.game_state(i, {"power": {"backend": "panel", "writable": True, "current": 12, "own": True}})
        await p.set_tdp_pending(i, "k", 10)
        out["panel_pending"] = _detail((await p.get_game(i))["eval"])["power"]
        await p.set_tdp_pending(i, None, None)
        wants(i, None, goal2)
    finally:
        m._panel_active = panel_was

    # A non-Steam game without settings, closed four times, on a device that measures FPS: measuring only, on
    # every surface (the list and the library used to skip what the panel had already found)
    x = 3100000555
    await p.set_game_goal(x, "bateria")
    for f in (m.LEARN_DIR / f"{x}.closes", m.MEASURE_SEEN):
        if not f.resolve().is_relative_to(t.TMP.resolve()):
            raise RuntimeError("outside the test directory")
    m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
    (m.LEARN_DIR / f"{x}.closes").write_text(str(m.discovery.WAIT_CLOSES))
    seen_was = m.MEASURE_SEEN.read_text() if m.MEASURE_SEEN.exists() else None
    m.MEASURE_SEEN.write_text(json.dumps({"fps": True}))
    out["measure_only"] = await surfaces(p, x)
    if seen_was is None:
        m.MEASURE_SEEN.unlink()
    else:
        m.MEASURE_SEEN.write_text(seen_was)

    # Second review: a native limit saved with the game closed waits for the launch until it's written
    if not m.NATIVE_TDP.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("outside the test directory")
    nat_was = m.NATIVE_TDP.read_text() if m.NATIVE_TDP.exists() else None
    m.NATIVE_TDP.write_text(json.dumps({str(i): 12}))
    m._set_last(i, native_written=None)
    rv = {}
    rv["helper_saved"] = m._power_config(i, {"value": 12}, "helper", False)
    m._set_last(i, native_written=12)
    rv["helper_written"] = m._power_config(i, {"value": 12}, "helper", False)
    st_was = (m._get_last(i) or {}).get("steam")
    m._set_last(i, steam={})
    rv["som_saved"] = m._power_config(i, {"value": 12}, "steamos-manager", False)
    m._set_last(i, steam=st_was)
    if nat_was is None:
        m.NATIVE_TDP.unlink()
    else:
        m.NATIVE_TDP.write_text(nat_was)
    rv["fps_legacy_new"] = m._fps_config(i, {"fps_cap": 40}, 40, False).get("wait")
    rv["fps_legacy_handed"] = m._fps_config(i, {"fps_cap": 40, "steam_pending": {}}, 40, False).get("wait")
    rv["bad_rows"] = m._game_eval(i, None, False, sessions_all={str(i): ["junk", {"goal": goal2, "target": "x",
                                                                                  "min": 12}]})["perf"]["sessions"]
    e0 = (m._get_last(i) or {}).get("obs_epoch")
    await p.record_apply(i, {"fps_limit": {"ok": True}})
    rv["epoch_fps_only"] = (m._get_last(i) or {}).get("obs_epoch") == e0
    await p.record_apply(i, {"power": {"ok": True}})
    rv["epoch_power"] = (m._get_last(i) or {}).get("obs_epoch") != e0
    await p.get_game(e)  # a game without settings found: its slow looks are reused...
    before = {k: v[1] for k, v in m._PROBES.items() if k[0] == e}
    await p.get_game(e)
    rv["reused"] = before == {k: v[1] for k, v in m._PROBES.items() if k[0] == e}
    await p.get_game(e, True)  # ...except when asked to look again
    after = {k: v[1] for k, v in m._PROBES.items() if k[0] == e}
    rv["fresh_looks_again"] = bool(before) and all(after.get(k, 0) > t0 for k, t0 in before.items())
    out["review2"] = rv

    # Third review: the FPS limit's request, its answer from Steam, a refusal and a retry
    rv = {}
    g = IDS["JSON"]
    await p.set_game_goal(g, "bateria")
    want = m._game_fps(g, "bateria")
    fake_session(p, g, want, want - 5, 60, 0, minutes=1, apu=False)
    await p.set_fps_cap(g, want)
    req1 = (m._get_last(g) or {}).get("steam_pending", {}).get("req")
    rv["numbered"] = isinstance(req1, int)
    await p.steam_written(g, {"failed": True, "fps": want, "req": req1})  # Steam refused the write
    ev = (await p.get_game(g))["eval"]
    rv["refused"] = (ev["state"]["code"], ev["config"]["fps_limit"].get("wait"))
    await p.set_fps_cap(g, want)  # retry: a new request
    req2 = (m._get_last(g) or {}).get("steam_pending", {}).get("req")
    rv["new_number"] = req2 != req1
    await p.record_apply(g, {})  # the panel records nothing while it waits
    rv["retry_waiting"] = (await p.get_game(g))["eval"]["state"]["code"]
    await p.steam_written(g, {"fps": want, "req": req1})  # a late answer to the first request
    c = (await p.get_game(g))["eval"]
    rv["old_answer"] = (c["state"]["code"], c["config"]["fps_limit"].get("wait"), c["config"]["fps_limit"]["applied"])
    await p.steam_written(g, {"fps": want + 5, "req": req2})  # this request's number, another value
    rv["other_value"] = (await p.get_game(g))["eval"]["config"]["fps_limit"].get("wait")
    await p.steam_written(g, {"fps": want, "req": req2})  # this request, this value
    c = (await p.get_game(g))["eval"]
    rv["confirmed"] = (c["state"]["code"] != "incomplete", c["config"]["fps_limit"]["applied"],
                       "fps_limit" not in m._op_get(g))
    p._sessions.pop(g, None)
    out["review3"] = rv

    # Fourth review: late and repeated answers from Steam never change a completed request
    rv = {}
    u = IDS["Unreal"]
    await p.set_game_goal(u, "bateria")
    m._op_set(u, None)

    def snap():
        last = m._get_last(u) or {}
        return {k: last.get(k) for k in ("steam", "steam_pending", "steam_player")} | {"op": m._op_get(u)}

    for case in ("late_answer", "late_failure"):
        await p.set_fps_cap(u, 50)
        first = (m._get_last(u) or {})["steam_pending"]["req"]
        await p.set_fps_cap(u, 40)
        second = (m._get_last(u) or {})["steam_pending"]["req"]
        await p.steam_written(u, {"fps": 40, "req": second})
        before = snap()
        late = {"fps": 50, "req": first, **({"failed": True} if case == "late_failure" else {})}
        await p.steam_written(u, late)
        after = snap()
        rv[case] = {"unchanged": after == before, "fps": (after["steam"] or {}).get("fps"),
                    "incomplete": "fps_limit" in after["op"], "first_before_second": first < second}
    # the current request's answer again, once it was handled: nothing changes
    before = snap()
    await p.steam_written(u, {"fps": 40, "req": second})
    await p.steam_written(u, {"fps": 40, "req": second, "failed": True})
    rv["duplicate_unchanged"] = snap() == before
    # the player moves Steam's slider, then a repeated answer arrives: the player's value stays theirs
    await p.steam_written(u, {"player": True, "fps": 45})
    before = snap()
    await p.steam_written(u, {"fps": 40, "req": second})
    rv["player_kept"] = snap() == before and before["steam"]["fps"] == 45 and before["steam_player"]["fps"] is True
    # an answer from an older frontend, without a number, still works by value (data from before)
    m._set_last(u, steam_pending={"fps": 30}, steam_req=None)
    await p.steam_written(u, {"fps": 30})
    last = m._get_last(u) or {}
    rv["unnumbered_ok"] = (last.get("steam") or {}).get("fps") == 30 and "fps" not in (last.get("steam_pending") or {})
    out["review4"] = rv

    # Sessions: only whole ones at this goal and FPS target count
    sess = m.SESSIONS
    if not sess.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("outside the test directory")
    d = json.loads(sess.read_text()) if sess.exists() else {}
    d[str(i)] = [{"goal": goal2, "target": fps2, "min": 12},
                 {"goal": goal2, "target": fps2, "min": 12, "mixed": True},
                 {"goal": goal2, "target": 30 if fps2 != 30 else 45, "min": 12},
                 {"goal": goal, "target": fps2, "min": 12},
                 {"preset": goal2, "min": 12}]
    sess.write_text(json.dumps(d))
    out["sessions"] = (await p.get_game(i))["eval"]["perf"]["sessions"]
    return out


async def evidence_scenario(p):
    """Plan U2: a fictional game whose graphics SweetSpot can't read, with an effective power limit of 15 W."""
    out = {}
    e = IDS["Small"]
    await p.set_game_goal(e, "bateria")
    t_ = m._game_fps(e, "bateria")

    def short(r):
        ev = r["ev"]
        return {k: (ev[k]["ok"] if ev[k]["ok"] else ev[k]["why"]) for k in ("fps", "power", "graphics")}
    old = m._power_now
    limit = {"w": 15}
    m._power_now = lambda appid, backend: {"source": "steam", "limit": limit["w"], "pending": False}
    try:
        fake_session(p, e, t_, t_ - 3, 70, 12)
        out["plain"] = short(await close(p, e))
        out["trials"] = []
        for w in (12, 11.5):
            fake_session(p, e, t_, t_ - 3, 70, w)
            await p.controlled_trial(e, "Harbour, same route", True)
            ev = (await close(p, e))["ev"]["power"]
            out["trials"].append({"fps": True, "power": ev["ok"], "confidence": ev["confidence"]})
        fake_session(p, e, t_, t_ - 3, 70, 12)
        await p.controlled_trial(e, "Harbour, same route", True)
        limit["w"] = 13  # the limit moved during the session
        out["changed"] = (await close(p, e))["ev"]["power"]["why"]
        limit["w"] = 15
        fake_session(p, e, t_, t_ - 3, 70, 12)
        p._sessions[e]["apu_n"] = 3  # too few power readings
        await p.controlled_trial(e, "Harbour, same route", True)
        out["coverage"] = (await close(p, e))["ev"]["power"]["why"]
        fake_session(p, e, t_, t_ - 3, 70, 0, apu=False)
        r = await close(p, e)
        out["fps_only"] = {"recorded": bool(r), "fps": r["ev"]["fps"]["ok"], "power": r["ev"]["power"]["why"]}
        fake_session(p, e, t_, t_ - 3, 70, 12)
        p._sessions[e]["plugged_any"] = True
        out["plugged_no_bat"] = "bat" not in (await close(p, e))
    finally:
        m._power_now = old
    evd = await p.energy_evidence(e)
    out["comparable_n"] = len(evd["comparisons"])
    out["comparison"] = evd["comparisons"][0] if evd["comparisons"] else None
    tune = m._tune_get(e, "bateria", t_)
    out["learned"] = {k: v for k, v in tune.items() if k in ("votes", "watts", "new", "gfx", "note")} if tune else {}
    m._set_last(e, steam_pending={"watts": 12, "req": 99}, steam={"watts": 15})
    out["pending"] = m._power_now(e, "steamos-manager")
    m._set_last(e, steam_pending={}, steam={})
    # Graphics learning still works where it did: a non-Steam shortcut (its FPS limit saved, Steam has no profile for
    # it) and a Steam game whose limit an older version saved and never handed to Steam
    sc, ini = IDS["Shortcut"], IDS["INI"]
    out["legacy_ctx"] = {}
    for name, a in (("shortcut", sc), ("unverified", ini)):
        g = "bateria"
        await p.set_game_goal(a, g)
        await p.apply_graphics(a, g)
        tg = m._game_fps(a, g)
        m._set_last(a, fps_cap=tg, steam=None, steam_pending=None)
        out["legacy_ctx"][name] = {"source": m._fps_limit_now(a)["source"], "opt": p._learn_context(a).get("opt")}
    m._set_last(ini, fps_cap=m._game_fps(ini, "bateria"), steam_pending={"fps": 30, "req": 5})
    out["legacy_ctx"]["pending"] = {"source": m._fps_limit_now(ini)["source"], "opt": p._learn_context(ini).get("opt")}
    m._set_last(ini, steam_pending={})
    return out


async def u2_review(p):
    """Codex review of #73 (1932f0a), through the real endpoints: Measure without watts and without a profile,
    power votes only from energy evidence (the recommendation persisted), Panel de Control's observation only while
    valid."""
    out = {}
    if not m.SESSIONS.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("outside the test directory")

    # 1. get_sessions with watts missing: only FPS, and mixed in both orders
    def put(appid, rows):
        d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
        d[str(appid)] = rows
        m.SESSIONS.write_text(json.dumps(d))
        m.EVIDENCE.unlink(missing_ok=True)  # (made again from this history)
    base = {"preset": "sin_perfil", "goal": "bateria", "target": 40, "fps": 40.0, "low": 35.0, "at": "2026-12-21 10:00"}
    nw = {**base, "min": 10, "w": None}
    ww = {**base, "min": 30, "w": 12.0, "at": "2026-12-21 11:00"}
    x = 1999970
    res = {}
    for name, rows in (("only_fps", [nw, nw]), ("fps_then_watts", [nw, ww]), ("watts_then_fps", [ww, nw])):
        put(x, rows)
        g = await p.get_sessions(x, "bateria", 40)
        res[name] = {"preset_w": g["presets"]["sin_perfil"]["w"], "group_w": g["group"]["w"],
                     "group_n": g["group"]["n"], "group_fps": g["group"]["fps"]}
    out["no_watts"] = res

    # 2. Measure for games without a profile, with nothing editable, and a shortcut: with and without watts
    res = {}
    for name, a in (("no_profile", 1999971), ("not_editable", IDS["Small"]), ("shortcut", 3100000777)):
        await p.set_game_goal(a, "bateria")
        tg = m._game_fps(a, "bateria")
        put(a, [])
        fake_session(p, a, tg, tg - 3, 70, 11)
        r1 = await close(p, a)
        fake_session(p, a, tg, tg - 3, 70, 0, apu=False)
        r2 = await close(p, a)
        g = (await p.get_sessions(a, "bateria", tg))["group"]
        res[name] = {"goal": [r1["goal"], r2["goal"]], "n": g["n"], "w": g["w"], "fps": g["fps"] == tg}
    # the priority changed mid-game: attributed to neither
    a = 1999972
    await p.set_game_goal(a, "bateria")
    put(a, [])
    fake_session(p, a, 40, 37, 70, 11)
    await p.set_game_goal(a, "calidad")
    r = await close(p, a)
    gb = (await p.get_sessions(a, "bateria", m._game_fps(a, "bateria")))["group"]["n"]
    gc = (await p.get_sessions(a, "calidad", m._game_fps(a, "calidad")))["group"]["n"]
    res["changed_goal"] = {"goal": r["goal"], "n": [gb, gc]}
    out["measure"] = res

    # 3. Power votes only from energy evidence: the recommendation persisted after two sessions
    a = IDS["JSON"]
    goal = "bateria"
    await p.set_game_goal(a, goal)
    await p.apply_graphics(a, goal)
    tg = m._game_fps(a, goal)
    await p.set_fps_cap(a, tg)
    await steam_answer(p, a, {"fps": tg})
    old = m._power_now
    res = {}
    cases = {
        "valid": ({"source": "steam", "limit": 15, "pending": False}, None, {}),
        "one_reading": ({"source": "steam", "limit": 15, "pending": False}, None, {"apu_n": 1, "gpu_n": 1}),
        "changed": ({"source": "steam", "limit": 15, "pending": False},
                    {"source": "steam", "limit": 13, "pending": False}, {}),
        "pending": ({"source": "steam", "limit": None, "pending": True}, None, {}),
        "unknown": ({"source": "none", "limit": None, "pending": False}, None, {}),
        "auto_tdp": ({"source": "panel", "limit": 15, "auto": True, "pending": False}, None, {}),
    }
    try:
        for name, (start, end, tweak) in cases.items():
            m._update_tune(a, goal, lambda g: g.clear(), tg)
            for _ in range(2):
                m._power_now = lambda appid, backend, v=start: dict(v)
                fake_session(p, a, tg, tg - 2, 60, 12)
                ses = p._sessions[a]
                if tweak:
                    ses["apu_n"], ses["apu_s"] = tweak["apu_n"], 12.0 * tweak["apu_n"]
                    ses["gpu_n"], ses["gpu_s"] = tweak["gpu_n"], 60.0 * tweak["gpu_n"]
                if end:
                    m._power_now = lambda appid, backend, v=end: dict(v)
                rec = await close(p, a)
            tune = m._tune_get(a, goal, tg)
            res[name] = {"watts": tune.get("watts"), "new": tune.get("new"), "learned": bool(rec.get("opt")),
                         "power_ev": rec["ev"]["power"]["ok"], "graphics_ev": rec["ev"]["graphics"]["ok"],
                         "kinds": kinds_of(tune)}
        # the votes follow the sessions decide counts: one without energy evidence, then one with energy evidence but
        # too few GPU readings (no kind), then a good one: the deciding two aren't both evidence, the watts stay
        m._update_tune(a, goal, lambda g: g.clear(), tg)
        m._power_now = lambda appid, backend: {"source": "steam", "limit": 15, "pending": False}
        for apu_n, gpu_n in ((1, 12), (12, 3), (12, 12)):
            fake_session(p, a, tg, tg - 2, 60, 12)
            ses = p._sessions[a]
            ses["apu_n"], ses["apu_s"], ses["gpu_n"], ses["gpu_s"] = apu_n, 12.0 * apu_n, gpu_n, 60.0 * gpu_n
            await close(p, a)
        tune = m._tune_get(a, goal, tg)
        res["misaligned"] = {"watts": tune.get("watts"), "kinds": kinds_of(tune),
                             "power": [v["power"] for v in tune.get("votes") or []]}
    finally:
        m._power_now = old
        m._update_tune(a, goal, lambda g: g.clear(), tg)
    out["votes"] = res

    # 4. Panel de Control's observation, only while valid
    a = 1999973
    await p.set_game_goal(a, "bateria")
    was = m._panel_active
    m._panel_active = lambda: True
    res = {}
    try:
        obs = {"backend": "panel", "writable": True, "current": 12, "own": True, "auto": False}
        await p.game_state(a, {"power": obs})
        res["valid"] = m._power_now(a, None)
        await p.set_game_goal(a, "calidad")
        res["goal_changed"] = m._power_now(a, None)
        await p.set_game_goal(a, "bateria")
        res["goal_back"] = m._power_now(a, None)["limit"]
        await p.record_apply(a, {"power": {"ok": True}})
        res["power_written"] = m._power_now(a, None)
        await p.game_state(a, {"power": {k: v for k, v in obs.items() if k != "auto"}})
        fake_session(p, a, 40, 37, 70, 12)
        r = await close(p, a)
        res["auto_unknown"] = r["ev"]["power"]["why"]
        await p.game_state(a, {"power": obs})
        fake_session(p, a, 40, 37, 70, 12)
        r = await close(p, a)
        res["close_order"] = {"same": r["ctx0"]["power"] == r["ctx1"]["power"], "limit": r["ctx1"]["power"]["limit"],
                              "after": m._power_now(a, None)["limit"]}
    finally:
        m._panel_active = was
    out["panel"] = res
    return out


async def measure_view(p):
    """Block U2.1, through the endpoints the Measure tab reads (get_sessions, energy_evidence): a clean install, a
    game whose graphics are read with a comparison, older and mixed history, a game without a profile, a shortcut
    without watts, a discarded session and a context change. Every answer says which game, priority and target it
    is for, so the panel can drop a late one."""
    out = {}
    if not m.SESSIONS.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("outside the test directory")

    def put(appid, rows):
        d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
        d[str(appid)] = rows
        m.SESSIONS.write_text(json.dumps(d))
        m.EVIDENCE.unlink(missing_ok=True)  # (made again from this history)

    def view(g, e):
        grp = g["group"] or {}
        return {"echo": [g["appid"], g["goal"], g["fps"], e["appid"], e["goal"], e["fps"]],
                "group": {k: grp.get(k) for k in ("n", "n_w", "n_cmp", "reached", "reach_pct", "n_hist", "fps", "w")},
                "states": grp.get("states"), "perf": [(h.get("perf") or {}).get("state") for h in g["history"] if h["kind"] == "ses"],
                "rows": [[h["kind"], h["at"], h.get("tgt"), h.get("reached"), h.get("legacy"),
                          ((h.get("ev") or {}).get("fps") or {}).get("ok"),
                          ((h.get("ev") or {}).get("power") or {}).get("why")] for h in g["history"]],
                "observed": [[c["trace"]["a"], c["trace"]["b"], c["limit"], c["w"], c["low"], c["delta_w"],
                              c["pct_w"], c["confidence"]] for c in e["observed"]],
                # every comparison points at two sessions of this history, and no two rows share an identity
                "linked": all(set(c["sids"]) <= {h.get("sid") for h in g["history"]} for c in e["observed"]),
                "unique": len({h.get("sid") for h in g["history"] if h["kind"] == "ses"})
                == sum(1 for h in g["history"] if h["kind"] == "ses")}

    async def both(a, goal, fps):
        return view(await p.get_sessions(a, goal, fps), await p.energy_evidence(a, goal, fps))

    # 1. A clean install: a game never played
    out["clean"] = await both(1999981, "equilibrado", 60)
    # 2. Graphics read and confirmed, three sessions at two limits, one plugged in for a while, one history only
    ctx = {"goal": "equilibrado", "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "plugged": False,
           "gfx": {"state": "confirmed", "print": "p1", "at_goal": True},
           "where": {"device": DEVICE, "screen": "own", "size": [1920, 1080]}, "version": "7"}

    def rec(at, w, fps, low, limit, **kw):
        c = {**ctx, "power": {"source": "steam", "limit": limit, "pending": False}}
        r = {"preset": "equilibrado", "goal": "equilibrado", "target": 60, "min": 18, "fps": fps, "low": low,
             "w": w, "fps_n": 14, "apu_n": 84, "at": at, "build": "7", "ctx0": c, "ctx1": dict(c)}
        r.update(kw)
        return r
    a = 1999982
    plugged_end = {**ctx, "power": {"source": "steam", "limit": 15, "pending": False}, "plugged": True}
    put(a, [rec("2026-12-20 18:30", 14.4, 57, 50, 15, mixed=True, goal=None, target=None, varied=["fps_limit"]),
            rec("2026-12-20 22:10", 14.8, 59, 49, 15, ctx1=plugged_end, varied=["plugged"]),
            rec("2026-12-21 17:05", 15.1, 60, 52, 15),
            rec("2026-12-21 19:40", 13.9, 59, 51, 13)])
    out["readable"] = await both(a, "equilibrado", 60)
    out["other_target"] = await both(a, "equilibrado", 40)
    # 3. Older history (before U2: no goal, no context) mixed with a newer session
    b = 1999983
    tb = m._goal_fps("bateria")  # the device's automatic target for Battery (the Ally X and the Deck differ)
    put(b, [{"preset": "bateria", "min": 20, "fps": round(tb * 0.98, 1), "low": tb - 6, "w": 11.0, "at": "2026-11-02 21:00"},
            {"preset": "bateria", "min": 15, "fps": round(tb * 0.9, 1), "low": tb - 9, "w": 11.5, "at": "2026-11-03 21:00"},
            # between 3d922b8 and U2: a target and watts, no goal, no context, no reading counts
            {"preset": "bateria", "min": 12, "fps": float(tb), "low": tb - 5, "w": 10.5, "target": tb,
             "at": "2026-11-04 21:00"}])
    out["legacy"] = await both(b, "bateria", tb)
    # 4. No profile, graphics SweetSpot can't read (recorded through the real close, power limit 15 W)
    e = IDS["Small"]
    out["no_profile"] = await both(e, "bateria", m._game_fps(e, "bateria"))
    # 5. A non-Steam shortcut without APU watts, and a session too short to be kept
    sc = IDS["Shortcut"]
    await p.set_game_goal(sc, "equilibrado")
    tg = m._game_fps(sc, "equilibrado")
    put(sc, [])
    for _ in range(2):
        fake_session(p, sc, tg, tg - 4, 70, 0, apu=False)
        await close(p, sc)
    fake_session(p, sc, tg, tg - 4, 70, 0, minutes=3, apu=False)
    out["short_kept"] = bool(await close(p, sc))
    out["shortcut"] = await both(sc, "equilibrado", tg)
    out["shortcut_target"] = tg
    # 6. The update regression notice (Codex review of #75, 1): only sessions of the same priority and target,
    # abstaining when the power limits differ; W only when both sides measured them
    def ses_(build, goal, target, fps, w, at, limit=None):
        r = {"preset": "sin_perfil", "goal": goal, "target": target, "min": 15, "fps": fps, "low": fps - 4, "w": w,
             "fps_n": 11, "apu_n": 66 if w is not None else 0, "at": at, "build": build}
        if limit is not None:
            pw = {"source": "steam", "limit": limit, "pending": False}
            r["ctx0"] = r["ctx1"] = {"goal": goal, "target": target, "power": pw, "plugged": False}
        return r

    async def reg(rows, views):
        x = 1999984
        put(x, rows)
        out_ = {}
        for v in views:
            g = await p.get_sessions(x, *v) if v else await p.get_sessions(x)
            out_["|".join(map(str, v)) or "none"] = {"regress": g["regress"],
                                                      "reached": ((g["group"] or {}).get("states") or {}).get("reached")}
        return out_
    out["regress"] = {
        "codex": await reg([ses_("1", "calidad", 60, 60.0, 15.0, "2026-12-20 18:00"),
                            ses_("2", "bateria", 40, 40.0, None, "2026-12-21 18:00")],
                           [("bateria", 40), ("calidad", 60), ()]),
        "same_target_no_watts": await reg([ses_("1", "bateria", 40, 40.0, 15.0, "2026-12-20 18:00"),
                                           ses_("2", "bateria", 40, 33.0, None, "2026-12-21 18:00")],
                                          [("bateria", 40), ("calidad", 60)]),
        "compatible": await reg([ses_("1", "bateria", 40, 40.0, 12.0, "2026-12-20 18:00", 15),
                                 ses_("2", "bateria", 40, 33.0, 12.5, "2026-12-21 18:00", 15)],
                                [("bateria", 40), ()]),
        "other_limits": await reg([ses_("1", "bateria", 40, 40.0, 15.0, "2026-12-20 18:00", 15),
                                   ses_("2", "bateria", 40, 33.0, 10.0, "2026-12-21 18:00", 10)],
                                  [("bateria", 40)]),
    }
    # Codex review of ca53001: the control (Quality 60, the same graphics, FPS limit 60 and 15 W confirmed at the
    # start and the close, 60 → 30 FPS) warns; each variant on its own abstains
    def ctl(build, fps, at, goal="calidad", target=60, fl=60, limit=15, plugged=False, gfx="g1", w=12.0, **kw):
        c = {"goal": goal, "target": target, "fps_limit": {"value": fl, "source": "confirmed"}, "plugged": plugged,
             "power": {"source": "steam", "limit": limit, "pending": False},
             "gfx": {"state": "confirmed", "print": gfx, "at_goal": True}}
        r = {"preset": "sin_perfil", "goal": goal, "target": target, "min": 15, "fps": fps, "low": fps - 4, "w": w,
             "fps_n": 11, "apu_n": 66 if w is not None else 0, "at": at, "build": build, "ctx0": c, "ctx1": dict(c)}
        for k_, v in kw.items():
            if k_.startswith("c0_"):
                r["ctx0"] = {**r["ctx0"], k_[3:]: v}
            elif k_.startswith("c1_"):
                r["ctx1"] = {**r["ctx1"], k_[3:]: v}
            elif k_.startswith("both_"):
                r["ctx0"] = {**r["ctx0"], k_[5:]: v}
                r["ctx1"] = {**r["ctx1"], k_[5:]: v}
            else:
                r[k_] = v
        return r
    A = ctl("1", 60.0, "2026-12-20 18:00")
    pw = lambda **x: {"source": "steam", "limit": 15, "pending": False, **x}  # noqa: E731
    cases = {
        "control": [A, ctl("2", 30.0, "2026-12-21 18:00")],
        "control_no_watts": [ctl("1", 60.0, "2026-12-20 18:00", w=None), ctl("2", 30.0, "2026-12-21 18:00", w=None)],
        "fps_limit_30": [A, ctl("2", 30.0, "2026-12-21 18:00", fl=30)],
        "other_graphics": [A, ctl("2", 30.0, "2026-12-21 18:00", gfx="g2")],
        "plugged": [A, ctl("2", 30.0, "2026-12-21 18:00", plugged=True)],
        "watts_varied": [A, ctl("2", 30.0, "2026-12-21 18:00", c1_power=pw(limit=8), varied=["watts"])],
        "watts_varied_back": [A, ctl("2", 30.0, "2026-12-21 18:00", varied=["watts"])],
        "power_pending": [A, ctl("2", 30.0, "2026-12-21 18:00", both_power=pw(pending=True))],
        "auto_tdp": [A, ctl("2", 30.0, "2026-12-21 18:00", both_power={"source": "panel", "limit": 15, "auto": True})],
        "auto_unknown": [A, ctl("2", 30.0, "2026-12-21 18:00", both_power={"source": "panel", "limit": 15})],
        "fps_limit_pending": [A, ctl("2", 30.0, "2026-12-21 18:00",
                                     both_fps_limit={"value": 60, "source": "pending"})],
        # per limit nothing dropped (15 W: 60 → 58; 8 W: 32 → 31), but averaging the two mixes would (50.7 → 40)
        "mixed_limits": [A, ctl("1", 60.0, "2026-12-20 19:00"), ctl("1", 32.0, "2026-12-20 20:00", limit=8),
                         ctl("2", 31.0, "2026-12-21 18:00", limit=8), ctl("2", 31.0, "2026-12-21 19:00", limit=8),
                         ctl("2", 58.0, "2026-12-21 20:00")],
        "later_build_other_view": [A, ctl("2", 30.0, "2026-12-21 18:00"),
                                   ctl("3", 40.0, "2026-12-22 18:00", goal="bateria", target=40)],
    }
    out["regress_ctx"] = {}
    for name, rows in cases.items():
        x = 1999985
        put(x, rows)
        g1, g0 = await p.get_sessions(x, "calidad", 60), await p.get_sessions(x)
        out["regress_ctx"][name] = {"view": g1["regress"], "none": g0["regress"]}
    # 7. The panel asks for one game, then another quickly: each answer names its own
    g1, g2 = await asyncio.gather(p.get_sessions(a, "equilibrado", 60), p.get_sessions(sc, "equilibrado", tg))
    out["switch"] = [[g1["appid"], len(g1["history"])], [g2["appid"], len(g2["history"])]]
    return out


def forget(a):
    """Nothing learned about a game, on any screen, resolution or charger."""
    d = m._load_tune()
    d.pop(str(a), None)
    m.TUNE_FILE.write_text(json.dumps(d))


async def block04(p, FILES):
    """Plan block 04: one proposal, shown, written and compared, on a made-up Power Control and without it."""
    a, goal, other = IDS["JSON"], "bateria", "calidad"
    f = FILES["JSON"]
    await p.set_fps_target(a, None)
    await p.clear_overrides(a, goal)
    await p.set_game_goal(a, goal)
    await p.set_tdp_pending(a, None, None)
    forget(a)
    m._set_last(a, panel_left=None, steam_player={}, steam={}, steam_pending={}, limits_for={}, native_written=None, native_asked=None)
    m.NATIVE_TDP.write_text("{}")
    tg = m._game_fps(a, goal)
    olds = m._panel_active, p._power_backend, m._screen_now, m._plugged_now
    here = {"screen": "own", "plugged": False}
    m._screen_now, m._plugged_now = lambda: here["screen"], lambda: here["plugged"]
    out = {}
    # Power Control, made up: its profile of the game
    pc = {"own": False, "current": 20, "auto": False, "fps": None}

    async def see(**k):
        return await p.game_state(a, {"power": {"backend": "panel", "writable": True, **pc, **k}})

    def said(ev):
        x = ev["proposal"][goal]["parts"]["power"]
        c = ev["config"].get("power") or {}
        return [x["value"], x["fps"], x["source"], x["blocked"], c.get("matches"), "power" in next((y["parts"] for y in ev["state"]["actions"] if y["id"] == "optimize"), [])]

    async def optimize(ev, clamp=None):
        """As the panel does with the proposal it got: asks, notes it, writes it, reads it."""
        x = ev["proposal"][goal]["parts"]["power"]
        asked = {"goal": goal, "target": tg, "w": x["value"]}
        if x["blocked"] or not await p.asked_stands(a, asked, dict(pc)):
            return False
        await p.panel_intent(a, {"watts": x["value"], "fps": x["fps"]})
        pc.update(own=True, current=clamp or x["value"], auto=x["auto"], fps=x["fps"])
        await p.panel_left(a, {"watts": pc["current"], "fps": x["fps"]})  # read back
        await p.panel_intent(a, None)
        await p.record_apply(a, {"power": {"ok": True}})
        return True
    try:
        m._panel_active, p._power_backend = (lambda: True), (lambda: None)
        base = m._load_profile(a)["presets"][goal]["tdp_w"]
        out["base"] = base
        ev = await see()
        P_ = out["panel"] = {"first": said(ev), "wrote": await optimize(ev), "after": said(await see()), "suggests": said(await see(suggest=base - 3)),
                             "suggestion": [x for x in (await see(suggest=base - 3))["state"]["lines"] if x["code"] == "suggestion"]}
        m._update_tune(a, goal, lambda g: g.update(watts=base + 2), tg)  # learned since: SweetSpot's own is changed
        ev = await see()
        P_["learned"] = said(ev)
        P_["learned_wrote"] = [await optimize(ev), said(await see())]
        pc.update(current=base + 7)  # the player moves it there
        ev = await see()
        P_["theirs"] = [said(ev), await optimize(ev), pc["current"], [x for x in ev["state"]["lines"] if x["code"] == "external"]]
        P_["theirs_asked"] = await p.asked_stands(a, {"goal": goal, "target": tg, "w": base + 2}, dict(pc))
        pc.update(own=False, current=20)  # and takes it off
        P_["off_again"] = said(await see())
        # taken in part: 25 of 30 is SweetSpot's too, and still isn't what's proposed
        wants(a, fit(30), goal)
        forget(a)
        ev = await see()
        P_["clamped"] = [await optimize(ev, clamp=fit(25)), said(await see())]
        wants(a, None, goal)
        # a limit from before it was noted
        m._set_last(a, panel_left=None)
        P_["from_before"] = said(await see())
        # Auto-TDP: everybody's, SweetSpot's, the player's
        pc.update(own=False, auto=True, fps=None)
        ev = await see()
        A_ = out["auto"] = {"first": said(ev), "wrote": await optimize(ev), "after": said(await see())}
        pc.update(current=9)  # it moves the watts by itself
        A_["moved"] = said(await see())
        pc.update(fps=tg + 20)
        ev = await see()
        A_["theirs"] = [said(ev), await optimize(ev)]
        over = {"goal": goal, "target": tg, "over": dict(pc)}  # "Lower to N FPS": the player asks to move their own
        A_["over"] = [await p.asked_stands(a, over, dict(pc)), await p.asked_stands(a, over, {**pc, "fps": 33})]
        # an order that waits, and the player sets a limit meanwhile
        pc.update(own=False, auto=False, fps=None, current=20)
        await see()
        await p.set_tdp_pending(a, "k", base)
        e = await p.tdp_pending_entry(a)
        out["waits"] = [await p.asked_stands(a, e["for"], dict(pc)), await p.asked_stands(a, e["for"], {**pc, "own": True, "current": 19}),
                        await p.asked_stands(a, e["for"], {**pc, "own": True, "current": base})]
        await p.set_tdp_pending(a, None, None)
        # decided whole, right before it's written
        N_ = out["now"] = {}
        free, theirs = dict(pc), {**pc, "own": True, "current": 19}

        async def now_(live):
            r_ = await p.tdp_pending_now(a, live)
            return [(r_["order"] or {}).get("watts"), r_.get("why"), (await p.tdp_pending_entry(a) or {}).get("watts")]
        N_["none"] = await now_(free)
        await p.set_tdp_pending(a, "k", base)
        N_["stands"] = await now_(free)
        N_["theirs"] = await now_(theirs)
        wants(a, 15, goal, other)  # two priorities that share watts and FPS: accepted for one, played at the other
        await p.set_fps_target(a, 45)
        wants(a, 15, goal, other)
        await p.set_tdp_pending(a, "k", 15)
        await p.set_game_goal(a, other)
        N_["shared"] = await now_(free)
        d_ = p._pdc_read()  # an order from before this block: noted without watts learned
        d_[str(a)]["for"]["w"] = None
        p._pdc_write(d_)
        N_["older"] = await now_(free)
        wants(a, fit(16), goal, other)
        N_["obsolete"] = await now_(free)
        await p.set_tdp_pending(a, None, None)
        await p.set_fps_target(a, None)
        await p.set_game_goal(a, goal)
        wants(a, None, goal, other)
        m._update_tune(a, goal, lambda g: g.update(watts=fit(17)), tg, m._tune_ctx(a, goal)[:2] + [True])
        m._update_tune(a, goal, lambda g: g.update(watts=10), tg, m._tune_ctx(a, goal)[:2] + [False])
        d_ = m._load_tune()  # (learned at once: which second each was written in decides nothing)
        d_[str(a)] = {k: {**v, "at": 1} for k, v in d_[str(a)].items()}
        m.TUNE_FILE.write_text(json.dumps(d_))
        await p.set_tdp_pending(a, "k", 10)
        ask = {"goal": goal, "target": tg, "w": 10}
        for name, plug in (("read", False), ("unread", None), ("read_again", False), ("plugged", True)):
            here["plugged"] = plug
            N_[name] = [await now_(free), await p.asked_stands(a, ask, free)]
        here["plugged"] = False
        await p.set_tdp_pending(a, None, None)
        forget(a)
        # the ordinary second time: something of SweetSpot's there and seen, another order waits, and it's written at the launch
        F_ = out["launch"] = {}
        await p.panel_left(a, {"watts": 12, "fps": None})
        pc.update(own=True, current=12)
        await see()
        wants(a, fit(22), goal)
        await p.set_tdp_pending(a, "k", fit(22))
        F_["before"] = await now_(dict(pc))
        await p.panel_intent(a, {"watts": fit(22), "fps": None})  # refused once
        await p.panel_intent(a, None)
        F_["refused"] = await now_(dict(pc))
        await p.panel_intent(a, {"watts": fit(22), "fps": None})
        pc.update(current=fit(22))
        F_["writing"] = await now_(dict(pc))  # written, and not read back yet: it isn't ended by its own value
        await p.panel_left(a, {"watts": fit(22), "fps": None})
        await p.panel_intent(a, None)
        F_["written"] = await now_(dict(pc))
        F_["list"] = said(await p._eval_safe(a))[3]
        F_["done"] = await p.tdp_pending_done(a, await p.tdp_pending_entry(a))
        F_["list_after"] = said(await p._eval_safe(a))[3]
        F_["seen"] = said(await see())
        # "Lower to N FPS" on the player's own Auto-TDP with the game closed: it's that one before, while and after it's written
        await p.set_tdp_pending(a, None, None)
        m._set_last(a, panel_left=None)
        pc.update(own=True, current=17, auto=True, fps=tg + 20)
        await see()
        await p.set_tdp_pending(a, "k", 17, tg, {"goal": goal, "target": tg, "over": dict(pc)})
        F_["over"] = [(await now_(dict(pc)))[:2]]
        await p.set_fps_target(a, tg)  # (one the player set: the game's, whatever the priority)
        await p.set_game_goal(a, other)
        F_["over_goal"] = (await now_(dict(pc)))[:2]
        await p.set_game_goal(a, goal)
        await p.set_fps_target(a, None)
        pc.update(fps=tg)
        F_["over"].append((await now_(dict(pc)))[:2])
        F_["over"].append((await now_({**pc, "fps": 33}))[:2])  # moved again by the player: theirs
        await p.set_tdp_pending(a, None, None)
        pc.update(auto=False, fps=None, current=22)
        # Power Control turned on with only a look at Steam's limit kept
        m._set_last(a, obs={"power": {"backend": "steamos-manager", "writable": True, "own": True, "current": 15}}, panel_left=None)
        F_["other_look"] = said(await p._eval_safe(a))[3]
        wants(a, None, goal)
        pc.update(own=False, current=20)
        await see()
        # noted on top of what was left before; once it's read back, only that
        await p.panel_left(a, {"watts": 15, "fps": None})
        by = lambda **k: (m._panel_limit(a, {"own": True, "current": 15, "auto": False, "fps": None, **k}) or {}).get("by")  # noqa: E731
        N_["left"] = [by(), by(current=22), by(current=16, auto=True), by(auto=True, fps=40), by(current=None), by(current=None, auto=True)]
        await p.panel_intent(a, {"watts": fit(22), "fps": None})
        N_["left"] += [by(current=22), by()]  # only an intention: no right over a 22 there
        await p.panel_intent(a, None)
        await p.panel_left(a, {"watts": 9, "fps": 40})
        N_["left_auto"] = [by(current=c_, auto=True, fps=f_) for c_, f_ in ((9, 40), (14, 40), (9, 60), (9, None), (9, 0), (9, True))] + [by(current=9)]
        m._set_last(a, panel_left={"watts": 9, "fps": 0})
        N_["left_auto"] += [by(current=9, auto=True, fps=0), by(current=9)]
        m._set_last(a, panel_left=None)
        # somebody else's 22 with an order for 22 waiting: only while it's being written is it that order
        await p.set_tdp_pending(a, "k", fit(22))
        await p.panel_intent(a, {"watts": fit(22), "fps": None})
        p._panel_intents[a]["at"] -= 61
        N_["old_intent"] = (await now_({**pc, "own": True, "current": fit(22)}))[1]
        await p.panel_intent(a, None)
        N_["more"] = [x for x in (await see(suggest=base + 5))["state"]["lines"] if x["code"] == "suggestion"]
        pc.update(own=True, current=19)  # the player's, and nobody has looked since it was closed
        await see()
        m._obs_stale(a)
        N_["closed"] = said((await p.game_status(a)) and await p._eval_safe(a))
        pc.update(own=False, current=20)
        await see()
        # never looked at: nobody says it differs
        m._obs_stale(a)
        out["unseen"] = said(await p.game_state(a, {"power": {"backend": "panel", "writable": True}}))
        # without Power Control: Steam's own slider is the player's
        m._panel_active, p._power_backend = (lambda: False), (lambda: "steamos-manager")
        S_ = out["steam"] = {"first": said((await p.game_state(a, {})))}
        m.NATIVE_TDP.write_text(json.dumps({str(a): base}))
        m._set_last(a, steam={"watts": base})
        S_["ours"] = said((await p.game_state(a, {})))
        m._set_last(a, steam={"watts": base + 6}, steam_player={"watts": True})
        ev = await p.game_state(a, {})
        S_["theirs"] = [said(ev), await p.asked_stands(a, {"goal": goal, "target": tg, "w": base}), [x["reason"] for x in ev["state"]["lines"] if x["code"] == "external"]]
        m._set_last(a, steam={"watts": 0}, steam_player={"watts": True})
        S_["switched_off"] = said((await p.game_state(a, {})))
        m._set_last(a, steam={}, steam_player={})
        m.NATIVE_TDP.write_text("{}")
        # moved where SweetSpot had no watts of its own: in a game it never wrote to, in one with only its FPS limit, or from before
        clean_ = dict(steam={}, steam_player={}, steam_pending={}, player_watts=None, steam_was=None, fps_cap=None, limits_for={})
        real_ok, p._native_ok = p._native_ok, lambda: True
        ask = {"goal": goal, "target": tg, "w": base}
        k0, file_was = next(c["key"] for c in m._load_profile(a)["presets"][goal]["files"]), f.read_bytes()
        try:
            for name, st_, d_ in (("never", {}, {"own": True}), ("only_fps", {"fps": tg}, {}), ("everybodys", {}, {"own": False})):
                m._set_last(a, **{**clean_, "steam": st_})
                await p.steam_written(a, json.dumps({"watts": 9, "player": True, **d_}))
                ev = await p.game_state(a, {})
                S_[name] = [said(ev)[2:4], await p.set_native_tdp(a, base, ask)]
                S_[name + "_said"] = [[x["reason"], x.get("would")] for x in ev["state"]["lines"] if x["code"] == "external"]
                await p.set_native_tdp(a, None)
                await p.steam_written(a, json.dumps({"watts": 0, "player": True, **d_}))
                S_[name].append(said(await p.game_state(a, {}))[3])
            for name, there, more in (("before", {"own": True, "watts": 9}, {}), ("before_shared", {"own": False, "watts": 9}, {}),
                                      ("back_with_ours", {"own": True, "watts": 9}, {"steam_was": 9}), ("confirmed_ours", {"own": True, "watts": 9}, {"steam": {"watts": 9}}),
                                      ("from_main", {"own": True, "watts": 15}, {"steam": {"fps": tg}}), ("taken_off", {"own": True, "watts": 9}, {"steam": {"watts": 0, "fps": tg}}),
                                      ("trial", {"own": True, "watts": 9}, {}), ("while_away", {"own": True, "watts": 9}, {"steam": {"watts": 20, "fps": tg}}), ("nothing", {"own": True, "watts": 0}, {})):
                m._set_last(a, **{**clean_, **more})
                await p.set_native_tdp(a, base, ask)
                p._trial_on = (lambda x: True) if name == "trial" else type(p)._trial_on.__get__(p)
                pend_ = dict(m._get_last(a)["steam_pending"])
                S_[name] = [await p.steam_perf_check(a, json.dumps({**pend_, "there": there})), said(await p.game_state(a, {}))[3], m._native_get().get(str(a))]
                m.NATIVE_TDP.write_text("{}")
            # an order that an older version left with no watts noted, and the player's found there
            m._set_last(a, **clean_)
            await p.set_native_tdp(a, base, ask)
            m._set_last(a, limits_for={"watts": {"goal": goal, "target": tg, "w": None}})
            pend_ = dict(m._get_last(a)["steam_pending"])
            S_["old_order"] = [await p.steam_perf_check(a, json.dumps({**pend_, "there": {"own": True, "watts": 9}})), m._native_get().get(str(a))]
            m.NATIVE_TDP.write_text("{}")
            # power and FPS in one order, over a limit that isn't known to be SweetSpot's: the FPS limit goes on, and the graphics too
            m._set_last(a, **clean_)
            f.write_bytes(json.dumps({**json.loads(f.read_bytes()), k0: "Medium"}).encode())
            await p.set_fps_cap(a, tg)
            await p.set_native_tdp(a, base, ask)
            pend_, there = dict(m._get_last(a)["steam_pending"]), {"there": {"own": True, "watts": 20}}
            S_["mixed"] = [sorted(k for k in pend_ if k in ("watts", "fps")), await p.steam_perf_check(a, json.dumps({**pend_, **there}))]
            left_ = dict(m._get_last(a)["steam_pending"])
            S_["mixed"] += [sorted(k for k in left_ if k in ("watts", "fps")), await p.steam_perf_check(a, json.dumps({**left_, **there}))]
            await p.steam_written(a, json.dumps({"fps": tg, "req": left_["req"]}))
            ev = await p.game_state(a, {})
            S_["mixed"] += [said(ev)[3], ev["config"]["fps_limit"]["applied"], next((x["parts"] for x in ev["state"]["actions"] if x["id"] == "optimize"), [])]
            m.NATIVE_TDP.write_text("{}")
            # the game's own profile turned off: it has no limit of its own any more; nor does everybody's slider make one
            m._set_last(a, **clean_)
            await p.steam_written(a, json.dumps({"watts": 9, "player": True, "own": True}))
            await p.steam_written(a, json.dumps({"player": True, "off": True, "own": False, "profile": True}))
            S_["profile_off"] = [said(await p.game_state(a, {}))[3]]
            m._set_last(a, **{**clean_, "steam": {"fps": tg}})
            await p.steam_written(a, json.dumps({"watts": 15, "player": True, "own": False}))
            S_["profile_off"].append(said(await p.game_state(a, {}))[3])
            m._set_last(a, **{**clean_, "steam": {"watts": 12}})
            await p.steam_written(a, json.dumps({"player": True, "off": True, "own": False, "profile": True}))
            S_["was_ours"] = m._get_last(a).get("steam_was")
            m._set_last(a, **{**clean_, "steam": {"watts": 9, "fps": tg}, "steam_player": {"watts": True}, "fps_cap": tg})
            m.NATIVE_TDP.write_text(json.dumps({str(a): base}))  # SweetSpot's, moved by the player, and then the whole profile off
            await p.steam_written(a, json.dumps({"player": True, "off": True, "own": False, "profile": True}))
            await p.steam_written(a, json.dumps({"watts": 15, "player": True, "own": False}))
            ev = await p.game_state(a, {})
            S_["was"] = m._get_last(a).get("steam_was")
            S_["all_off"] = [said(ev), m._get_last(a).get("fps_cap"), await p.set_native_tdp(a, base, ask), m._get_last(a)["steam_pending"].get("enable")]
            for name, be in (("off_helper", lambda: "helper"), ("off_steam", lambda: "steamos-manager")):
                p._power_backend = be
                m.NATIVE_TDP.write_text(json.dumps({str(a): base}))
                m._set_last(a, **{**clean_, "steam": {"fps": tg}, "fps_cap": tg, "limits_for": {"watts": {"w": base}, "fps": {}}})
                await p.steam_written(a, json.dumps({"player": True, "off": True, "own": False, "profile": True}))
                S_[name] = [m._native_get().get(str(a)), m._get_last(a).get("fps_cap"), sorted(m._get_last(a)["limits_for"])]
            m.NATIVE_TDP.write_text("{}")
            m._set_last(a, **{**clean_, "steam": {"watts": 9}, "steam_player": {"watts": True}})
            await p.set_fps_cap(a, tg)  # an FPS limit doesn't take the player's watts away
            S_["fps_after"] = {k: v for k, v in m._get_last(a)["steam_pending"].items() if k in ("watts", "fps")}
        finally:
            p._native_ok = real_ok
            m._set_last(a, **clean_)
            m.NATIVE_TDP.write_text("{}")
            f.write_bytes(file_was)
        # what's shown for a goal is what's written for it, graphics too
        k1 = next(c["key"] for c in m._load_profile(a)["presets"][goal]["files"])
        g = await p.get_game(a)
        same = {x: [g["eval"]["proposal"][x]["parts"]["graphics"]["value"] == g["proposals"].get(x), g["eval"]["proposal"][x]["parts"]["fps_limit"]["value"] == m._game_fps(a, x)]
                for x in (goal, other)}
        wrote = await p.apply_graphics(a, goal, g["proposals"][goal])
        rows = {c["key"]: c["value"] for c in g["profile"]["presets"][goal]["files"]}
        got = json.loads(f.read_bytes())
        ev = (await p.get_game(a))["eval"]
        out["graphics"] = [same, wrote["ok"], all(str(got.get(k)) == str(v) for k, v in rows.items()), ev["config"]["graphics"]["matches"], ev["proposal"][goal]["id"] == g["eval"]["proposal"][goal]["id"]]
        # its identity: another place, another value
        ids = [ev["proposal"][goal]["id"]]
        for k, v in (("screen", "external"), ("plugged", True)):
            was, here[k] = here[k], v
            ids.append((await p.get_game(a))["eval"]["proposal"][goal]["id"])
            here[k] = was
        ids.append((await p.get_game(a))["eval"]["proposal"][goal]["id"])
        out["ids"] = [len(set(ids[:3])), ids[3] == ids[0]]
        # One look for all of it: readings that say one thing and another by turns never make up a third place
        L = out["look"] = {}
        m._update_tune(a, goal, lambda g: g.update(watts=13, gfx={k1: "Ultra"}), tg, ["own", [1920, 1080], False])
        m._update_tune(a, goal, lambda g: g.update(watts=fit(17), gfx={k1: "Low"}), tg, ["external", [1920, 1080], True])
        turn, seen = [0], set()

        def flip(k, values):
            def f_(*x):
                turn[0] += 1
                return values[(turn[0] // 2) % 2]
            return f_
        m._screen_now, m._plugged_now = flip("screen", ("own", "external")), flip("plugged", (False, True))
        for _ in range(12):
            x = m._game_eval(a, "steamos-manager", False)["proposal"][goal]
            seen.add((x["ctx"][2], x["ctx"][4], x["parts"]["power"]["value"]))
            turn[0] += 1
        L["places"] = sorted(map(list, seen))
        # Graphics in the queue, with every two failed readings there can be, together or apart
        real, notes, note_was, wait_was = {"screen": "own", "plugged": False}, [], p._notice, m.CONTEXT_WAIT

        async def noted(x, d):
            notes.append(d["kind"])
        p._notice, m.CONTEXT_WAIT = noted, 0
        start = json.dumps({**json.loads(f.read_bytes()), k1: "Medium"}).encode()

        async def close_with(bad, what="plugged", then=None):
            n = [0]

            def read(k):
                def r_(*x):
                    if k != what:
                        return real[k]
                    n[0] += 1
                    return None if n[0] in bad else then if then is not None and n[0] > max(bad, default=0) else real[k]
                return r_
            m._screen_now, m._plugged_now = read("screen"), read("plugged")
            try:
                await p._apply_queued(a, goal)
            finally:
                m._screen_now, m._plugged_now = lambda: real["screen"], lambda: real["plugged"]
            return n[0]

        async def queue():
            f.write_bytes(start)
            m._set_last(a, gfx_waits=None)
            p._sessions = {a: {"fps": []}}
            assert await p.queue_graphics(a, goal) is True
            p._sessions = {}
            notes.clear()
        m._screen_now, m._plugged_now = lambda: real["screen"], lambda: real["plugged"]
        await queue()
        reads = await close_with(())
        lost, kept, wrong = [], 0, []
        for what in ("plugged", "screen"):
            for i in range(1, reads + 3):
                for j in range(i, reads + 6):
                    await queue()
                    await close_with((i, j), what)
                    left = (json.loads(f.read_bytes())[k1], m._get_last(a).get("gfx_pending"))
                    if left == ("Medium", goal):
                        kept += 1
                        await close_with(())
                        left = (json.loads(f.read_bytes())[k1], m._get_last(a).get("gfx_pending"))
                    if left != ("Ultra", None) or notes != ["gfx_applied"]:
                        lost.append([what, i, j, *left, list(notes)])
        L["queue"] = [reads > 2, kept > 0, lost]
        # and a real change is one, at any point: never written for elsewhere
        for i in range(0, reads + 1):
            await queue()
            await close_with((i,) if i else (), "plugged", then=True)
            if json.loads(f.read_bytes())[k1] not in ("Medium", "Ultra") or m._get_last(a).get("gfx_pending") and i > reads:
                wrong.append(i)
        L["changed"] = wrong
        p._notice, m.CONTEXT_WAIT = note_was, wait_was
    finally:
        m._panel_active, p._power_backend, m._screen_now, m._plugged_now = olds
        p._sessions = {}
        await p.queue_graphics(a, None)
        forget(a)
        m._set_last(a, panel_left=None, steam={}, steam_player={}, gfx_waits=None)
        m.NATIVE_TDP.write_text("{}")
    return out


async def block03(p, FILES):
    """Plan block 03: what a verification is tied to, with sessions closed by the backend, on made-up files."""
    a, goal = IDS["JSON"], "bateria"
    f = FILES["JSON"]
    await p.set_fps_target(a, None)
    await p.clear_overrides(a, goal)
    await p.set_game_goal(a, goal)
    await p.apply_graphics(a, goal)
    tg = m._game_fps(a, goal)
    await p.set_fps_cap(a, tg)
    await steam_answer(p, a, {"fps": tg})
    olds = m._power_now, m._battery, m._buildid, m.device.detect, m._screen_now, m._size_set
    now = {"limit": 15, "source": "steam", "build": "1", "plug": False, "device": None, "screen": "own", "size": [1920, 1080]}
    m._power_now = lambda appid, backend: {"source": now["source"], "limit": now["limit"], "pending": False}
    m._battery = lambda: {**olds[1](), "status": {True: "Charging", False: "Discharging", None: "Unknown"}[now["plug"]]}
    real_plugged = m.sensors.plugged
    m.sensors.plugged = lambda s, root=None: None if s == "Unknown" else real_plugged(s, root)  # (nor does its charger say)
    m._buildid = lambda appid: now["build"]
    m.device.detect = lambda *x: {**olds[3](*x), **({"id": now["device"]} if now["device"] else {})}
    m._screen_now = lambda: now["screen"]
    m._size_set = lambda *x, **k: now["size"]
    count, real_time = [0], time.strftime

    def clock(fmt, *x):  # each session at a minute of its own, as sessions that last five are
        return f"2026-12-22 {8 + count[0] // 60:02d}:{count[0] % 60:02d}" if fmt == "%Y-%m-%d %H:%M" else real_time(fmt, *x)
    time.strftime = clock

    def wipe():
        d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
        d[str(a)] = []
        m.SESSIONS.write_text(json.dumps(d))
        m.EVIDENCE.unlink(missing_ok=True)
        forget(a)

    async def play(n=1, fps=1.0, change=None, gpu=95):
        for _ in range(n):
            count[0] += 1
            t_ = m._game_fps(a, m._game_goal(a))
            fake_session(p, a, round(t_ * fps, 1), round(t_ * fps * 0.96, 1), gpu, 14 - count[0] * 0.1, plugged=now["plug"])
            if change:
                change()
            rec = await close(p, a)
        return rec

    async def says():
        return (await p.game_status(a))["eval"]["perf"]["verdict"]
    out = {}
    try:
        wipe()
        await play()
        out["one"] = await says()
        await play()
        out["two"] = await says()
        each = out["each"] = {}
        for k, v in (("limit", 17), ("source", "helper"), ("build", "2"), ("build", None), ("device", "another"), ("screen", "external"),
                     ("screen", None), ("size", [1280, 720]), ("size", None)):
            was, now[k] = now[k], v
            each[f"{k}={v}"] = [await says()]
            now[k] = was
            each[f"{k}={v}"].append(await says())
        raw = f.read_bytes()
        cfg = json.loads(raw)
        k_ = next(k for k in cfg if k.endswith("Quality"))
        f.write_text(json.dumps({**cfg, k_: "Ultra" if cfg[k_] != "Ultra" else "Low"}))
        each["graphics"] = [await says()]
        f.write_bytes(raw)
        each["graphics"].append(await says())
        await p.set_fps_target(a, tg + 6)
        each["fps"] = [await says()]
        await p.set_fps_target(a, None)
        each["fps"].append(await says())
        await p.set_game_goal(a, "calidad")
        each["goal"] = [await says()]
        await p.set_game_goal(a, goal)
        each["goal"].append(await says())
        # the charger, and docking half way
        now["plug"] = True
        out["plugged"] = [await says()]
        await play()
        out["plugged"].append(await says())
        now["plug"] = False
        out["plugged"].append(await says())
        rec = await play(fps=0.7, change=lambda: (p._note_ctx(a, screen="own"), p._note_ctx(a, screen="external")))
        out["docked"] = [rec.get("varied"), rec["perf"]["state"], rec["ev"]["fps"]["ok"], rec["ev"]["graphics"]["why"], await says()]
        # thirty sessions at another priority push these out of the history: the proof stays
        d = json.loads(m.SESSIONS.read_text())
        d[str(a)] = [{"goal": "calidad", "target": 60, "min": 12, "fps": 60, "at": f"2026-12-22 10:{n:02d}"} for n in range(30)]
        m.SESSIONS.write_text(json.dumps(d))
        out["pushed_out"] = await says()
        # the file: made from the history the first time and the same if made twice; damaged; cut while written; a newer one's
        wipe()
        await play(2)
        one = json.loads(m.EVIDENCE.read_text())
        m.EVIDENCE.unlink()
        F = out["file"] = {"missing": [await says(), m.EVIDENCE.exists()]}
        F["same"] = m.proofs.rebuild(m._sessions_all()).get(str(a)) == one[str(a)]
        m.EVIDENCE.write_text('{"_v": 1, "7": {"cut')
        F["damaged"] = [await says()]
        await play()
        aside = list(m.EVIDENCE.parent.glob("evidence.json.damaged-*"))
        F["damaged"] += [await says(), [x.read_text() for x in aside], next(iter(json.loads(m.EVIDENCE.read_text())[str(a)].values()))["n"]]
        for x in aside:
            x.unlink()
        newer = json.dumps({"_v": 99, "x": 1})
        m.EVIDENCE.write_text(newer)
        await play()
        F["newer"] = [m.EVIDENCE.read_text() == newer, await says()]
        m.EVIDENCE.unlink()
        await play()
        for name, path in (("evidence", m.EVIDENCE), ("sessions", m.SESSIONS)):
            keep, n, real = path.read_bytes(), len(m._sessions_all()[str(a)]), os.replace

            def cut(src, dst, *x, **k):
                if Path(dst) == path:
                    raise OSError(5, "made up")
                return real(src, dst, *x, **k)
            os.replace = cut
            try:
                await play()
            finally:
                os.replace = real
            F["cut_" + name] = [path.read_bytes() == keep, len(m._sessions_all()[str(a)]) - n, await says()]
        text = m.SESSIONS.read_text()
        m.SESSIONS.write_text(text[:-20])
        await play()
        aside = list(m.SESSIONS.parent.glob("sessions.json.damaged-*"))
        F["history"] = [[x.read_text() == text[:-20] for x in aside], len(m._sessions_all()[str(a)]), await says()]
        for x in aside:
            x.unlink()
        # from before block 03: history, not proof; nothing of the player's is touched
        d = json.loads(text)
        for r in d[str(a)]:
            for c in ("ctx0", "ctx1"):
                (r.get(c) or {}).pop("where", None)
        m.SESSIONS.write_text(json.dumps(d))
        m.EVIDENCE.unlink(missing_ok=True)
        await p.set_override(a, goal, k_, "Ultra")
        mine = m._load_overrides(a)
        out["before"] = [await says(), len(m._sessions_all()[str(a)]) == len(d[str(a)])]
        await play()
        out["before"] += [len(m._sessions_all()[str(a)]) - len(d[str(a)]), m._load_overrides(a) == mine]
        await p.clear_overrides(a, goal)
        # no power limit of its own: the watts in force as it was last played this way, history or not, docked or not
        wipe()
        now["limit"], real_power = None, p._power_read
        try:
            p._power_read = lambda: {"current": now["watts"]}
            now["watts"] = 15
            await play(2)
            U = out["free"] = [await says()]
            now.update(watts=25, screen="external")
            await play()
            U.append(await says())
            now.update(watts=15, screen="own")
            U.append(await says())
            d = json.loads(m.SESSIONS.read_text())
            d[str(a)] = [{"goal": "calidad", "target": 60, "min": 12, "fps": 60, "at": f"2026-12-22 10:{n:02d}"} for n in range(30)]
            m.SESSIONS.write_text(json.dumps(d))
            U.append(await says())
            now["watts"] = 9
            await play()
            U.append(await says())
            # its own limit, and then none: another way of playing, whatever is in force; and a device where nothing sets one
            wipe()
            now["limit"] = 15
            await play(2)
            U.append(await says())
            now["limit"] = None
            U.append(await says())
            wipe()
            now["source"] = "none"
            await play(2)
            U.append(await says())
            now["source"] = "steam"
        finally:
            p._power_read = real_power
            now.update(limit=15)
        # A-B-A: each screen, charger and resolution learns its own; elsewhere it's an estimate, without the margin spent there
        A = [["own", [1920, 1080], False], ["external", [1920, 1080], False], ["own", [1920, 1080], True], ["own", [1280, 720], False]]

        def there(c):
            now.update(screen=c[0], size=c[1], plug=c[2])

        def tune(c, *k):
            t_ = m._tune_get(a, goal, tg, c)
            return [t_.get(x) for x in k]
        wipe()
        there(A[0])
        await play(2, gpu=60)
        C = out["contexts"] = {"own": tune(A[0], "watts", "new", "inherited"), "others": [tune(c, "watts", "new", "inherited", "votes") for c in A[1:]]}
        now["limit"] = C["own"][0]
        await play(gpu=60)  # applied, and it holds: no longer new
        m._update_tune(a, goal, lambda g: g.update(floor=11, cpu_limited={"label": "x"}, no_raise=["k"], settled=True), tg, A[0])
        C["marks"] = [tune(c, "floor", "cpu_limited", "no_raise", "settled") for c in A[1:]]
        now["limit"] = 15
        for c in A[1:]:
            there(c)
            C.setdefault("verdict", []).append(await says())
            await play(2, fps=0.8)
        C["after"] = [tune(c, "watts", "gfx", "inherited") for c in A]
        there(A[0])
        C["back"] = tune(A[0], "watts", "inherited", "floor")
        C["shown"] = [m._load_profile(a)["presets"][goal].get(k) for k in ("tdp_w", "tdp_estimate")]
        forget(a)
        m._update_tune(a, goal, lambda g: g.update(watts=fit(17)), tg, A[0])
        there(A[1])
        C["line"] = [x for x in (await p.game_status(a))["eval"]["state"]["lines"] if x["code"] == "estimate"]
        await play(2)
        ev_ = (await p.game_status(a))["eval"]
        C["proven"] = [ev_["perf"]["verdict"], [x for x in ev_["state"]["lines"] if x["code"] == "estimate"], tune(A[1], "watts")]
        # the first session of a new game teaches nothing yet: that screen still gets what's learned later on the other
        wipe()
        there(A[1])
        await play(gpu=80)
        there(A[0])
        await play(2, fps=0.8)
        C["first"] = [*[x is not None for x in tune(A[0], "gfx", "inherited")], *tune(A[1], "inherited"), tune(A[1], "gfx") == tune(A[0], "gfx"),
                      len(tune(A[1], "votes")[0] or [])]
        there(A[1])
        was_ = f.read_bytes()
        assert (await p.apply_graphics(a, goal))["ok"]  # (only what's recommended, played, teaches)
        await play(gpu=80)
        f.write_bytes(was_)
        C["first"].append(len(tune(A[1], "votes")[0] or []))
        # half way through a session: nobody's lesson
        wipe()
        there(A[0])
        for k, v in (("screen", "external"), ("plug", True), ("size", [1280, 720]), ("size", None)):
            await play(gpu=60, change=lambda: now.update({k: v}))
            there(A[0])
        C["half_way"] = m._load_tune().get(str(a))
        # the battery isn't read: at the start, at the close, for a moment while playing; and then it is again
        wipe()
        there(A[0])
        B = out["battery"] = {}
        await play(2)
        B["before"] = await says()
        there([*A[0][:2], None])
        B["now_unknown"] = [await says(), tune([*A[0][:2], None], "inherited"), m._tune_key("bateria", 40, [*A[0][:2], None])]

        def blink():
            now["plug"] = None
            p._sample_power({a})
            now["plug"] = False
            p._sample_power({a})
        for name, start, change in (("start", None, lambda: now.update(plug=False)), ("close", False, lambda: now.update(plug=None)),
                                    ("moment", False, blink), ("all", None, None)):
            before_ = m.TUNE_FILE.read_text() if m.TUNE_FILE.exists() else ""
            there([*A[0][:2], start])
            rec = await play(fps=0.8, change=change)
            there(A[0])
            B[name] = [rec["perf"]["state"], rec["ev"]["fps"]["ok"], rec["ev"]["power"]["why"], m.evidence.same_config(rec),
                       (m.TUNE_FILE.read_text() if m.TUNE_FILE.exists() else "") == before_, await says()]
        await play()
        B["again"] = await says()
        # the game is updated under it, or its version is lost
        V = out["version"] = {}
        for name, seq in (("updated", ("1", "2")), ("lost", ("1", None)), ("updated_before_ctx", ("0", "1"))):
            wipe()
            now["build"] = "1"
            await play(2, gpu=80)
            n_ = len(m._tune_get(a, goal, tg).get("votes") or [])
            now["build"] = seq[0] if name != "updated_before_ctx" else "1"

            def change():
                if name == "updated_before_ctx":
                    p._sessions[a].update(build="0", version="0")
                else:
                    now["build"] = seq[1]
            rec = await play(fps=0.8, change=change)
            V[name] = [rec["fps"] is not None, rec["build"], m.evidence.version(rec), rec["perf"]["state"], rec["perf"]["reasons"],
                       len(m._tune_get(a, goal, tg, A[0]).get("votes") or []) == n_, len(m._sessions_all()[str(a)])]
            now["build"] = "1"
            V[name].append(await says())
            now["build"] = "2"
            V[name].append(await says())
        now["build"] = "1"
        # a resolution nobody can read: measured, grouped, estimated; never proof nor margin
        wipe()
        there(["own", None, False])
        U = out["unknown"] = {}
        for _ in range(3):
            await play(gpu=60)
        ev = (await p.game_status(a))["eval"]
        U["good"] = [ev["perf"]["verdict"], ev["perf"]["evidence"], ev["perf"]["proof"], ev["perf"]["sessions"],
                     [x.get("why") for x in ev["state"]["lines"] if x["code"] == "not_checked"], *tune(["own", None, False], "watts", "new")]
        g_ = (await p.get_sessions(a, goal, tg))["group"]
        U["measure"] = [g_["n"], g_["perf"]["state"], g_["perf"].get("resolution", "known"), g_["reached"]]
        now["size"] = [1920, 1080]  # it becomes known
        U["known"] = [await says()]
        for _ in range(2):
            await play()
            U["known"].append(await says())
        now["size"] = None
        await play(2, fps=0.8)
        U["bad"] = [x is not None for x in tune(["own", None, False], "watts", "gfx")]  # it doesn't hold: no margin to spend
        # accepted here, written there: only what's still today's proposal
        wipe()
        there(A[0])
        now["limit"] = 15
        D = out["accepted"] = {}
        old_note, real_snap, raw = p._notice, m._snapshot, f.read_bytes()
        k1 = next(c["key"] for c in m._load_profile(a)["presets"][goal]["files"])
        start = json.dumps({**json.loads(raw), k1: "Medium"}).encode()
        m._update_tune(a, goal, lambda g: g.update(watts=13, gfx={k1: "Ultra"}), tg, A[0])
        m._update_tune(a, goal, lambda g: g.update(watts=fit(17), gfx={k1: "Low"}), tg, A[1])

        async def quiet(*x):
            pass
        p._notice = quiet
        try:
            for name, path in (("dock", [A[1]]), ("there_and_back", [A[1], A[0]]), ("same", [])):
                there(A[0])
                f.write_bytes(start)
                p._sessions = {a: {"fps": []}}
                await p.queue_graphics(a, goal)
                asked = {"goal": goal, "target": tg, "w": 13}
                await p.set_tdp_pending(a, "k", 13, None, asked)
                p._sessions = {}
                for c in path:
                    there(c)
                D[name] = [await p.asked_stands(a, asked), str(a) in await p.get_tdp_pending()]
                await p._apply_queued(a, goal)
                D[name].append(json.loads(f.read_bytes())[k1])
            there(A[0])  # docked while the copy is made, at the last moment
            f.write_bytes(start)

            def snap(*x):
                m._snapshot = real_snap
                there(A[1])
                return real_snap(*x)
            m._snapshot = snap
            D["last_moment"] = [(await p.apply_graphics(a, goal)).get("code"), f.read_bytes() == start]
            # docking by itself writes nothing; and the player's own value stands on every screen
            there(A[0])
            await p.set_override(a, goal, k1, "High")
            shown = []
            for c in A:
                there(c)
                await p.get_game(a)
                shown.append(next(x["value"] for x in m._load_profile(a)["presets"][goal]["files"] if x["key"] == k1))
            D["own_value"] = [shown, f.read_bytes() == start]
        finally:
            p._notice, m._snapshot = old_note, real_snap
            await p.set_tdp_pending(a, None, None)
            await p.clear_overrides(a, goal)
            there(A[0])
            f.write_bytes(raw)
        # a shortcut's program not known before isn't an update; a real one is
        kept_ = []
        for b_ in ("1", "2"):
            wipe()
            m._update_tune(a, goal, lambda g: g.update(floor=11, **({"build": "1"} if b_ == "2" else {})), tg)
            now["build"] = b_
            await play()
            kept_.append(m._tune_get(a, goal, tg).get("floor"))
        now["build"] = "1"
        out["first_version"] = kept_
        # a shortcut's data brought back into a damaged file, and into a newer one's
        box = m.EVIDENCE.parent / "box03"
        def bring(text, name):
            (box / "shared").mkdir(parents=True, exist_ok=True)
            (box / "shared" / name).write_text("[1]")
            path = m.EVIDENCE.parent / name
            path.write_text(text)
            m.custody.bring_back(7, box, {}, [path], box / "none")
            aside = list(path.parent.glob(name + ".damaged-*"))
            r = [path.read_text(), [x.read_text() for x in aside]]
            for x in aside:
                x.unlink()
            path.unlink()
            return r
        out["custody"] = [bring('{"8": [', "made_up.json"), bring('{"_v": 99, "7": 5}', "made_up.json")]
        shutil.rmtree(box)
        # what the file says of the player: nothing but fingerprints
        out["private"] = [x for x in (str(m.HOME), str(m.STEAM), "Users", "steamuser", ".json") if x in json.dumps(one)]
        # another console's: brought over with the settings, it isn't this one's
        wipe()
        now["limit"] = 20
        m._update_tune(a, goal, lambda g: g.update(watts=9, place=["another", "own", None], votes=[1]), tg, ["own", [1920, 1080], False])
        out["brought"] = m._tune_get(a, goal, tg).get("watts")
        await play()
        t_ = m._tune_get(a, goal, tg)
        out["brought"] = [out["brought"], t_.get("watts"), (t_.get("place") or [None])[0] == m.device.detect()["id"]]
        # the size its settings ask for
        m._size_set = REAL_SIZE
        u, fu = IDS["Unreal"], FILES["Unreal"]
        raw = fu.read_text()
        out["size"] = [m._size_set(a), m._size_set(u)]
        fu.write_text(raw.replace("[/Script/Engine.GameUserSettings]\n", "[/Script/Engine.GameUserSettings]\nResolutionSizeX=1280\nResolutionSizeY=720\n", 1))
        out["size"].append(m._size_set(u))
        fu.write_text(fu.read_text() + "FullscreenMode=1\n")  # borderless: what it asks for isn't used
        out["size"].append(m._size_set(u))
        fu.write_text(raw.replace("[/Script/Engine.GameUserSettings]\n", "[/Script/Engine.GameUserSettings]\nResolutionSizeX=1280\nResolutionSizeY=720\n", 1))
        fu.write_text(fu.read_text() + "ResolutionSizeX=1920\n")
        out["size"].append(m._size_set(u))
        # only whole plain numbers, and a window that uses them; the same rule for what a goal would write
        head = "[/Script/Engine.GameUserSettings]\n"
        S = out["sizes"] = {}
        ue = lambda *lines: raw.replace(head, head + "".join(x + "\n" for x in lines), 1)  # noqa: E731
        Y = "ResolutionSizeY=1080"
        for name, lines in {"good": ("ResolutionSizeX=1920", Y), "zeros": ("ResolutionSizeX=0000", Y), "sum": ("ResolutionSizeX=1920-1", Y),
                            "part": ("ResolutionSizeX=1920.5", Y), "percent": ("ResolutionSizeX=100%", Y), "leading": ("ResolutionSizeX=01920", Y),
                            "huge": ("ResolutionSizeX=99999", Y), "tiny": ("ResolutionSizeX=100", Y), "empty": ("ResolutionSizeX=", Y),
                            "words": ("ResolutionSizeX=1920 px", Y), "one": (Y,), "two": ("ResolutionSizeX=1920", "ResolutionSizeX=0000", Y),
                            "borderless": ("ResolutionSizeX=1920", Y, "FullscreenMode=1"), "borderless_loose": ("ResolutionSizeX=1920", Y, " fullscreenmode=1"),
                            "borderless_spaced": ("ResolutionSizeX=1920", Y, "\tFullscreenMode = \"1\" "), "odd_mode": ("ResolutionSizeX=1920", Y, "FullscreenMode=7"),
                            "window": ("ResolutionSizeX=1920", Y, "FullscreenMode=2"), "exclusive": ("ResolutionSizeX=1920", Y, "FullscreenMode=0"),
                            "other_name": ("ResolutionSizeX=1920", Y, "WindowMode=Borderless"), "other_number": ("ResolutionSizeX=1920", Y, "WindowMode=2"),
                            "flag": ("ResolutionSizeX=1920", Y, "bBorderless=x", "BorderlessWindow=True")}.items():
            fu.write_text(ue(*lines))
            S[name] = m._size_set(u)
        e = lambda k, v: {"key": "/Script/Engine.GameUserSettings/" + k, "value": v}  # noqa: E731
        full = [e("ResolutionSizeX", 1280), e("ResolutionSizeY", "720")]
        spec = m._load_profile(u)["capture"]
        G = out["goal_sizes"] = {}
        for name, lines, files in (("written", ("ResolutionSizeX=1920", Y), full), ("borderless_now", ("ResolutionSizeX=1920", Y, "fullscreenmode=1"), full),
                                   ("made_borderless", ("ResolutionSizeX=1920", Y), [*full, e("FullscreenMode", 1)]),
                                   ("made_exclusive", ("ResolutionSizeX=1920", Y, "FullscreenMode=1"), [*full, e("FullscreenMode", "0")]),
                                   ("bad_value", ("ResolutionSizeX=1920", Y), [e("ResolutionSizeX", "1280-1"), full[1]]),
                                   ("half", ("ResolutionSizeX=1920", Y), full[:1]), ("said_twice", ("ResolutionSizeX=1920", "ResolutionSizeX=1600", Y), full),
                                   ("none", ("ResolutionSizeX=1920", Y), [])):
            fu.write_text(ue(*lines))
            G[name] = m._tune_ctx(u, goal, {"capture": spec, "presets": {goal: {"files": files}}})[1]
        fu.write_text(raw)
        # every format: what's read before is what's read after a goal is written, and what the goal was planned to be
        P_ = out["parity"] = {}
        sf = FILES["JSON"]
        kept_ = sf.read_bytes()
        for name, fmt, text, kx, ky in (
                ("json", "json", '{"ScreenWidth": 1920, "ScreenHeight": 1080}', "ScreenWidth", "ScreenHeight"),
                ("json_branch", "json", '{"video": {"ScreenWidth": 1920, "ScreenHeight": 1080, "x": [1, {"y": null}]}}', "video.ScreenWidth", "video.ScreenHeight"),
                ("xml_elem", "xml_elem", "<s><ScreenWidth>1920</ScreenWidth>\n<ScreenHeight>1080</ScreenHeight><!-- <ScreenWidth>1</ScreenWidth> --></s>", "ScreenWidth", "ScreenHeight"),
                ("xml_value", "xml_attr", '<s><ResolutionWidth value="1920" />\n<ResolutionHeight value="1080"/></s>', "ResolutionWidth@value", "ResolutionHeight@value"),
                ("xml_option", "xml_attr", '<s><option id="ScreenWidth" value="1920"/><option id="ScreenHeight" value="1080"/></s>',
                 "option[id=ScreenWidth]@value", "option[id=ScreenHeight]@value"),
                ("kv", "kv", "; ScreenWidth 1\nScreenWidth 1920\nScreenHeight = 1080\n", "ScreenWidth", "ScreenHeight"),
                ("ini", "ini", "[a]\nResolutionWidth=1920\nResolutionHeight=1080\n", "a/ResolutionWidth", "a/ResolutionHeight"),
                ("vdf", "vdf", '"s"\n{\n\t"ScreenWidth"\t\t"1920"\n\t"ScreenHeight"\t\t"1080"\n}\n', "ScreenWidth", "ScreenHeight")):
            spec = {"file": str(sf), "format": fmt}
            files = [{"key": kx, "value": 1280}, {"key": ky, "value": 720}]
            sf.write_text(text)
            now_, plan_ = REAL_SIZE(a, spec), REAL_SIZE(a, spec, files)
            for x in files:
                text = m.SETTERS[fmt](text, x["key"], x["value"])
            sf.write_text(text)
            P_[name] = [now_, plan_, REAL_SIZE(a, spec), REAL_SIZE(a, spec, files)]
        sf.write_bytes(kept_)
        # the battery isn't read just when something accepted is to be written: neither written nor lost
        m._size_set = lambda *x, **k: now["size"]
        wipe()
        there(A[0])
        now["limit"] = 15
        H = out["held"] = {}
        k1 = next(c["key"] for c in m._load_profile(a)["presets"][goal]["files"])
        start = json.dumps({**json.loads(f.read_bytes()), k1: "Medium"}).encode()
        raw_, real_wait, old_note, notes = f.read_bytes(), m.CONTEXT_WAIT, p._notice, []
        m._update_tune(a, goal, lambda g: g.update(watts=13, lowered=[15], gfx={k1: "Ultra"}, raised=[k1]), tg, A[0])

        async def noted(x, d):
            notes.append(d["kind"])
        p._notice, m.CONTEXT_WAIT = noted, 1
        dark = [*A[0][:2], None]
        try:
            f.write_bytes(start)
            p._sessions = {a: {"fps": []}}
            await p.queue_graphics(a, goal)
            p._sessions = {}
            there(dark)
            await p._apply_queued(a, goal)
            H["graphics"] = [f.read_bytes() == start, m._get_last(a).get("gfx_pending"), list(notes)]
            there(A[0])
            await p._apply_queued(a, goal)
            H["graphics"] += [json.loads(f.read_bytes())[k1], m._get_last(a).get("gfx_pending"), list(notes)]
            # and one single failed read, at any point of the write
            real_now, bad = m._plugged_now, []
            for n in range(60):
                f.write_bytes(start)
                m._set_last(a, gfx_waits=None)
                p._sessions = {a: {"fps": []}}
                await p.queue_graphics(a, goal)
                p._sessions = {}
                left = [n]

                def once(b=None):
                    left[0] -= 1
                    return None if left[0] == -1 else real_now(b)
                m._plugged_now = once
                try:
                    await p._apply_queued(a, goal)
                finally:
                    m._plugged_now = real_now
                got = (json.loads(f.read_bytes())[k1], m._get_last(a).get("gfx_pending"))
                if got not in (("Ultra", None), ("Medium", goal)):
                    bad.append([n, *got])
                if left[0] >= 0:
                    break  # (more than it reads)
            H["one_failed_read"] = [bad, n > 5, left[0] >= 0]
            # Power Control's list, and Steam's profile
            await p.set_tdp_pending(a, "k", 13)
            there(dark)
            p._drop_obsolete(a)
            H["panel"] = [(await p.get_tdp_pending())[str(a)].get("undecided"), (await p.tdp_pending_entry(a))["watts"]]
            real_active, told, real_emit_ = m._panel_active, [], m.decky.emit

            async def tell(*x):
                told.append(x[1:3])
            m._panel_active, m.decky.emit = (lambda: True), tell
            try:
                p._sessions = {a: {"fps": [], "ctx0": {}, "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME)}}
                await p.get_tdp_pending()
                p._loop = asyncio.get_running_loop()
                p._sample_power({a})
                there(A[0])
                for _ in range(2):
                    p._sample_power({a})
                await asyncio.sleep(0.05)
                H["panel_told"] = [x[0] for x in told if x[1] == a and x[0] == "tdp_pending"]
            finally:
                m._panel_active, m.decky.emit, p._sessions = real_active, real_emit_, {}
            H["panel"].append((await p.get_tdp_pending())[str(a)].get("undecided"))
            there(A[1])
            H["panel"].append(str(a) in await p.get_tdp_pending())
            there(A[0])
            await p.set_tdp_pending(a, None, None)
            real_emit, sent, real_back, real_ok = p._steam_emit, [], p._power_backend, p._native_ok
            p._power_backend, p._native_ok = (lambda: "steamos-manager"), (lambda: True)
            p._steam_emit = lambda appid, d: sent.append(dict(d))
            try:
                for name, then in (("steam", A[0]), ("steam_docked", A[1])):
                    there(A[0])
                    await p.set_native_tdp(a, None)
                    await p.set_native_tdp(a, 13)
                    ask = json.dumps(m._get_last(a)["steam_pending"])
                    p._sessions = {a: {"fps": [], "ctx0": {}, "m0": time.monotonic(), "boot0": time.clock_gettime(time.CLOCK_BOOTTIME)}}
                    there(dark)
                    H[name] = [await p.steam_perf_check(a, ask), m._native_get().get(str(a))]
                    sent.clear()
                    there(then)
                    p._sample_power({a})
                    H[name] += [[x["watts"] for x in sent if x.get("watts")], await p.steam_perf_check(a, ask), m._native_get().get(str(a))]
                p._power_backend, real_write, wrote = (lambda: "helper"), p._native_write, []
                p._native_write = lambda w, x: (wrote.append(w), m._set_last(x, native_written=w, native_asked=w))
                try:
                    for name, then in (("helper", A[0]), ("helper_docked", A[1])):
                        there(A[0])
                        p._sessions = {}
                        await p.set_native_tdp(a, None)
                        await p.set_native_tdp(a, 13)
                        m._set_last(a, native_written=None, native_asked=None)
                        wrote.clear()
                        there(dark)
                        await p._on_start(a)
                        H[name] = [list(wrote), m._native_get().get(str(a))]
                        there(then)
                        p._sample_power({a})
                        H[name] += [list(wrote), m._native_get().get(str(a))]
                finally:
                    p._native_write = real_write
            finally:
                p._steam_emit, p._power_backend, p._native_ok = real_emit, real_back, real_ok
                p._sessions = {}
                await p.set_native_tdp(a, None)
        finally:
            p._notice, m.CONTEXT_WAIT = old_note, real_wait
            there(A[0])
            f.write_bytes(raw_)
    finally:
        time.strftime = real_time
        m.sensors.plugged = real_plugged
        m._power_now, m._battery, m._buildid, m.device.detect, m._screen_now, m._size_set = olds
        wipe()
    return out


async def block02(p, FILES):
    """Plan block 02: what Optimize accepted belongs to its game, priority, FPS target and proposal. Written later (the
    game closes, opens, or the plugin starts again), it's written only if it's still what the player accepted."""
    a, f = IDS["INI"], FILES["INI"]
    import re as _re
    first = _re.sub(rb"(?m)^(\w*(?:Quality|Resolution)\w*=).*$", rb"\1High", f.read_bytes())  # as a player who likes it all on High
    entry = f.read_bytes()
    out = {}
    was = {k: getattr(m, k) for k in ("_game_running", "_power_backend_", "_panel_active", "_som_get") if hasattr(m, k)}
    m._game_running = lambda x: x in getattr(p, "_sessions", {})
    sent = []
    p._steam_emit = lambda appid, data: sent.append((appid, dict(data)))
    pb = p._power_backend
    p._power_backend = lambda: "steamos-manager"
    m._panel_active = lambda: False
    low, high = "bateria", "calidad"

    async def fresh():
        for x in (low, high):
            await p.clear_overrides(a, x)
        await p.queue_graphics(a, None)
        f.write_bytes(first)
        for x in (m._applied_file(a),):
            x.unlink(missing_ok=True)
        m._set_last(a, steam_pending={}, steam={"fps": 0, "watts": 0}, steam_player={}, fps_cap=None, limits_for={})
        m.NATIVE_TDP.write_text("{}")
        await p.set_tdp_pending(a, None, None)
        await p.set_fps_target(a, None)
        await p.set_game_goal(a, low)
        sent.clear()
        return f.read_bytes()

    async def queued(change, back=None, plugin=None):
        """Optimize for the battery with the game open, something changes, it closes. → was the file written, what's left"""
        before = await fresh()
        p._sessions = {a: {"fps": []}}
        took = await p.queue_graphics(a, low)
        await change()
        if back:
            await back()
        p._sessions = {}
        notices = []
        old = p._notice

        async def note(appid, d):
            notices.append(d["kind"])
        p._notice = note
        try:
            await (plugin or p)._apply_queued(a, low)
        finally:
            p._notice = old
        return {"took": took, "written": f.read_bytes() != before, "left": m._get_last(a).get("gfx_pending"),
                "notices": notices, "op": m._op_get(a)}

    async def nothing():
        pass
    key = next(c["key"] for c in (m._load_profile(a)["presets"][low]["files"]))

    async def goal(g):
        await p.set_game_goal(a, g)
    try:
        out["queue_same"] = await queued(nothing)
        out["queue_goal"] = await queued(lambda: goal(high))
        out["queue_goal_back"] = await queued(lambda: goal(high), lambda: goal(low))
        out["queue_override"] = await queued(lambda: p.set_override(a, low, key, "Ultra"))
        out["queue_restart"] = await queued(lambda: goal(high), plugin=m.Plugin())
        before = await fresh()
        p._sessions = {a: {"fps": []}}
        m.CLOSED_WAIT_S, wait = 0, m.CLOSED_WAIT_S
        r = await p.apply_graphics(a, low)
        m.CLOSED_WAIT_S = wait
        out["open"] = {"ok": r.get("ok"), "code": r.get("code"), "op": m._op_get(a)}
        p._sessions = {}
        m._op_set(a, None)
        g = await p.get_game(a)
        out["proposals"] = sorted((g.get("proposals") or {}))
        seen = (g.get("proposals") or {}).get(low)
        await p.set_override(a, low, key, "Ultra")  # it changed after the panel read it
        try:
            r = await p.apply_graphics(a, low, seen)
        except TypeError:
            r = await p.apply_graphics(a, low)
        out["seen_changed"] = {"ok": r.get("ok"), "code": r.get("code"), "written": f.read_bytes() != before}

        # The same limit asked twice before the game opens, the second for another priority: the way back is the first one's
        await fresh()
        m.NATIVE_TDP.write_text(json.dumps({str(a): 17}))
        m._set_last(a, steam={"fps": 60, "watts": 17}, fps_cap=60)
        await p.set_native_tdp(a, 10)
        await goal(high)
        await p.set_native_tdp(a, 20)
        await goal(low)
        await p._on_start(a)
        p._sessions = {}
        last = m._get_last(a)
        out["twice"] = [m._native_get().get(str(a)), last.get("steam_pending"), last.get("fps_cap"), last.get("limits_for")]
        out["state_native"] = {k: (await p.native_tdp_state(a)).get(k) for k in ("held", "waiting")}
        await p.set_native_tdp(a, 12)
        out["state_native_waits"] = {k: (await p.native_tdp_state(a)).get(k) for k in ("held", "waiting")}

        # The owner's review of #83, 1: what changes while it waits for the game to be fully closed
        real_wait = p._wait_closed

        async def waiting(during, order=None, closed=True):
            """during() runs inside the wait. → was it written, the notices, what's left queued"""
            async def hook(appid):
                p._wait_closed = real_wait  # once: a second wait is an ordinary one
                await during()
                return closed
            p._wait_closed = hook
            try:
                if order is None:
                    r = await queued(nothing)
                    return [r["written"], r["notices"], r["left"], r["op"]]
                before = await fresh()
                r = await order()
                return [f.read_bytes() != before, r.get("ok"), r.get("code"), m._op_get(a)]
            finally:
                p._wait_closed = real_wait

        async def there_and_back():
            await goal(high)
            await p.set_fps_target(a, 50)
            await p.set_fps_target(a, None)
            await goal(low)
        ultra = lambda: p.set_override(a, low, key, "Ultra")
        new_target = lambda: p.set_fps_target(a, 60)

        async def again():  # the same priority queued again, for what it is by then
            await ultra()
            await p.queue_graphics(a, low)

        async def other():
            await goal(high)
            await p.queue_graphics(a, high)
        W = out["while_waiting"] = {}
        W["queue_target"] = {k: v for k, v in (await queued(new_target)).items() if k != "took"}
        for name, during in (("goal", lambda: goal(high)), ("target", new_target), ("back", there_and_back), ("values", ultra),
                             ("again", again), ("other", other), ("cancelled", lambda: p.queue_graphics(a, None))):
            W[name] = await waiting(during)
            W[name].append(b"Ultra" in f.read_bytes())
        # the older one ends badly (its game never closed) just as another took its place: only the older one is over
        W["again_failed"] = await waiting(again, closed=False)
        W["again_failed"].append(b"Ultra" in f.read_bytes())
        direct = lambda: p.apply_graphics(a, low)
        for name, during in (("goal", lambda: goal(high)), ("target", new_target), ("back", there_and_back), ("values", ultra)):
            W["direct_" + name] = await waiting(during, direct)
        # while the copy is being made (in a thread): the last moment before the write
        real_snap, here = m._snapshot, asyncio.get_running_loop()
        for name, during, order in (("goal", lambda: goal(high), None), ("target", new_target, None), ("values", ultra, None),
                                    ("cancel", lambda: p.queue_graphics(a, None), None), ("other", other, None), ("back", there_and_back, None),
                                    ("direct_goal", lambda: goal(high), direct), ("direct_target", new_target, direct)):
            def snap(*x, during=during):
                m._snapshot = real_snap
                stamp = real_snap(*x)
                asyncio.run_coroutine_threadsafe(during(), here).result(5)
                return stamp

            async def armed():
                m._snapshot = snap
            folder = lambda: sorted(x.name for x in (m.BACKUP_DIR / str(a)).glob("*"))
            copies = folder()
            try:
                W["copy_" + name] = await waiting(armed, order)
            finally:
                m._snapshot = real_snap
            W["copy_" + name] = [W["copy_" + name][0], W["copy_" + name][1], folder() != copies]
        # and with the check passed, a choice waits for the files to be written
        real_commit, order_ = m.filesafe.commit, []

        def slow_commit(*x, **k):
            fut = asyncio.run_coroutine_threadsafe(asyncio.to_thread(lambda: (m._set_last(a, goal_key=high), order_.append("choice"))), here)
            time.sleep(0.2)
            order_.append("written")
            r = real_commit(*x, **k)
            order_.append(fut)
            return r
        await fresh()
        m.filesafe.commit = slow_commit
        try:
            await direct()
        finally:
            m.filesafe.commit = real_commit
        await asyncio.wrap_future(next(x for x in order_ if not isinstance(x, str)))
        W["order"] = [x for x in order_ if isinstance(x, str)] + [m._get_last(a).get("goal_key"), m._get_last(a).get("preset")]
        # the game closes and the plugin starts again, with the FPS target changed in between
        before = await fresh()
        await p.queue_graphics(a, low)
        await new_target()
        await m.Plugin()._apply_queued(a, low)
        W["restart_target"] = [f.read_bytes() != before, m._get_last(a).get("gfx_pending")]
        # queueing takes a moment (it reads the profile): the priority chosen meanwhile stays
        await fresh()
        real_load = m._load_profile
        loop = asyncio.get_running_loop()

        def slow(appid):
            asyncio.run_coroutine_threadsafe(goal(high), loop).result(5)
            return real_load(appid)
        m._load_profile = slow
        try:
            r = await p.queue_graphics(a, low)
        finally:
            m._load_profile = real_load
        W["queueing"] = [r, m._get_last(a).get("goal_key"), m._get_last(a).get("gfx_pending")]
        await fresh()

        # the owner's review of 4c3b6e7: a file that can't be read isn't an empty one, and nobody's orders are written over
        async def said(x):
            try:
                return await x
            except (OSError, ValueError) as e:
                return type(e).__name__
        F, other_ = m.PDC_PENDING, str(next(x for x in IDS.values() if x != a))
        await p.set_tdp_pending(int(other_), "o", 12)
        await p.set_tdp_pending(a, "k", 10)
        mine, whole = await p.tdp_pending_entry(a), F.read_bytes()
        ops = lambda: [("entry", p.tdp_pending_entry(a)), ("done", p.tdp_pending_done(a, mine)), ("tried", p.tdp_pending_tried(a, mine)),
                       ("set", p.set_tdp_pending(a, "k", 18)), ("clear", p.set_tdp_pending(a, None, None)), ("list", p.get_tdp_pending())]
        U = out["unreadable"] = {}
        real_text, real_replace = Path.read_text, os.replace

        def no_read(self, *x, **k):
            if self == F:
                raise PermissionError(13, "made up")
            return real_text(self, *x, **k)

        def no_replace(src, dst, *x, **k):
            if Path(dst) == F:
                raise OSError(28, "made up")
            return real_replace(src, dst, *x, **k)
        Path.read_text = no_read
        try:
            U["read"] = {k: await said(c) for k, c in ops()}
            p._pdc_heal()
        finally:
            Path.read_text = real_text
        U["read_kept"] = F.read_bytes() == whole
        os.replace = no_replace
        try:
            U["write"] = {k: await said(c) for k, c in ops() if k in ("done", "tried", "set", "clear")}
        finally:
            os.replace = real_replace
        U["write_kept"] = F.read_bytes() == whole
        real_open = os.open

        def no_folder(path, *x, **k):
            if Path(path) == F.parent:
                raise OSError(5, "made up")
            return real_open(path, *x, **k)
        os.open = no_folder
        try:
            # kept, or removed, but a power cut could undo it: never said to be for good, and asked again it's the same
            U["folder"] = [await said(p.set_tdp_pending(a, "k", 18)), json.loads(F.read_text())[str(a)]["watts"], await said(p.tdp_pending_entry(a))]
            now_ = json.loads(F.read_text()).get(str(a))
            U["folder"] += [await said(p.tdp_pending_done(a, now_)), json.loads(F.read_text()).get(str(a)), await said(p.tdp_pending_done(a, now_)), await said(p.tdp_pending_entry(a))]
        finally:
            os.open = real_open
        U["folder"] += [await said(p.tdp_pending_done(a, now_)), await said(p.tdp_pending_entry(a)), m._PDC_DISK["safe"]]
        m._PDC_DISK["safe"] = False  # (as the plugin starts: what an earlier one left isn't taken for granted either)
        os.open = no_folder
        try:
            U["folder_start"] = await said(p.tdp_pending_entry(a))
        finally:
            os.open = real_open
        # Steam's limits don't depend on that list; and one of SweetSpot's own from before Power Control came isn't handed over
        async def steam_(panel, bad=None):
            await fresh()
            await p.set_native_tdp(a, 10)
            await p.set_fps_cap(a, m._game_fps(a, low))
            was, m._panel_active = m._panel_active, lambda: panel
            if bad:
                F.write_bytes(bad)
            sent.clear()
            try:
                await p._on_start(a)
                d = next((x[1] for x in sent if x[1].get("fps") or x[1].get("watts")), {})
                return [d.get("watts"), bool(d.get("fps")), await said(p.steam_perf_check(a, json.dumps(d))), m._native_get().get(str(a))]
            finally:
                m._panel_active = was
                p._sessions = {}
        U["steam"] = [await steam_(False), await steam_(True), await steam_(False, whole[:-9])]
        F.unlink()
        await fresh()
        for name, bad in (("cut", whole[:-9]), ("list", b"[]")):
            F.write_bytes(bad)
            U[name] = {k: await said(c) for k, c in ops()}
            U[name + "_kept"] = F.read_bytes() == bad
        F.write_bytes(whole[:-9])
        m.Plugin()._pdc_heal()  # (as _main does)
        aside = list(F.parent.glob(F.name + ".damaged-*"))
        U["healed"] = [F.exists(), [x.read_bytes() == whole[:-9] for x in aside], await said(p.tdp_pending_entry(a))]
        for x in aside:
            x.unlink()
        # removed is removed, for whoever starts next; and only this game's
        F.write_bytes(whole)
        U["restart"] = [await p.tdp_pending_done(a, mine), await m.Plugin().tdp_pending_entry(a), await m.Plugin().tdp_pending_entry(int(other_)) is not None]
        await p.set_tdp_pending(int(other_), None, None)
        await p.queue_graphics(a, low)
        q1 = m._queue_id(m._get_last(a))
        await p.queue_graphics(a, low)
        q2 = m._queue_id(m._get_last(a))
        out["queue_end"] = [q1 != q2, m._queue_end(a, q1), m._get_last(a).get("gfx_pending") == low, m._queue_end(a, q2),
                            m._get_last(a).get("gfx_pending")]
        # 2: what waits for Power Control ends by itself only if it's still that very request
        wants(a, 10, low)
        await p.panel_left(a, {"watts": 7, "fps": None})
        await p.set_tdp_pending(a, "k", 10)
        e1 = await p.tdp_pending_entry(a)
        shown = (await p.get_tdp_pending())[str(a)] == e1
        await p.set_tdp_pending(a, "k", 10)
        e2 = await p.tdp_pending_entry(a)
        r = [shown, e1 != e2, await p.tdp_pending_done(a, e1), await p.tdp_pending_entry(a) == e2, await p.tdp_pending_done(a, None)]
        panel_was, m._panel_active = m._panel_active, lambda: True
        try:
            await p.game_state(a, {"power": {"backend": "panel", "writable": True, "current": 7, "own": True}})
            tried = []
            for step in ("waits", "tried"):
                for ses in ({}, {a: {"fps": []}}):
                    p._sessions = ses
                    ev = (await p.game_status(a))["eval"]
                    tried.append([ev["config"]["power"].get("wait"), "power" in next((x["parts"] for x in ev["state"]["actions"] if x["id"] == "optimize"), [])])
                if step == "waits":
                    tried.append([await p.tdp_pending_tried(a, e1), await p.tdp_pending_tried(a, e2)])
                    e2 = await p.tdp_pending_entry(a)
        finally:
            m._panel_active = panel_was
            p._sessions = {}
        out["tried"] = tried
        # (named as it was before it was noted: the same one)
        out["pending_done"] = r + [await p.tdp_pending_done(a, {k: v for k, v in e2.items() if k != "tried"}), await p.tdp_pending_entry(a)]

        # The blind review of block 02
        async def check(d):
            return await p.steam_perf_check(a, json.dumps(d))
        await fresh()
        await p.set_native_tdp(a, 15)
        await p.set_fps_cap(a, m._game_fps(a, low))
        kept = {k: v for k, v in sent[-1][1].items() if k != "enable"}  # 1: what the panel keeps until it's on screen
        r1 = [await check(kept), await check({**kept, "req": 0}), await check({**kept, "watts": 9})]
        await goal(high)
        sent.clear()
        r1 += [await check(kept), m._native_get().get(str(a)), list(sent)]
        out["kept"] = r1
        # 2: two priorities that share their FPS (and the panel recommends the same watts): it stands, nothing to press again
        await fresh()
        wants(a, None, low)
        await goal("equilibrado")
        wants(a, 15, "equilibrado", high)
        fps = m._game_fps(a, "equilibrado")
        await p.set_fps_cap(a, fps)
        await p.set_native_tdp(a, 15)
        await goal(high)
        await p.game_state(a, {"power": {"backend": "steamos-manager", "writable": True}})
        ev = (await p.game_status(a))["eval"]
        w = {k: ev["config"][k].get("wait") for k in ("fps_limit", "power")}
        sent.clear()
        await p._on_start(a)
        p._sessions = {}
        out["shared"] = [fps == m._game_fps(a, high), w, sorted(k for k in ("fps", "watts") if (sent or [[0, {}]])[-1][1].get(k))]
        wants(a, None, "equilibrado", high)
        # 4: a removal was waiting when the new limit was accepted: that's what comes back
        await fresh()
        m._set_last(a, steam={"fps": 60}, fps_cap=60)
        await p.set_fps_cap(a, None)
        off = dict(m._get_last(a)["steam_pending"])
        await p.set_fps_cap(a, m._game_fps(a, low))
        await goal(high)
        sent.clear()
        await p._on_start(a)
        p._sessions = {}
        out["removal"] = [off, sent[-1][1] if sent else None, m._get_last(a).get("fps_cap")]
        await fresh()
        dev = m.device.detect()
        m._set_last(a, steam={"fps": 40, "watts": 10, **({"refresh": 40} if dev.get("refresh_min") else {})}, fps_cap=40)
        m.NATIVE_TDP.write_text(json.dumps({str(a): 10}))
        await p.set_fps_cap(a, None)
        off = {k: v for k, v in m._get_last(a)["steam_pending"].items() if k != "req"}
        await p.set_fps_cap(a, 30)
        await goal(high)
        sent.clear()
        await p._on_start(a)
        p._sessions = {}
        out["removal_screen"] = [off, {k: v for k, v in (sent[-1][1] if sent else {}).items() if k != "req"}]
        # 5: graphics that won't be written any more don't wait: today's are offered
        await fresh()
        p._sessions = {a: {"fps": []}}
        await p.queue_graphics(a, low)
        ok5 = [(await p.get_game(a))["gfx_stale"], (await p.game_status(a))["eval"]["config"]["graphics"].get("wait")]
        await p.set_override(a, low, key, "Ultra")
        g = await p.get_game(a)
        ok5 += [g["gfx_stale"], g["eval"]["config"]["graphics"].get("wait"),
                "graphics" in next((x["parts"] for x in g["eval"]["state"]["actions"] if x["id"] == "optimize"), [])]
        out["stale_queue"] = ok5
        await p.queue_graphics(a, low, g["proposals"][low])
        p._sessions = {}
        await p._apply_queued(a, low)
        out["stale_accepted"] = b"Ultra" in f.read_bytes()
        # 6: an Unreal game that changes its window as it closes: the graphics are still the ones accepted
        u, fu = IDS["Unreal"], FILES["Unreal"]
        raw = fu.read_bytes()
        one, written = m._proposal(m._load_profile(u), low), m._load_profile(u)["presets"][low]["files"]
        fu.write_bytes(_re.sub(rb"(?mi)^(\[/Script/[^\]]*GameUserSettings\]\r?\n)", rb"\1FullscreenMode=1\n", raw, count=1))
        pr2 = m._load_profile(u)
        two = m._proposal(pr2, low)
        await p.set_override(u, low, "ScalabilityGroups/sg.ShadowQuality", "3")
        three = m._proposal(m._load_profile(u), low)
        await p.clear_overrides(u, low)
        fu.write_bytes(raw)
        out["unreal"] = [bool(one), one == two, two != three, written != pr2["presets"][low]["files"]]
        # 7: each order says what it's for, and one that arrives late is refused
        await fresh()
        t = m._game_fps(a, low)
        await goal(high)
        old = {"goal": low, "target": t}
        out["late"] = [await p.set_fps_cap(a, t, old), await p.set_native_tdp(a, 10, old), await p.set_tdp_pending(a, "k", 10, None, old),
                       m._get_last(a).get("fps_cap"), m._native_get().get(str(a)), await p.set_fps_cap(a, None, old)]
        # 8: SweetSpot's helper can't take all of it: written, not waiting for ever
        await fresh()
        p._power_backend = lambda: "helper"
        olds = m._helper, p._power_read
        m._helper = lambda cmd: {"ok": True, "pl1": fit(25), "min": 7, "max": fit(25)}
        p._power_read = lambda: {"current": 15, "min": 7, "max": fit(25)}
        try:
            wants(a, fit(30), low)
            p._sessions = {a: {"fps": []}}
            await p.set_native_tdp(a, fit(30))
            st = await p.native_tdp_state(a)
            out["clamped"] = [st["held"], st["waiting"], p._limit_waits(a, "watts")]
            await p.record_apply(a, {"power": {"ok": False, "reason": "not_taken"}})  # as the panel does
            obs = {"power": {"backend": "helper", "writable": True}}
            e1 = (await p.game_state(a, obs))
            p._power_read = lambda: {"current": 15, "min": 7, "max": fit(30)}  # plugged in: it all fits
            await asyncio.to_thread(p._native_write, fit(30), a)
            e2 = (await p.game_state(a, {"power": {**obs["power"], "current": fit(30)}}))
            out["clamped_state"] = [[st["watts"], {k: e["config"]["power"].get(k) for k in ("current", "matches", "applied")},
                                     "power" in next((x["parts"] for x in e["state"]["actions"] if x["id"] == "optimize"), []), m._op_get(a) if e is e2 else None]
                                    for e in (e1, e2)]
            p._sessions = {}
            await p.set_native_tdp(a, 20)
            out["clamped"] += [(await p.native_tdp_state(a))["waiting"]]
        finally:
            m._helper, p._power_read = olds
            wants(a, None, low)
            p._power_backend = lambda: "steamos-manager"
            p._sessions = {}
            p._tdp_base = None
            m.POWER_BASE.unlink(missing_ok=True)
        # 10: the plugin starts again with something queued and the game closed
        for name, g_ in (("restart_same", low), ("restart_other", high)):
            before = await fresh()
            await p.queue_graphics(a, low)
            await goal(g_)
            pl = m.Plugin()
            pl._power_backend = p._power_backend
            await pl._main()
            for _ in range(60):
                if not m._get_last(a).get("gfx_pending"):
                    break
                await asyncio.sleep(0.05)
            for task in (pl.watch_task, pl.older_task):
                task.cancel()
            out[name] = [f.read_bytes() != before, m._get_last(a).get("gfx_pending")]

        # Power Control's: saved for the launch
        await fresh()
        await p.set_tdp_pending(a, "k", 10)
        got = [str(a) in await p.get_tdp_pending()]
        await goal(high)
        got.append(str(a) in await p.get_tdp_pending())
        await goal(low)
        got.append(str(a) in await p.get_tdp_pending())
        await p.set_fps_target(a, 50)
        got.append(str(a) in await p.get_tdp_pending())
        out["panel_wait"] = got

        # Steam's profile: accepted with the game closed, handed over when it opens
        async def launch(change, back=None):
            await fresh()
            await p.set_native_tdp(a, 10)
            await p.set_fps_cap(a, m._game_fps(a, low))
            await change()
            if back:
                await back()
            sent.clear()
            p._sessions = {}
            await p._on_start(a)
            p._sessions = {}
            last = m._get_last(a)
            d = sent[-1][1] if sent else {}
            return {"sent": sorted(k for k in ("watts", "fps") if d.get(k)), "waits": sorted(k for k in ("watts", "fps") if k in (last.get("steam_pending") or {})),
                    "saved": m._native_get().get(str(a)), "cap": last.get("fps_cap")}
        out["steam_same"] = await launch(nothing)
        out["steam_goal"] = await launch(lambda: goal(high))
        out["steam_goal_back"] = await launch(lambda: goal(high), lambda: goal(low))

        # Learning starts from what's applied, never from what was only asked, and needs no verification first
        await fresh()
        await p.apply_graphics(a, low)
        await p.set_fps_cap(a, m._game_fps(a, low))
        asked = p._learn_context(a)
        await steam_answer(p, a, {"fps": m._game_fps(a, low)})
        ev = (await p.game_status(a))["eval"]
        out["learn"] = {"asked": asked, "applied": p._learn_context(a).get("opt"), "verdict": ev["perf"]["verdict"], "proof": ev["perf"]["proof"]}

        async def restore():
            await p.set_fps_cap(a, None)
            await p.set_native_tdp(a, None)
            await goal(high)
        await fresh()
        m._set_last(a, steam={"fps": 40, "watts": 10})
        m.NATIVE_TDP.write_text(json.dumps({str(a): 10}))
        m._set_last(a, fps_cap=40)
        await restore()
        sent.clear()
        await p._on_start(a)
        p._sessions = {}
        out["steam_restore"] = {k: sent[-1][1].get(k) for k in ("off", "watts", "fps")} if sent else None
    finally:
        p._sessions = {}
        await fresh()
        for k, v in was.items():
            setattr(m, k, v)
        p._power_backend = pb
        del p._steam_emit
        m._set_last(a, steam={}, steam_pending={})
        f.write_bytes(entry)
    return out


def power_owner(p) -> dict:
    """What the plugin keeps of who sets the power limit: what it found, till when, and the method itself if a scenario put another in its place."""
    return {k: vars(p)[k] for k in ("_pb", "_pb_at", "_power_backend") if k in vars(p)}


@contextlib.contextmanager
def made_up_steamos(p, read):
    """SteamOS Manager made up, for one scenario. The plugin looks for who sets the power limit once a minute, and once it's SteamOS Manager never again: found in
    here, every scenario after it would have it. So it's held as it was, and all of it is put back however this ends; and the minute is always up in here, not only
    where the machine is slow. → what there was"""
    here, som = p._power_backend(), m._som_get
    was = power_owner(p)
    try:
        m._som_get, p._power_backend, p._pb_at = read, lambda: here, 0
        yield was
    finally:
        m._som_get = som
        for k in ("_pb", "_pb_at", "_power_backend"):
            vars(p).pop(k, None)
        vars(p).update(was)


async def block01(p, FILES):
    """Plan block 01 through the plugin: what sessions that hold, stutter, almost reach or can't say do to the
    recommendation, on a game nobody made a profile for. The power limit in force is the only thing faked besides the
    readings; nothing is ever applied by the plugin itself."""
    a, goal = IDS["JSON"], "bateria"
    await p.set_game_goal(a, goal)
    await p.apply_graphics(a, goal)
    tg = m._game_fps(a, goal)
    await p.set_fps_cap(a, tg)
    await steam_answer(p, a, {"fps": tg})
    old_pw, old_bat = m._power_now, m._battery
    w = {"limit": 15}
    m._power_now = lambda appid, backend: {"source": "steam", "limit": w["limit"], "pending": False}
    m._battery = lambda: {**old_bat(), "status": "Discharging"}
    out = {"target": tg}

    def clean():
        forget(a)
        d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
        d[str(a)] = []
        m.SESSIONS.write_text(json.dumps(d))
        m.EVIDENCE.unlink(missing_ok=True)  # (made again from this history)
        w["limit"] = 15

    async def play(fps=1.0, low=0.95, gpu=60, n=1, **kw):
        for _ in range(n):
            edit = kw.pop("edit", None)
            if kw.get("plugged") is not None:
                m._battery = lambda: {**old_bat(), "status": "Charging" if kw["plugged"] else "Discharging"}
            fake_session(p, a, round(tg * fps, 1), round(tg * low, 1), gpu, 12, **kw)
            if edit:
                edit(p._sessions[a])
                kw["edit"] = edit
            rec = await close(p, a)
        t = m._tune_get(a, goal, tg)
        ev = (await p.game_status(a))["eval"]["perf"]
        return {"perf": (rec or {}).get("perf"), "warm": bool((rec or {}).get("warm")), "kinds": kinds_of(t),
                **{k: t.get(k) for k in ("watts", "new", "dir", "settled", "lowered", "floor")},
                "note": (t.get("note") or {}).get("kind"), "verdict": ev["verdict"], "evidence": ev["evidence"]}
    try:
        clean()
        out["none"] = (await p.game_status(a))["eval"]["perf"]
        out["margin_1"] = await play()
        out["margin_2"] = await play()
        w["limit"] = out["margin_2"]["watts"]  # the player applies it, and it no longer holds
        out["after_1"] = await play(fps=0.95, low=0.9, gpu=80)
        out["after_2"] = await play(fps=0.95, low=0.9, gpu=80)
        w["limit"] = out["after_2"]["watts"] or w["limit"]
        out["floor"] = await play(n=3)
        clean()
        out["unstable"] = await play(low=28 / 60, n=4)
        clean()
        out["panel"] = await play(source="panel", n=4)
        clean()
        out["before"] = await play(source=None, n=4)
        clean()
        out["pending_cause"] = await play(fps=53 / 60, low=0.8, gpu=80, n=2)
        clean()
        out["busy_near"] = await play(fps=55 / 60, low=0.8, gpu=95, n=3)
        clean()
        out["settled"] = await play(gpu=80, n=3)
        out["settled_bad_1"] = await play(fps=0.95, gpu=80)
        out["settled_bad_2"] = await play(fps=0.95, gpu=80)
        clean()
        out["settled_b"] = await play(gpu=80, n=3)
        out["settled_plugged"] = await play(gpu=80, plugged=True)
        clean()
        rows = [await play(plugged=x) for x in (False, True, False)]
        out["alternate"] = [r["watts"] for r in rows]
        clean()

        def slept(ses):  # it slept with four readings done; only three are left clear of it
            for i, x in enumerate(ses["fps"]):
                x[5] = 0 if i < 7 else 900
        out["slept_short"] = await play(minutes=8, edit=slept, n=2)
        clean()
        out["slept_long"] = await play(minutes=20, edit=slept, n=2)
        clean()
        out["warm"] = await play(minutes=6, n=2)
        g = (await p.get_sessions(a, goal, tg))
        out["warm_measure"] = {"n": g["group"]["n"], "hist": g["group"]["n_hist"], "reached": g["history"][0]["reached"],
                               "why": g["history"][0]["ev"]["fps"]["why"], "perf": g["group"]["perf"]["state"]}
        clean()

        def moved(ses):
            w["limit"] = 13
        out["moved"] = await play(edit=moved, n=1)
        clean()
        await play()
        out["meets"] = await play()
        g = (await p.get_sessions(a, goal, tg))
        out["measure"] = {"group": g["group"]["perf"], "rows": [x["perf"]["state"] for x in g["history"]]}
        w["limit"] = 11  # another limit now: what was seen isn't about it
        ev = (await p.game_status(a))["eval"]["perf"]
        out["other_limit"] = [ev["verdict"], ev["evidence"]]
        w["limit"] = 15
        out["not_applied_other"] = await play(fps=0.8, low=0.7, gpu=95, edit=lambda s: s["fps"].clear() or s["fps"].extend(
            [[tg * 0.8, tg * 0.7, 8, 60 * (i + 1), "gamescope", 0] for i in range(4)]))  # it can't say: the offer stands
        out["misses_1"] = await play(fps=0.8, low=0.7, gpu=95)
        out["misses_2"] = await play(fps=0.8, low=0.7, gpu=95)
        clean()

        # The blind review of block 01, each case as it was reproduced
        build = {"v": "100"}
        old_build = m._buildid
        m._buildid = lambda appid: build["v"]
        try:
            w["limit"] = (await play(n=2))["watts"]
            await play()
            build["v"] = "101"  # an update, and the lowered limit is no longer enough
            out["update_back"] = await play(fps=0.93, low=0.85, gpu=80, n=2)
            clean()
            await play(n=2)
            build["v"] = "102"  # an update before the saving was applied
            out["update_withdrawn"] = await play(fps=0.7, low=0.6, gpu=95)
        finally:
            m._buildid = old_build
        clean()
        old_offer = {"watts": 13, "new": ["watts"], "dir": "down", "kinds": ["spare", "spare"], "fpss": [40, 40], "pws": [True, True]}
        m._update_tune(a, goal, lambda g: g.update(json.loads(json.dumps(old_offer))), tg)
        out["old_offer_holds"] = await play()
        out["old_offer_off"] = await play(fps=0.8, low=0.7, gpu=95)
        clean()

        def loading(ses):
            ses["fps"][6][0], ses["fps"][6][1] = tg * 0.3, 2.0
        w["limit"] = (await play(n=2))["watts"]
        out["loading"] = await play(n=2, edit=loading)
        clean()
        await play(n=2)
        out["then_nothing"] = await play(minutes=6, plugged=False)
        clean()
        out["plugged_midway"] = [(await play())["watts"], (await play(edit=lambda s: s.update(varied=["plugged"])))["watts"]]
        clean()
        # Power Control owns the power and nobody opened the panel: nothing to compare, nothing claimed
        seen = {"v": None}
        m._power_now = lambda appid, backend: {"source": "panel", "limit": seen["v"], "auto": None if seen["v"] is None else False,
                                               "pending": False}
        out["panel_unseen"] = await play(n=3)

        def look(ses):  # opened for the first time while playing
            seen["v"] = 15
        rows = []
        for _ in range(2):
            seen["v"] = None
            rows.append(await play(edit=look))
        out["panel_seen"] = {"perf": [r["perf"]["state"] for r in rows], "verdict": rows[-1]["verdict"]}
        seen["v"] = None
        ev = (await p.game_status(a))["eval"]["perf"]
        out["panel_closed_again"] = [ev["verdict"], ev["evidence"]]
        m._power_now = lambda appid, backend: {"source": "steam", "limit": w["limit"], "pending": False}
        clean()

        # The owner's review of #82, 1: gamescope well for two minutes, then Power Control's reader sees 32 of 60
        def two(good, bad, n1=5, n2=10):
            def f(ses):
                ses["fps"][:] = [[good, good * 0.97, 8, 240 + 30 * i, "gamescope", 0] for i in range(n1)] + \
                                [[bad, bad * 0.75, 8, 240 + 30 * (n1 + i), "panel", 0] for i in range(n2)]
            return f
        out["contradict"] = await play(edit=two(tg, tg * 32 / 60), n=2)
        g = await p.get_sessions(a, goal, tg)
        out["contradict_measure"] = {"fps": g["history"][0]["fps"], "reached": g["group"]["reached"],
                                     "perf": g["group"]["perf"]["state"], "states": g["group"]["states"]}
        clean()
        out["agree"] = await play(edit=two(tg, tg), n=2)
        clean()

        # What Measure is given of sessions whose smoothness failed or can't be told, as they were closed and learned from
        async def seen_in_measure(**kw):
            clean()
            last = await play(n=2, **kw)
            g, ob = await p.get_sessions(a, goal, tg), await p.energy_evidence(a, goal, tg)
            return {"closed": [last["perf"]["state"], last["perf"]["low"]], "spent": [last["watts"], last["new"], last["settled"], last["verdict"]],
                    "rows": [[x["perf"]["state"], x["reached"], x["low"]] for x in g["history"]],
                    "group": [g["group"]["reached"], g["group"]["perf"]["state"], {k: n for k, n in g["group"]["states"].items() if n}],
                    "pairs": len(ob["observed"])}

        def no_low(ses):
            ses["fps"][8][1] = 0  # one reading came without its lowest half-second
        out["seen"] = {"steady": await seen_in_measure(), "unstable": await seen_in_measure(low=28 / 60),
                       "panel": await seen_in_measure(source="panel", low=28 / 60), "no_low": await seen_in_measure(edit=no_low),
                       "both": await seen_in_measure(edit=two(tg, tg))}
        out["seen_pairs"] = {}
        for name, source in (("same", "gamescope"), ("other", "panel")):
            clean()
            await play()
            w["limit"] = 13
            await play(source=source)
            ob = (await p.energy_evidence(a, goal, tg))["observed"]
            out["seen_pairs"][name] = [[c["limit"], [x is not None for x in c["low"]]] for c in ob]
        clean()

        # ... and 2: graphics nobody could read confirm nothing, whatever the readings say
        real_gfx, f = m._gfx_now, FILES["JSON"]
        aside = f.with_name("aside")
        for name, gfx in (("gfx_unknown", {"state": "unknown"}), ("gfx_no_print", {"state": "confirmed"}),
                          ("gfx_opaque", {"state": "opaque", "print": "aa"})):
            m._gfx_now = lambda appid, goal_, x=gfx: dict(x)
            r = await play(n=2)
            out[name] = [r["perf"]["state"], r["verdict"], r["evidence"], (await p.get_sessions(a, goal, tg))["group"]["perf"]["state"]]
            clean()
        prints = iter("abcdefgh")
        for _ in range(2):  # an opaque file that isn't the same one the second time
            c = next(prints)
            m._gfx_now = lambda appid, goal_, x=c: {"state": "opaque", "print": x}
            r = await play()
        out["gfx_opaque_changed"] = [r["perf"]["state"], r["verdict"], (await p.get_sessions(a, goal, tg))["group"]["perf"]["state"]]
        m._gfx_now = real_gfx
        clean()
        try:
            r = await play(edit=lambda s: aside.exists() or f.rename(aside))  # it goes away while playing
            out["file_gone_midway"] = [r["perf"]["state"], r["perf"]["reasons"], r["verdict"]]
            r = await play(n=2)  # and stays away: measured, and nothing is said of a configuration nobody saw
            out["file_gone"] = [r["perf"]["state"], r["verdict"], r["evidence"], (await p.get_sessions(a, goal, tg))["group"]["perf"]["state"]]
        finally:
            if aside.exists():
                aside.rename(f)
        clean()
        await play(n=2)
        f.rename(aside)  # verified, and then the file goes away: not claimed while it isn't there
        try:
            ev = (await p.game_status(a))["eval"]["perf"]
            out["file_gone_after"] = [ev["verdict"], ev["evidence"]]
        finally:
            aside.rename(f)
        ev = (await p.game_status(a))["eval"]["perf"]
        out["file_back"] = ev["verdict"]
        clean()

        # Steam manages the power and the game's limit is the player's own: in force while it runs, gone when it closes
        on, som = {"w": 15}, m._som_get
        with made_up_steamos(p, lambda prop="TdpLimit": on["w"] if prop == "TdpLimit" else {"TdpLimitMin": 3, "TdpLimitMax": 30}[prop]) as was:
            for name, src in (("own_in_steam", "steam"), ("helper_no_limit", "helper")):
                m._power_now = lambda appid, backend, s=src: {"source": s, "limit": None, "pending": False}
                old_read2, p._power_read = p._power_read, lambda: {"current": on["w"]}
                rows = []
                for w_on in (12, 12, 20, 20):
                    on["w"] = w_on
                    rows.append(await play(gpu=80, edit=lambda s: on.update(w=15)))
                on["w"] = 25  # another game on screen, at its own
                ev = (await p.game_status(a))["eval"]["perf"]
                out[name] = {"perf": [r["perf"]["state"] for r in rows], "verdict": [r["verdict"] for r in rows],
                             "now": ev["verdict"]}
                p._power_read = old_read2
                clean()
        out["backend"] = [power_owner(p) == was, m._som_get is som, p._power_backend()]
        # and also if it ends halfway, once the plugin has found it: what it'd keep for good
        try:
            with made_up_steamos(p, lambda prop="TdpLimit": 15) as was:
                seen = [type(p)._power_backend(p), p._pb]
                raise LookupError("made up")
        except LookupError:
            pass
        out["backend_halfway"] = [seen, power_owner(p) == was, m._som_get is som, p._power_backend()]
        m._power_now = lambda appid, backend: {"source": "steam", "limit": w["limit"], "pending": False}

        # The player moves Steam's slider in a game SweetSpot keeps no Steam profile of
        kept = m._get_last(a).get("steam")
        m._power_now = lambda appid, backend: {"source": "steam", "limit": None, "pending": False}
        p_read, p._power_read = p._power_read, lambda: {"current": 15}
        fake_session(p, a, tg, tg * 0.95, 60, 12)
        m._set_last(a, steam=None)
        await p.steam_written(a, json.dumps({"player": True, "watts": 15}))
        same = list(p._sessions[a].get("varied") or [])
        await p.steam_written(a, json.dumps({"player": True, "watts": 25}))
        out["slider_untracked"] = [same, list(p._sessions[a].get("varied") or [])]
        p._sessions.pop(a)
        m._set_last(a, steam=kept)
        p._power_read = p_read
        m._power_now = lambda appid, backend: {"source": "steam", "limit": w["limit"], "pending": False}

        # A graphics raise offered by an earlier version, never applied: withdrawn, it leaves nothing to undo
        rows = [r for r in m._optimal_table(a, goal, False)["rows"]]
        key = rows[-1]["key"]
        m._update_tune(a, goal, lambda g: g.update(gfx={key: "9"}, new=[key], dir="up", raised=[key]), tg)
        await play(fps=0.8, low=0.7, gpu=80)
        t = m._tune_get(a, goal, tg)
        out["old_raise"] = {"gfx": t.get("gfx"), "raised": t.get("raised"), "new": t.get("new")}
        out["old_raise_after"] = (await play(fps=0.8, low=0.7, gpu=80, n=2))["new"]
        clean()
        out["dips"] = [(await play(edit=loading if x else None))["watts"] for x in (0, 1, 0)]
        clean()

        # Image: a raise that didn't hold isn't offered again
        await p.set_game_goal(a, "calidad")
        tq = m._game_fps(a, "calidad")
        await p.set_fps_cap(a, tq)
        await steam_answer(p, a, {"fps": tq})
        m._update_tune(a, "calidad", lambda g: g.clear(), tq)

        async def image(low, n=2):
            await p.apply_graphics(a, "calidad")
            for _ in range(n):
                fake_session(p, a, tq, round(tq * low, 1), 60, 12)
                await close(p, a)
            t = m._tune_get(a, "calidad", tq)
            return {k: json.loads(json.dumps(t.get(k))) for k in ("new", "dir", "no_raise")}
        out["raises"] = [await image(x) for x in (0.95, 0.4, 0.95, 0.4, 0.95)]
        m._update_tune(a, "calidad", lambda g: g.clear(), tq)
        await p.set_game_goal(a, goal)
        await p.set_fps_cap(a, tg)
        await steam_answer(p, a, {"fps": tg})
        await p.apply_graphics(a, goal)
        clean()
    finally:
        m._power_now, m._battery = old_pw, old_bat
        clean()
    return out


async def context_changes(p):
    """Codex review of #73 (3f56b3e): changes while playing that are back by the close. Two sessions per case on a
    game whose graphics SweetSpot confirms: what each session is evidence for, Measure, energy_evidence and the
    power recommendation persisted."""
    a, goal = IDS["JSON"], "bateria"
    await p.set_game_goal(a, goal)
    await p.apply_graphics(a, goal)
    tg = m._game_fps(a, goal)
    await p.set_fps_cap(a, tg)
    await steam_answer(p, a, {"fps": tg})
    old_pw, old_bat, old_apu = m._power_now, m._battery, m._apu_watts
    bat = {"status": "Discharging"}
    m._power_now = lambda appid, backend: {"source": "steam", "limit": 15, "pending": False}
    m._battery = lambda: {**old_bat(), "status": bat["status"], "pct": 80}
    m._apu_watts = lambda: None  # the sampler only notes the plug here: the readings are the fake session's

    async def player(fps):
        await p.steam_written(a, json.dumps({"player": True, "fps": fps}))

    async def plug(*states):
        for st in states:
            bat["status"] = st
            p._sample_power({a})

    cases = {
        "stable": (False, []),
        "fps_limit_back": (False, [lambda: player(tg - 10), lambda: player(tg)]),
        "fps_limit_repeated": (False, [lambda: player(tg), lambda: player(tg)]),
        "plugged_in_then_out": (False, [lambda: plug("Charging", "Discharging")]),
        "unplugged_then_back": (True, [lambda: plug("Discharging", "Charging")]),
        "always_plugged": (True, [lambda: plug("Charging", "Full")]),
        # the player's profile off and on again; Steam's power slider 15 → 10 → 15; a player change while a write
        # of SweetSpot's is still pending; a priority looked at and put back (nothing played differently)
        "profile_off_on": (False, [lambda: p.steam_written(a, json.dumps({"player": True, "off": True})),
                                   lambda: player(tg)]),
        "player_watts_back": (False, [lambda: p.steam_written(a, json.dumps({"player": True, "watts": 10})),
                                      lambda: p.steam_written(a, json.dumps({"player": True, "watts": 15}))]),
        "player_while_pending": (False, [lambda: pend(tg), lambda: player(tg - 10), lambda: player(tg),
                                         lambda: unpend()]),
        "priority_looked_at": (False, [lambda: p.set_game_goal(a, "calidad"), lambda: p.set_game_goal(a, goal)]),
        "battery_unknown_at_start": (False, [lambda: plug("Discharging")]),
    }

    async def pend(fps):
        m._set_last(a, steam_pending={"fps": fps, "req": 77})

    async def unpend():
        m._set_last(a, steam_pending={})
    out = {}
    try:
        for name, (plugged, events) in cases.items():
            m._update_tune(a, goal, lambda g: g.clear(), tg)
            d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
            d[str(a)] = []
            m.SESSIONS.write_text(json.dumps(d))
            m.EVIDENCE.unlink(missing_ok=True)  # (made again from this history)
            recs = []
            for _ in range(2):
                bat["status"] = "Charging" if plugged else "Discharging"
                fake_session(p, a, tg, tg - 2, 60, 12, plugged=plugged)
                if name == "battery_unknown_at_start":  # as _on_start: an unknown state gives no baseline
                    p._sessions[a]["seen"].pop("plugged", None)
                for ev in events:
                    await ev()
                bat["status"] = "Charging" if plugged else "Discharging"
                if name == "unplugged_then_back":
                    bat["status"] = "Charging"
                recs.append(await close(p, a))
            r = recs[-1]
            tune = m._tune_get(a, goal, tg)
            ee = await p.energy_evidence(a)
            grp = (await p.get_sessions(a, goal, tg))["group"]
            out[name] = {"varied": r.get("varied") or [], "mixed": bool(r.get("mixed")),
                         "power": [r["ev"]["power"]["ok"], r["ev"]["power"]["why"], r["ev"]["power"]["confidence"]],
                         "graphics": r["ev"]["graphics"]["ok"], "fps": r["ev"]["fps"]["ok"],
                         "measure_n": grp["n"], "pairs": len(ee.get("comparisons") or []),
                         "watts": tune.get("watts"), "kinds": kinds_of(tune)}
    finally:
        m._power_now, m._battery, m._apu_watts = old_pw, old_bat, old_apu
        m._update_tune(a, goal, lambda g: g.clear(), tg)
    return out



async def trial_flow(p):
    """Comparing two power limits (block U2.2) through the plugin, end to end: SteamOS Manager and Steam faked
    (the game's profile holds a power limit; SteamOS Manager reads the one in force, the game's only while it runs;
    Steam applies a write and answers it). Sessions are played by moving the session's clock and calling what the
    watcher calls. Then a power-off mid session 2: a new backend recovers on the game's next launch."""
    a, goal = IDS["JSON"], "bateria"
    lo, hi = m.device.detect()["tdp_range"]
    step = m._tdp_step()
    prof = min(hi, 15)
    con = {"game": prof, "shared": hi, "on": False, "apply": True, "played": 0}
    sent, out = [], {}
    olds = (m._som_get, m._battery, m._apu_watts, m._panel_active, m._played)
    # How long it's been played is only what play() says. With the time that this run really takes on top, whether the last reading is in the window
    # depended on the machine: they're noted in whole seconds, and the window starts at a fraction of one.
    m._played = lambda ses: con["played"]
    m._som_get = lambda prop="TdpLimit": {"TdpLimit": con["game"] if con["on"] else con["shared"],
                                          "TdpLimitMin": lo, "TdpLimitMax": hi}.get(prop)
    m._battery = lambda: {**olds[1](), "status": "Discharging", "pct": 80}
    m._apu_watts = lambda: 4.0 if con.get("waking") else 11.0 if con["game"] == prof else 9.5
    m._panel_active = lambda: False
    tune0 = json.dumps(m._load_tune().get(str(a)), sort_keys=True)

    def wire(pl):
        pl._pb, pl._pb_at = None, 0
        pl._watch_ticked = True

        def emit(kind, appid, data):
            if kind == "steam_trial" and data.get("drop"):
                return  # the frontend forgets a queued request that no longer stands
            sent.append((kind, appid, data))
            # the frontend asks the backend right before writing (src/trialqueue.ts)
            if kind == "steam_trial" and con["apply"] and con["on"] and pl._tr().check(appid, data):
                b = data.get("before") if data.get("restore") else None
                con["game"] = b["tdp"] if b and b.get("tdp") is not None else data["watts"]
        pl._emit_threadsafe = emit

    async def answer(pl, **extra):
        k, ap, d = [x for x in sent if x[0] == "steam_trial"][-1]
        return await pl.steam_trial_written(ap, json.dumps({"tid": d["tid"], "req": d["req"], "watts": d["watts"],
                                                            "before": {"on": 1, "tdp": prof}, **extra}))

    async def play(pl, minutes, on_tick=None, fps=None, slept_at=None):
        """fps: {minute of the window: FPS} read twice a minute, about as often as the panel does. slept_at: the second played at which it sleeps two minutes."""
        con["played"] = 0
        await pl._on_start(a)
        con["on"] = True
        pl._running_now = {a}
        ses = pl._sessions[a]
        for i in range(minutes * 6):  # every 10 s of play
            if i == minutes * 3 and os.environ.get("SWEETSPOT_TEST_LATE"):
                _LATE[0] += 0.6
                _LATE[1] += 6
            con["played"] += 10
            ses["m0"] -= 10
            asleep = 120 if slept_at is not None and con["played"] >= slept_at else 0
            ses["boot0"] = time.clock_gettime(time.CLOCK_BOOTTIME) - con["played"] - asleep  # (awake but for that: what the run takes isn't a sleep)
            ses["t0"] -= 10
            con["waking"] = slept_at is not None and slept_at <= con["played"] < slept_at + 60
            pl._sample_power({a})
            if fps is not None:
                if i % 3 == 2:
                    x = fps.get((con["played"] - int(m.WARMUP_S)) // 60, float(m._game_fps(a, goal)))
                    await pl.add_fps(a, x, x - 2, 8, "gamescope")
            elif i % 6 == 5:
                await pl.add_fps(a, 40.0, 35.0, 8, "gamescope")
            await asyncio.to_thread(pl._trial_tick, {a})
            if on_tick:
                await on_tick(pl, i)
        out["slept"] = out.get("slept", False) or slept_at is None and any(x[5] >= m.performance.SLEEP_JUMP_S for x in ses["fps"])

    async def close(pl):
        con["on"] = False
        pl._running_now = set()
        await pl._on_exit(a)

    async def answer_soon(pl, i):
        reqs = [x for x in sent if x[0] == "steam_trial"]
        if reqs and reqs[-1][2]["req"] not in answered:
            answered.add(reqs[-1][2]["req"])
            out.setdefault("answers", []).append(await answer(pl))
    answered: set = set()
    views = out.setdefault("views", [])

    async def snap(pl, step):
        """What the panel gets at this step (trial_get), for the U2.3 screens' contract test."""
        views.append({"step": step, **(await pl.trial_get(a))})
    try:
        await p.set_game_goal(a, goal)
        await p.apply_graphics(a, goal)
        tg = m._game_fps(a, goal)
        await p.set_fps_cap(a, tg)
        await steam_answer(p, a, {"fps": tg})
        wire(p)
        g = await p.trial_get(a)
        out["offer"] = {k: g["offer"].get(k) for k in ("ok", "mode", "graphics", "owner", "step")}
        fresh = p._trial_offer(1999977)  # a game whose Steam profile SweetSpot doesn't keep: the manual variant
        out["offer_unmanaged"] = {k: fresh.get(k) for k in ("ok", "mode", "note")}
        await snap(p, "offer")
        views.append({"step": "offer_unmanaged", "trial": None, "offer": fresh, "store_ok": True})
        out["prepare_1"] = (await p.trial_prepare(a))["trial"]["state"]
        await snap(p, "armed_1")

        async def busy(pl, i):
            if i == 0:  # armed before the game opens, never while it runs
                out["prepare_running"] = (await pl.trial_prepare(a)).get("why")
                await snap(pl, "session_1_warmup")
            if i == 6 * 7:
                await snap(pl, "session_1_valid_3min")
        await play(p, 18, busy)
        await close(p)
        t1 = (await p.trial_get(a))["trial"]
        out["after_1"] = {k: t1[k] for k in ("state", "limit_a", "limit_b", "why")}
        await snap(p, "ready_2")
        out["prepare_2"] = (await p.trial_prepare(a))["trial"]["state"]
        await snap(p, "armed_2")

        async def stale(pl, i):
            if i == 4:  # an old number, another trial, another game: none of them confirms the write
                k, ap, d = [x for x in sent if x[0] == "steam_trial"][-1]
                out["stale"] = [await pl.steam_trial_written(ap, json.dumps({**d, "req": d["req"] + 1})),
                                await pl.steam_trial_written(ap, json.dumps({**d, "tid": "x"})),
                                await pl.steam_trial_written(ap + 1, json.dumps(d))]
                out["applying_on_disk"] = json.loads(m.TRIALS.read_text())[str(a)]["state"]
                await snap(pl, "applying")
            if i >= 5:
                await answer_soon(pl, i)
            if i == 6 * 6:
                await snap(pl, "session_2_valid")
        await play(p, 16, stale)
        live = (await p.trial_get(a))["trial"]["live"]
        out["live"] = {k: live[k] for k in ("n", "started", "limit", "moved")} if live else None
        out["steam_cache_untouched"] = "watts" not in ((m._get_last(a) or {}).get("steam") or {})
        await close(p)
        await snap(p, "restore_on_launch")
        t2 = (await p.trial_get(a))["trial"]
        out["after_2"] = {"state": t2["state"], "b_ok": (t2["session_b"] or {}).get("ok"),
                          "why": (t2["session_b"] or {}).get("why"), "game_profile": con["game"],
                          "result": {k: (t2["result"] or {}).get(k) for k in ("comparable", "confidence", "limit")},
                          "window": ((t2["result"] or {}).get("trace") or {}).get("window_min")}
        rows = [r for r in m._sessions_all()[str(a)] if (r.get("trial") or {}).get("id") == t2["id"]]
        out["records"] = [{"n": r["trial"]["n"], "ok": r["trial"].get("ok"), "opt": "opt" in r,
                           "limit": r["ctx0"]["power"]["limit"], "win": r["win"]["min"]} for r in rows]
        ev = await p.energy_evidence(a, goal, tg)
        out["measure_pairs"] = [o["limit"] for o in ev.get("observed") or []]
        out["tune_untouched"] = json.dumps(m._load_tune().get(str(a)), sort_keys=True) == tune0
        await play(p, 2, answer_soon)  # the next launch puts the original back
        await close(p)
        t3 = (await p.trial_get(a))["trial"]
        await snap(p, "result")
        out["after_restore"] = {"state": t3["state"], "game_profile": con["game"],
                                "restore": t3["restore"]["result"], "verified": con["game"] == prof}
        n = len(sent)
        await play(p, 2)
        await close(p)
        out["idempotent"] = len(sent) == n

        # A power-off mid session 2 of a second trial: a new backend settles it before anything else
        await p.trial_prepare(a)
        await play(p, 18)
        await close(p)
        await p.trial_prepare(a)
        await play(p, 8, answer_soon)
        out["cut_state"] = json.loads(m.TRIALS.read_text())[str(a)]["state"]
        p._sessions.pop(a, None)  # the console went off: no close
        q = m.Plugin()
        wire(q)
        q._loop = asyncio.get_event_loop()
        con["on"] = False
        await asyncio.to_thread(q._tr().start, "start:after-power-off", set())
        out["after_power_off"] = (await q.trial_get(a))["trial"]["state"]
        await snap(q, "after_power_off")
        await play(q, 2, answer_soon)
        await close(q)
        t4 = (await q.trial_get(a))["trial"]
        out["recovered"] = {"state": t4["state"], "game_profile": con["game"], "b_why": (t4["session_b"] or {}).get("why")}
        await snap(q, "recovered")
        out["cancel"] = (await q.trial_cancel(a))["trial"]["state"]
        await snap(q, "cancelled")
        # not enough evidence: session 1 closed after 3 minutes (no valid window), then cancelled before anything
        await q.trial_prepare(a)
        await play(q, 3)
        await close(q)
        await snap(q, "session_1_short")
        await q.trial_cancel(a)

        # The console slept while session 2 was being measured: half of its ten minutes at 50, half at 60 (of the target's 60)
        half = {k: round(tg * (50 if k < 5 else 60) / 60, 1) for k in range(11)}
        out["awake"] = {}
        for name, at in (("awake", None), ("slept", 540)):
            await q.trial_prepare(a)
            await play(q, 14, fps={})
            await close(q)
            await q.trial_prepare(a)
            await play(q, 14, answer_soon, fps=half, slept_at=at)
            await close(q)
            t5 = (await q.trial_get(a))["trial"]
            its = [r for r in m._sessions_all()[str(a)] if (r.get("trial") or {}).get("id") == t5["id"]]
            r5, seen = its[-1], m.evidence.observed(its)  # (what Measure gives, of these two)
            out["awake"][name] = {"b": {k: (t5["session_b"] or {}).get(k) for k in ("ok", "why", "win_min", "fps")}, "judged": [r5["perf"]["fps"], r5["perf"]["left_out"].get("resume")],
                                  "record": [r5["fps"], r5["fps_n"], r5["win"]["min"], [x[3] for x in r5["win"]["b"]], [x[4] for x in r5["win"]["b"]]], "result": [(t5["result"] or {}).get(k) for k in ("comparable", "fps", "w", "limit")],
                                  "measure": seen[0]["fps"] if seen else None, "of": tg}
            await play(q, 2, answer_soon)
            await close(q)

        # Codex review of ba6b72e, 4: Measure and energy_evidence pair only a trial's valid session 1 and session 2
        x = 1999986
        rows = [r for r in m._sessions_all()[str(a)] if (r.get("trial") or {}).get("id")][:2]
        if len(rows) == 2:
            r1, r2 = (json.loads(json.dumps(r)) for r in rows)
            cancelled = json.loads(json.dumps(r2))
            cancelled["trial"].update(ok=False, why="cancelled")
            two_ones = json.loads(json.dumps(r2))
            two_ones["trial"]["n"] = 1
            pend = json.loads(json.dumps(r2))
            pend["trial"].pop("ok", None)
            d = m._sessions_all()
            res4 = {}
            for name, lst in (("valid", [r1, r2]), ("cancelled", [r1, cancelled]), ("two_ones", [r1, two_ones]),
                              ("no_verdict", [r1, pend])):
                d[str(x)] = lst
                m.SESSIONS.write_text(json.dumps(d))
                m.EVIDENCE.unlink(missing_ok=True)  # (made again from this history)
                ev = await p.energy_evidence(x, goal, tg)
                gs = await p.get_sessions(x, goal, tg)
                res4[name] = {"observed": len(ev.get("observed") or []), "n_cmp": (gs.get("group") or {}).get("n_cmp")}
            out["pairs"] = res4
        out["tune_untouched_end"] = json.dumps(m._load_tune().get(str(a)), sort_keys=True) == tune0
    finally:
        m._som_get, m._battery, m._apu_watts, m._panel_active, m._played = olds
    out["prof"], out["b"] = prof, prof - step
    return out

async def block05(p, FILES):
    """Plan block 05: the first FPS and watts, from made-up profiles of made-up games, on this console, on one nobody knows, and over
    what an earlier version left."""
    a, plain, half, ai = 1999960, IDS["INI"], 1999962, 1999963
    kept_ = {f: f.read_bytes() if f.exists() else None for f in (m._last_file(plain), m.SESSIONS, m.NATIVE_TDP, m.TUNE_FILE)}
    olds = m.PROFILES_DIR, m.device.detect, m._panel_active, p._power_backend, m._screen_now, m._plugged_now, p._power_range
    dir_ = Path(tempfile.mkdtemp())
    m.PROFILES_DIR = dir_
    m._panel_active, p._power_backend = (lambda: False), (lambda: "steamos-manager")
    m._screen_now, m._plugged_now = (lambda: "own"), (lambda: False)

    def ship(i, presets, source="bundled", device="rog_ally_x"):
        (dir_ / f"{i}.json").write_text(json.dumps({"appid": i, "device": device, "provenance": {"source": source}, "presets": presets}))

    def usual(i, quality=45):
        ship(i, {"bateria": {"target_fps": 60, "tdp_w": 17, "measured": {"fps": 60, "watts": 17}}, "equilibrado": {"target_fps": 60, "tdp_w": 25},
                 "calidad": {"target_fps": quality, "tdp_w": 28}})

    def clean(i, **last):
        m._last_file(i).unlink(missing_ok=True)
        forget(i)
        for f in (m.SESSIONS, m.NATIVE_TDP):
            d = json.loads(f.read_text()) if f.exists() else {}
            d.pop(str(i), None)
            f.write_text(json.dumps(d))
        if last:
            m._set_last(i, **last)

    def played(i, goal, target):
        d = json.loads(m.SESSIONS.read_text()) if m.SESSIONS.exists() else {}
        d[str(i)] = [{"at": "2026-12-01 10:00", "min": 20, "fps": target, "goal": goal, "target": target}]
        m.SESSIONS.write_text(json.dumps(d))

    def has(i, w):
        m.NATIVE_TDP.write_text(json.dumps({**(json.loads(m.NATIVE_TDP.read_text()) if m.NATIVE_TDP.exists() else {}), str(i): w}))

    async def said(i, goal):
        ev = m._game_eval(i, p._power_backend(), False)
        x = ev["proposal"][goal]["parts"]["power"]
        return [m._game_fps(i, goal), x["value"], x["confidence"], (x.get("basis") or {}).get("why"),
                [[y["from"], y["watts"], y["fps"], y["at"] and [y["at"]["fps"], y["at"]["watts"]]] for y in ev["state"]["lines"] if y["code"] == "first"]]
    out = {}
    try:
        usual(a)
        ship(half, {"bateria": {"tdp_w": 17}, "calidad": {"target_fps": 45}})
        ship(ai, {"calidad": {"target_fps": 45, "tdp_w": 28}}, source="ai_research")

        async def matrix():
            got = {}
            for name, i in (("ref", a), ("plain", plain), ("half", half), ("ai", ai)):
                clean(i)
                got[name] = {}
                for goal in m.optimal.GOALS:
                    m._set_last(i, goal_key=goal)
                    got[name][goal] = {}
                    for f in (None, 30, 40, 60, 90):
                        await p.set_fps_target(i, f)
                        got[name][goal][str(f)] = await said(i, goal)
                clean(i)
            return got
        out["matrix"] = await matrix()

        # what an earlier version left, and what isn't a target in use
        g, M = "calidad", {}
        ladder = out["ladder"] = m._goal_fps(g)
        for name, last in {"fresh": {}, "chosen": {"goal_key": g}, "other": {"preset": "bateria", "goal_key": g}, "applied": {"preset": g, "goal_key": g},
                           "queued": {"gfx_pending": g, "goal_key": g}, "waits": {"goal_key": g, "steam_pending": {"fps": 60}}, "limit": {"goal_key": g, "steam": {"watts": 28}},
                           "noted": {"limits_for": {"watts": {"goal": g, "target": ladder}}}, "asked_other": {"limits_for": {"watts": {"goal": g, "target": 33}}},
                           "nobodys": {"steam": {"watts": 28, "fps": 60}, "fps_cap": 60}, "situation": {"preset": "bateria", "goal_key": "bateria", "situ": {"cable": g}},
                           "explicit": {"preset": g, "goal_key": g, "fps_target": 50}}.items():
            clean(a, **last)
            was = m._last_file(a).read_bytes() if last else None
            M[name] = m._game_fps(a, g)
            m._game_eval(a, p._power_backend(), False)
            if last and m._last_file(a).read_bytes() != was:
                M[name] = "written"  # reading it says nothing to the disk
        for name, at in (("played", ladder), ("played_other", 33)):
            clean(a)
            played(a, g, at)
            M[name] = m._game_fps(a, g)
        for name, for_ in (("order", {"goal": g, "target": ladder, "w": 28}), ("order_other", {"goal": "bateria", "target": 33})):  # only there
            clean(a, goal_key=g if name == "order" else "bateria")
            pdc = p._pdc_read()
            p._pdc_write({**pdc, str(a): {"key": str(a), "watts": 28, "fps": ladder, "for": for_}})
            M[name] = m._game_fps(a, g)
            p._pdc_write(pdc)
        # with limits there, another priority chosen: what they were for stays as it was, and the new one starts where a new one does
        for name, last in (("moved", {"preset": "bateria", "goal_key": "bateria", "steam": {"watts": 17, "fps": 40}}), ("moved_no_preset", {"goal_key": "bateria", "steam": {"watts": 17}}), ("moved_no_goal", {"preset": "bateria", "steam": {"watts": 17}})):
            clean(a, **last)
            was = m._game_fps(a, "bateria")
            await p.set_game_goal(a, g)
            M[name] = [was, m._game_fps(a, "bateria"), m._game_fps(a, g)]
        clean(a)
        m._update_tune(a, g, lambda x: x.update(watts=21), ladder)
        M["learned"] = m._game_fps(a, g)
        out["migration"] = M

        # used from now on: its target doesn't move because the profile says another one later, nor is it another console's
        clean(a, goal_key=g)
        N = out["held"] = {"starts": m._game_fps(a, g)}
        await p.set_native_tdp(a, 20)
        usual(a, quality=50)
        N["later"] = m._game_fps(a, g)
        await p.set_fps_target(a, 60)
        N["explicit"] = m._game_fps(a, g)
        await p.set_fps_target(a, None)
        N["back"] = m._game_fps(a, g)
        m._set_last(a, auto_fps={g: {"fps": 33, "device": "elsewhere"}}, limits_for={}, steam={}, steam_pending={})
        clean(a, goal_key=g, auto_fps={g: {"fps": 33, "device": "elsewhere"}})
        N["elsewhere"] = m._game_fps(a, g)
        clean(a, goal_key=g, fps_target=ladder)  # a new game at the player's number, the same as the priority's: not the automatic one
        m._hold_auto(a, g)
        played(a, g, ladder)
        await p.set_fps_target(a, None)
        N["not_the_players"] = m._game_fps(a, g)
        usual(a)

        # the watts an earlier version put there, or left waiting, for this priority and target
        W, b = {}, "bateria"
        old = m.firstguess.before(m.device.detect(), m._goal_fps(b), m.device.detect()["tdp_defaults"][b], m.firstguess.reference(json.loads((dir_ / f"{a}.json").read_text()), b), m._goal_fps(b))
        W["old"] = old
        clean(a, goal_key=b, preset=b, steam={"watts": old})
        has(a, old)
        W["in_force"] = await said(a, b)
        W["differs"] = m._power_part(a, b, "steamos-manager")["differs"]
        clean(a, goal_key=b, steam_pending={"watts": old}, limits_for={"watts": {"goal": b, "target": m._goal_fps(b), "w": old}})
        has(a, old)
        p._drop_obsolete(a)
        W["waits"] = [m._native_get().get(str(a)), (m._get_last(a).get("steam_pending") or {}).get("watts")]
        clean(a, goal_key=b, preset=b)  # restored: there's nothing left to keep
        W["gone"] = await said(a, b)
        clean(a, goal_key=b, preset=b, steam={"watts": old + 1}, steam_player={"watts": True})
        has(a, old + 1)
        W["theirs"] = m._power_part(a, b, "steamos-manager")["blocked"]
        clean(a, goal_key=b, preset=b, steam={"watts": old})
        has(a, old)
        m._update_tune(a, b, lambda x: x.update(watts=old - 1), m._goal_fps(b))
        W["learned"] = (await said(a, b))[1:4]
        # since this block, all through the panel's own calls: the reference applied, and then another target or priority
        ok_ = p._native_ok
        p._native_ok = lambda: True
        try:
            Q = W["since"] = {}
            for name, goal in (("battery", b), ("quality", g)):
                for asleep in (True, False):  # still waiting for the game to open; and once Steam has it
                    clean(a)
                    await p.set_game_goal(a, goal)
                    first = (await said(a, goal))[:2]
                    await p.set_native_tdp(a, first[1])
                    if not asleep:
                        m._set_last(a, steam={"watts": first[1]}, steam_pending={}, limits_for={})
                    row = Q[f"{name}_{'waits' if asleep else 'on'}"] = [first]
                    for f in (30, 40, 60, 90, None):
                        await p.set_fps_target(a, f)
                        x = m._power_part(a, goal, "steamos-manager")
                        row.append([m._game_fps(a, goal), x["value"], x["basis"]["why"], x["differs"]])
                    await p.set_fps_target(a, 40)
                    if asleep:
                        p._drop_obsolete(a)
                        row.append(m._native_get().get(str(a)))
                    await p.set_fps_target(a, None)
                    other = g if goal == b else b
                    await p.set_game_goal(a, other)
                    row.append((await said(a, other))[:2])
            # one an earlier version left waiting, accepted once more: it goes on being that one
            clean(a, goal_key=b, preset=b, steam_pending={"watts": old}, limits_for={"watts": {"goal": b, "target": m._goal_fps(b), "w": old}})
            has(a, old)
            await p.set_native_tdp(a, old)
            Q["again"] = (await said(a, b))[1:4]
            m._set_last(a, steam={"watts": old}, steam_pending={}, limits_for={})
            Q["again_on"] = (await said(a, b))[1:4]
            # 17 W at 60 in force, and another limit accepted for 40 that never gets there: 17 still isn't an earlier version's
            for name, backend in (("steam", "steamos-manager"), ("helper", "helper")):
                p._power_backend = lambda backend=backend: backend
                clean(a)
                await p.set_game_goal(a, b)
                w = m._power_part(a, b, backend)["value"]
                await p.set_native_tdp(a, w)
                m._set_last(a, steam={"watts": w} if name == "steam" else {}, steam_pending={}, limits_for={}, native_asked=w, native_written=True)
                await p.set_fps_target(a, 40)
                await p.set_native_tdp(a, m._power_part(a, b, backend)["value"])
                asked = m._native_get().get(str(a))
                await p.set_fps_target(a, 50)
                p._drop_obsolete(a)
                await p.set_fps_target(a, 40)
                x = m._power_part(a, b, backend)
                Q[f"dropped_{name}"] = [asked, m._native_get().get(str(a)), x["value"], x["basis"]["why"]]
            # the same with Power Control, and its order handed over when the game opens
            m._panel_active, p._power_backend = (lambda: True), (lambda: None)

            def live(w):
                return {"own": True, "current": w, "auto": False, "fps": None}
            clean(a)
            await p.set_game_goal(a, b)
            w = m._power_part(a, b, live={"own": False})["value"]
            await p.panel_left(a, {"watts": w, "fps": None})
            await p.set_fps_target(a, 40)
            new = m._power_part(a, b, live=live(w))["value"]
            await p.set_tdp_pending(a, str(a), new, None, {"goal": b, "target": 40})
            x = m._power_part(a, b, live=live(w))
            Q["panel"] = [new, x["value"], x["basis"]["why"], ((await p.tdp_pending_now(a, live(w))).get("order") or {}).get("watts")]
            await p.set_tdp_pending(a, None, None)
            # an order an earlier version left, accepted again with the game open: retired, written and read back
            for name, last in (("alone", {}), ("applied", {"preset": b})):
                clean(a, goal_key=b, **last)
                pdc, at = p._pdc_read(), m._goal_fps(b)
                p._pdc_write({**pdc, str(a): {"key": str(a), "watts": old, "fps": None, "for": {"goal": b, "target": at, "w": old}}})
                was = m._power_part(a, b, live={"own": False})
                await p.tdp_pending_done(a, await p.tdp_pending_entry(a))
                await p.panel_left(a, {"watts": old, "fps": None})
                x = m._power_part(a, b, live=live(old))
                Q[f"panel_{name}"] = [was["value"], m._game_fps(a, b), x["value"], x["basis"]["why"], x["differs"]]
        finally:
            p._native_ok, m._panel_active, p._power_backend = ok_, (lambda: False), (lambda: "steamos-manager")
        out["watts"] = W

        # every other source of watts, one that this console can't take or that nobody can say is its own: the next one speaks. Shown,
        # asked for and handed over, the same
        async def sources():
            S, t30, at = {}, 30, m._tune_ctx(a, b)
            me, other = m.device.detect()["id"], ["external", *at[1:]]

            async def try_(name, lab=None, tune=(), rows=(), backend="steamos-manager", **last):
                clean(a, goal_key=b, fps_target=t30, **last)
                m.LAB_FILE.write_text(json.dumps({str(a): {b: lab}} if lab else {}))
                if tune:
                    m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): dict(tune)}))
                if rows:
                    m.SESSIONS.write_text(json.dumps({**json.loads(m.SESSIONS.read_text()), str(a): list(rows)}))
                kept = m.TUNE_FILE.read_bytes(), m.LAB_FILE.read_bytes()
                ev = m._game_eval(a, backend, False)
                x, pr = ev["proposal"][b]["parts"]["power"], m._load_profile(a)["presets"][b]
                S[name] = [x["value"], x["source"], [[d["source"], d["value"], d["why"]] for d in x.get("dropped") or []]]
                if pr.get("tdp_tuned") and x["source"] in ("local", "estimate") and x["why"] != "lab" and pr["tdp_w"] != x["value"]:
                    S[name].append(["profile says", pr["tdp_w"]])
                if x["blocked"] == "player_limit":
                    return x
                offered = "power" in next((y["parts"] for y in ev["state"]["actions"] if y["id"] == "optimize"), [])
                if x["value"] is None:
                    same = not offered and m._proposed_watts(a, b) is None
                else:  # as the panel does: what's shown is asked for, noted, and still what waits when the game opens
                    same = m._proposed_watts(a, b) == x["value"] and (not x["differs"] or offered)
                    if x["differs"]:
                        same = same and await p.set_native_tdp(a, x["value"], {"goal": b, "target": t30, "w": x["value"]})
                        note = m._get_last(a)["limits_for"]["watts"]
                        p._drop_obsolete(a)
                        same = same and [m._native_get().get(str(a)), note["w"]] == [x["value"]] * 2
                S[name].append(bool(same))
                if (m.TUNE_FILE.read_bytes(), m.LAB_FILE.read_bytes()) != kept:
                    S[name].append("its file changed")
                return x

            def key(fps, ctx=at):
                return m._tune_key(b, fps, ctx)
            ok_ = p._native_ok
            p._native_ok = lambda: True
            try:
                here_ = {"place": [me, "own", None], "at": 1}
                await try_("none")
                await try_("lab", lab={"best": 28, "target": t30})
                await try_("lab_good", lab={"best": 11, "target": t30})
                alien = "steam_deck_lcd" if me == "rog_ally_x" else "rog_ally_x"
                await try_("lab_other", lab={"best": 28, "target": t30, "device": alien})
                await try_("lab_other_fits", lab={"best": 14, "target": t30, "device": alien})
                await try_("lab_same", lab={"best": 11, "target": t30, "device": me})
                await try_("place_other", tune={key(t30): {"watts": 11, "place": [alien, "own", None]}})
                for name, where in (("place_none", [None, "own", None]), ("place_empty", []), ("place_text", "own"), ("place_dict", {"device": me})):
                    await try_(name, tune={key(t30): {"watts": 11, "place": where}})
                await try_("own", tune={key(t30): {"watts": 28, **here_}})
                await try_("own_good", tune={key(t30): {"watts": 11, **here_}})
                await try_("own_then_lab", lab={"best": 11, "target": t30}, tune={key(t30): {"watts": 28, "new": ["watts"], "dir": "up", **here_}})
                S["not_new"] = m._tune_get(a, b).get("new")
                await try_("elsewhere", tune={key(t30, other): {"watts": 28, **here_}})
                await try_("elsewhere_margin", tune={key(t30, other): {"watts": 11, "lowered": [28], **here_}})
                await try_("higher", tune={key(60): {"watts": 28, **here_}})
                await try_("older", tune={f"{b}@30": {"watts": 28}})
                await try_("older_good", tune={f"{b}@30": {"watts": 11}})
                await try_("older_higher", tune={f"{b}@60": {"watts": 28, "lowered": [29]}})
                await try_("nameless", tune={key(t30): {"watts": 11}})
                await try_("graphics_stay", tune={key(t30): {"watts": 28, "gfx": {"A/B": "1"}, **here_}})
                S["graphics_stay"].append(m._tune_get(a, b).get("gfx"))
                clean(a, goal_key=b, fps_target=t30)  # something learned here over an estimate: what's written down is sound too
                m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): {key(60): {"watts": 28, **here_}}}))
                m._update_tune(a, b, lambda x: x.update(gfx={"A/B": "1"}, place=here_["place"]), t30, at)
                S["learned_over"] = {"value": m._power_part(a, b, "steamos-manager")["value"], "kept": m._load_tune()[str(a)][key(60)]["watts"]}
                # a vote on top of watts nobody can answer for: it doesn't vouch for them, nor does a floor that can't be stay
                clean(a, goal_key=b, fps_target=t30)
                m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): {key(t30): {"watts": 28, "floor": 28, "lowered": [30], "at": 1}}}))
                m._update_tune(a, b, lambda x: x.update(votes=[{"kind": "ok"}], place=here_["place"]), t30, at)
                S["vouched"] = [m._power_part(a, b, "steamos-manager")["value"], m._load_tune()[str(a)][key(t30)].get("floor")]
                # graphics offered at another target and never accepted, with watts that may not be: what there was before them
                clean(a, goal_key=b, fps_target=50)
                m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): {f"{b}@60": {"watts": 28, "gfx": {"A/B": "High"}, "new": ["A/B"], "raised": ["A/B"], "dir": "up",
                                                                                            "unspent": {"as": ["1", b, 60], "was": {"gfx": {"A/B": "Low"}, "watts": 28}}}}}))
                x = m._tune_get(a, b)
                S["never_accepted"] = [x.get("gfx"), x.get("new"), x.get("watts")]
                # a profile the plugin ships here, under the least of the range: left in force, or waiting
                lo = m.device.detect()["tdp_range"][0] - 1
                ship(half, {"bateria": {"target_fps": 60, "tdp_w": lo}}, device=me)
                for name, last in (("least_on", {"preset": b, "steam": {"watts": lo}}), ("least_waits", {"steam_pending": {"watts": lo}, "limits_for": {"watts": {"goal": b, "target": m._goal_fps(b), "w": lo}}})):
                    clean(half, goal_key=b, **last)
                    has(half, lo)
                    x = m._power_part(half, b, "steamos-manager")
                    p._drop_obsolete(half)
                    S[name] = [x["value"] == lo, (x.get("basis") or {}).get("why"), x["differs"], m._native_get().get(str(half)) == lo]
                clean(half, goal_key=b)
                S["least_gone"] = m._power_part(half, b, "steamos-manager")["value"]
                rows = [{"at": "2026-12-20 10:00", "min": 20, "fps": 30, "goal": b, "target": 30, "limit": w, "ctx0": {"where": {"device": me, "screen": "own"}}} for w in (28, 35)]
                await try_("played", tune={key(t30): {"watts": 33, **here_}}, rows=rows)
                await try_("played_elsewhere", tune={key(t30): {"watts": 33, **here_}}, rows=[{**r_, "ctx0": {"where": {"device": "another", "screen": "own"}}} for r_ in rows])
                # the player's own, whatever it is, isn't judged nor touched
                x = await try_("theirs", lab={"best": 28, "target": t30}, steam={"watts": 29}, steam_player={"watts": True})
                S["theirs"] = [x["value"], x["blocked"], x["now"]]
                x = await try_("theirs_lab_other", lab={"best": 14, "target": t30, "device": alien}, steam={"watts": 29}, steam_player={"watts": True})
                S["theirs_lab_other"] = [x["value"], x["blocked"], x["now"]]
                # updating: accepted from one of these, and it waits
                for name, w in (("order", 28), ("order_good", 11)):
                    for what in ("lab", "tune", "lab_other", "lab_same"):
                        clean(a, goal_key=b, fps_target=t30, steam_pending={"watts": w}, limits_for={"watts": {"goal": b, "target": t30, "w": w}})
                        has(a, w)
                        m.LAB_FILE.write_text(json.dumps({str(a): {b: {"best": w, "target": t30, **({"device": alien if what == "lab_other" else me} if what != "lab" else {})}}} if "lab" in what else {}))
                        if what == "tune":
                            m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): {f"{b}@30": {"watts": w}}}))
                        p._drop_obsolete(a)
                        S[f"{name}_{what}"] = m._native_get().get(str(a))
            finally:
                p._native_ok = ok_
                m.LAB_FILE.write_text("{}")
                clean(a)
            return S
        lab_was = m.LAB_FILE.read_bytes() if m.LAB_FILE.exists() else None
        out["sources"] = await sources()

        # a console nobody knows
        odd = m.device.build({"product_name": "Made-up"}, tempfile.mkdtemp())
        m.device.detect = lambda *_: json.loads(json.dumps(odd))
        U = out["unknown"] = {"matrix": await matrix()}
        som = m._som_get
        for name, rng in (("sources", (None, None)), ("sources_range", (5, 25))):  # what the system says it takes, if it says
            m._som_get = lambda prop="TdpLimit", rng=rng: {"TdpLimitMin": rng[0], "TdpLimitMax": rng[1]}.get(prop)
            m._SYS_RANGE["at"] = -1e9
            U[name] = await sources()
        m._som_get = som
        m._SYS_RANGE["at"] = -1e9
        clean(a, goal_key=b, steam={"watts": 12})
        has(a, 12)
        U["other_limit"] = [(await said(a, b))[1], m._native_get().get(str(a))]
        clean(plain, goal_key=b, preset=b, steam={"watts": 12})
        has(plain, 12)
        U["kept"] = await said(plain, b)
        m._update_tune(a, b, lambda x: x.update(watts=11, place=["generic", "own", None]), m._game_fps(a, b))
        U["learned"] = (await said(a, b))[1:4]
        m._update_tune(a, b, lambda x: x.update(watts=20), 60)
        m._update_tune(a, b, lambda x: x.pop("watts"), m._game_fps(a, b))
        U["scaled"] = m._scale_watts(20, 60, 30)
        ev = m._game_eval(a, p._power_backend(), False)
        U["caps"] = {k: ev["caps"][k]["status"] for k in ("power", "fps_limit")}
        for name, rng in (("range", (5, 25)), ("no_range", None)):  # what the system says is what counts
            p._power_range = lambda rng=rng: rng
            p._sessions = {a: {"preset": b, "live_warn": {"target": m._game_fps(a, b)}}}
            m._set_last(a, steam={"watts": 25})
            has(a, 25)
            U[name] = p._live_info(a)["nolimit"]
        p._sessions = {}
    finally:
        m.PROFILES_DIR, m.device.detect, m._panel_active, p._power_backend, m._screen_now, m._plugged_now, p._power_range = olds
        for i in (a, plain, half, ai):
            clean(i)
        shutil.rmtree(dir_)
        if lab_was is not None:
            m.LAB_FILE.write_bytes(lab_was)
        for f, raw in kept_.items():
            f.unlink(missing_ok=True) if raw is None else f.write_bytes(raw)
    return out


async def effective_column(p, FILES):
    """The "Optimal" column, the preview and what's written, for every kind of proposal: one and the same, and learning's reference is
    another thing."""
    a, u = IDS["INI"], IDS["Unreal"]
    olds, dir_ = (m.PROFILES_DIR, m._game_running, m._screen_now, m._plugged_now), Path(tempfile.mkdtemp())
    m.PROFILES_DIR, m._game_running, m._screen_now, m._plugged_now = dir_, (lambda *_: False), (lambda: "own"), (lambda: False)
    f, g, out = FILES["INI"], "calidad", {}
    stores = [m._last_file(a), m._last_file(u), m.SESSIONS, m.TUNE_FILE, FILES["INI"], FILES["Unreal"], *(d / f"{i}.json" for i in (a, u) for d in (m.CAPTURES_DIR, m.OVERRIDES_DIR))]
    was = {x: x.read_bytes() if x.exists() else None for x in stores}
    levels = {"0": "Bajo", "1": "Medio", "2": "Alto", "3": "Ultra"}
    names = [f"Video/{k}Quality" for k in ("Shadow", "Foliage", "Reflection", "Texture")]
    spec = {**(m._load_profile(a) or {})["capture"], "format": "ini", "keys": [*names, "Video/ShadowQuality2"]}
    body = "[Video]\nShadowQuality=3\nFoliageQuality=0\nReflectionQuality=3\nTextureQuality=2\nShadowQuality2=0\n"

    def entry(k, v, label=None):
        return {"file": spec["file"], "format": "ini", "key": k, "value": v, "label": label or k, "options": levels}

    def ship(files, balanced=None, **extra):
        (dir_ / f"{a}.json").write_text(json.dumps({"appid": a, "device": "rog_ally_x", "provenance": {"source": "bundled"}, "adapter_verified": True, "capture": spec, "presets": {
            g: {"target_fps": 45, "tdp_w": 28, "files": files}, **({"equilibrado": {"target_fps": 60, "tdp_w": 25, "measured": {"fps": 60, "watts": 25}, "files": balanced}} if balanced else {})}, **extra}))

    def reset(i=a, text=body):
        for x in (m._last_file(i), m.CAPTURES_DIR / f"{i}.json", m.OVERRIDES_DIR / f"{i}.json"):
            x.unlink(missing_ok=True)
        forget(i)
        m.SESSIONS.write_text("{}")
        if text is not None:
            FILES["INI"].write_text(text)
        m._set_last(i, goal_key=g)

    async def look(name, i=a, goal=g):
        path = FILES["INI"] if i == a else FILES["Unreal"]
        start = path.read_bytes()
        reference = m._optimal_table(i, goal, False)
        t, G = await p.get_optimal(i, goal), await p.get_game(i)
        rows = [d for d in G["diffs"].get(goal) or [] if not d.get("manual")]
        sets = set((m._get_last(i) or {}).get("game_sets") or [])
        entries = [c for c in ((G["profile"]["presets"].get(goal) or {}).get("files") or []) if m._gkey(c) not in sets]
        want = {m._gkey(c): c["value"] for c in entries}
        same = [{(x["label"], x["yours_text"], x["optimal_text"], x["ok"]) for x in t["rows"]} == {(d["label"], d["now"], d["new"], not d["changed"]) for d in rows},
                {k: v for x in t["rows"] for k, v in x["values"].items()} == want, path.read_bytes() == start]
        r = await p.apply_graphics(i, goal, G["proposals"].get(goal))
        text = path.read_text()
        got = {m._gkey(c): m.GETTERS["ini"](m._read_raw(m._expand(c["file"], i)).replace("\r\n", "\n"), c["key"]) for c in entries}
        # what each row promised, read back from the file and said with the menu's words here, not by whoever made the row
        told = {x["label"]: x["optimal_text"] for x in t["rows"]}
        read = {}
        for c in entries:
            v = got[m._gkey(c)]
            read.setdefault(c["label"], []).append((c.get("options") or {}).get(str(v), v))
        after = await p.get_optimal(i, goal)
        out[name] = {"same": same, "applied": [r.get("ok"), t["can_apply"]], "wrote": bool(r.get("ok")) and all(m._same(got[k], v) for k, v in want.items()),
                     "untouched_file": path.read_bytes() == start, "file": {k: m.GETTERS["ini"](text, k) for k in names} if i == a else None, "promised": {k: [told.get(k), list(dict.fromkeys(v))] for k, v in read.items()}, "shown_after": [[x["label"], x["yours_text"], x["optimal_text"]] for x in after["rows"]], "left_to_do": after["to_change"] if r.get("ok") else None, "rows": [[x["key"], x["yours_text"], x["optimal_text"], x["ok"]] for x in t["rows"]],
                     "not_applied": [x["key"] for x in t["not_applied"]], "unknown": len(t["unknown"]),
                     "reference": {x["key"]: str(x["optimal"]) for x in reference["rows"]}, "counts": [t["known"], t["to_change"], t["total"]]}
    try:
        two = [entry(names[0], "2"), entry(names[1], "2")]
        reset()
        ship(two)
        await look("verified")
        reset()
        ship([entry(names[0], "2", "Sombras"), entry("Video/ShadowQuality2", "1", "Sombras")])
        await look("one_label_two_values")
        reset(text=body.replace("ShadowQuality=3", "ShadowQuality=2"))
        ship([entry(names[0], "2", "Sombras"), entry("Video/ShadowQuality2", "2", "Sombras")])
        await look("mirrors_apart")
        reset()
        ship(two, not_in_menu=[names[2]])
        await look("hidden")
        reset()
        ship(two)
        m.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        (m.CAPTURES_DIR / f"{a}.json").write_text(json.dumps({g: {"files": [entry(names[0], "0"), entry(names[3], "3")], "captured_at": "2026-12-01"}}))
        await look("captured")
        reset()
        await p.set_override(a, g, names[0], "0")
        await look("edited")
        reset()
        m._update_tune(a, g, lambda x: x.update(gfx={names[1]: "3", names[2]: "1"}, new=[names[1]], place=[m.device.detect()["id"], "own", None]))
        await look("learned")
        reset()
        ship(two, [entry(names[0], "1"), entry(names[1], "0")])
        await p.set_fps_target(a, 60)
        await look("borrowed")
        reset()
        ship(two, adapter_verified=False)
        await look("not_checked")
        reset(text=body.replace("ReflectionQuality=3", "ReflectionQuality=High"))
        ship(two)
        await look("left_out")  # it could tell, and the profile doesn't write it
        reset()
        ship(two)
        m._set_last(a, game_sets=[m._gkey(entry(names[1], "2"))])
        await look("the_game_sets_it")
        reset()
        ship([entry(names[0], "1", "Sombras"), entry("Video/ShadowQuality2", "1", "Sombras")])
        m._set_last(a, game_sets=[m._gkey(entry("Video/ShadowQuality2", "1"))])
        await look("the_game_sets_one_of_two")
        # one key in two files, each with its own value
        second = f.with_name("second.ini")
        second.write_text("[Video]\nShadowQuality=0\n")
        reset()
        ship([entry(names[0], "1", "Sombras"), {**entry(names[0], "2", "Sombras"), "file": str(spec["file"]).replace(f.name, second.name)}])
        await look("two_files")
        second.unlink()
        reset(text=body + "DisableBlur=0\nMotionBlur=1\n")
        yes = {"0": "No", "1": "Sí"}
        ship([{**entry("Video/MotionBlur", "0", "Desenfoque"), "options": yes}, {**entry("Video/DisableBlur", "1", "Desenfoque"), "options": yes}])
        await look("opposite_switches")
        reset(text=body + "DisableBlur=0\nMotionBlur=1\n")
        ship([{**entry("Video/DisableBlur", "1", "Desenfoque"), "options": yes}, {**entry("Video/MotionBlur", "0", "Desenfoque"), "options": yes}])
        await look("opposite_switches_turned")
        # how much is drawn as a fraction, a width with that label, and a size the game sets half of
        for name, k, label, start, v in (("fraction", "ResolutionScale", "Resolución (escala)", "1.0", "0.67"), ("a_width", "ResolutionWidth", "Resolución interna", "1280", "1920")):
            reset(text=body + f"{k}={start}\n")
            ship([{**entry(f"Video/{k}", v, label), "options": {}}])
            await look(name)
        reset(text=body + "ResolutionWidth=1280\nResolutionHeight=720\n")
        size = [{**entry(f"Video/Resolution{k}", v, "Resolución"), "options": {}} for k, v in (("Width", "1920"), ("Height", "1080"))]
        ship(size)
        m._set_last(a, game_sets=[m._gkey(size[1])])
        await look("half_a_size")
        # sizes: each width with its own height, whatever the others say
        S = out["sizes"] = {}
        gs, second = "Video/", f.with_name("second.ini")

        async def sized(name, start, want, theirs=(), other=None):
            """start, want: {key: value}. → [now, new, to do] as the preview and the answer say, [now, new] read from the file, what's left"""
            reset(text=body + "".join(f"{k}={v}\n" for k, v in start.items()))
            fs = [{**entry(gs + k, v, "Resolución"), "options": {}} for k, v in want.items()]
            if other:
                second.write_text("[Video]\n" + "".join(f"{k}={v}\n" for k, v in other[0].items()))
                fs += [{**entry(gs + k, v, "Resolución"), "options": {}, "file": str(spec["file"]).replace(f.name, second.name)} for k, v in other[1].items()]
            ship(fs)
            m._set_last(a, game_sets=[m._gkey(x) for x in fs if x["key"][len(gs):] in theirs])
            G, t = await p.get_game(a), await p.get_optimal(a, g)
            row = next(d for d in G["diffs"][g] if d["label"] == "Resolución")
            col = next(x for x in t["rows"] if x["label"] == "Resolución")
            r_ = await p.apply_graphics(a, g, G["proposals"].get(g))
            got = {k: m.GETTERS["ini"](f.read_text(), gs + k) for k in {**start, **want}}
            if other:
                got = [got, {k: m.GETTERS["ini"](second.read_text(), gs + k) for k in other[1]}]
            after = await p.get_optimal(a, g)
            S[name] = {"row": [row["now"], row["new"], row["changed"]], "same": [col["yours_text"], col["optimal_text"], not col["ok"]] == [row["now"], row["new"], row["changed"]],
                       "ok": r_.get("ok"), "file": got, "after": [[x["yours_text"], x["ok"]] for x in after["rows"] if x["label"] == "Resolución"][0]}
            second.unlink(missing_ok=True)
        X, Y, LX, LY = "ResolutionSizeX", "ResolutionSizeY", "LastUserConfirmedResolutionSizeX", "LastUserConfirmedResolutionSizeY"
        full = {X: "1920", Y: "1080", LX: "1920", LY: "1080"}
        await sized("one_of_a_pair", {**full, LX: "1600"}, full)
        await sized("turned", {X: "1080", Y: "1920"}, {X: "1920", Y: "1080"})
        await sized("as_it_is", full, full)
        await sized("crossed", {X: "1920", Y: "720", LX: "1280", LY: "1080"}, full)
        await sized("only_the_width", {X: "1280", Y: "720"}, {X: "1920"})
        await sized("not_there", {X: "1920"}, {X: "1920", Y: "1080"})
        await sized("the_games_height", {X: "1280", Y: "720"}, {X: "1920", Y: "1080"}, theirs=(Y,))
        await sized("the_games_pair", {**full, X: "1280", LX: "1600", LY: "900"}, full, theirs=(LX, LY))
        await sized("all_the_games", {X: "1280", Y: "720"}, {X: "1920", Y: "1080"}, theirs=(X, Y))
        await sized("no_axis", {"ResolutionIndex": "3"}, {"ResolutionIndex": "5"})
        await sized("no_axis_besides", {X: "1920", Y: "1080", "ResolutionIndex": "3"}, {X: "1920", Y: "1080", "ResolutionIndex": "5"})
        await sized("both_in_one", {"ScreenResolution": "1280x720"}, {"ScreenResolution": "1920x1080"})
        await sized("two_files", {X: "1920", Y: "1080"}, {X: "1920", Y: "1080"}, other=({X: "1280", Y: "720"}, {X: "1920", Y: "1080"}))
        def pairs(fmt, *keys):
            it = [({"file": "x", "format": fmt, "key": k, "value": v}, v) for k, v in keys]
            return m._sizes_text(it, [])[0]
        S["names"] = [pairs("reg", ("Software\\Heights\\Game|Screenmanager Resolution Width_h182942802", "1280"), ("Software\\Heights\\Game|Screenmanager Resolution Height_h2627697771", "720")),
                      pairs("reg", ("Software\\A|ScreenWidth", "1920"), ("Software\\A|ScreenHeight", "1080"), ("Software\\B|ScreenWidth", "1280"), ("Software\\B|ScreenHeight", "720")),
                      pairs("vdf", ("setting.defaultresheight", "1080"), ("setting.defaultres", "1920")), pairs("kv", ("res_w", "1920"), ("res_h", "1080")),
                      pairs("kv", ("VerticalResolution", "1080"), ("HorizontalResolution", "1920")), pairs("json", ("video.resolution.width", "1920"), ("video.resolution.height", "1080")),
                      pairs("json", ("a.width", "1920"), ("b.height", "1080")), pairs("kv", ("ResolutionPreset", "7"))]
        # automatic: no profile, words in an INI and a JSON's, and Unreal's groups said twice
        (dir_ / f"{a}.json").unlink()
        reset(text=TEXT)
        await look("automatic")
        FILES["Unreal"].write_text(was[FILES["Unreal"]].decode())
        reset(u, None)
        await look("unreal", u)
        FILES["Unreal"].write_text(was[FILES["Unreal"]].decode() + "sg.ResolutionQuality=25\n")
        reset(u, None)
        out["unreal_before"] = [m._optimized_preset(u, g)[0]]
        r_ = await p.apply_graphics(u, g)
        text = FILES["Unreal"].read_text()
        FILES["Unreal"].write_text(re.sub(r"sg\.ResolutionQuality=\d+", "sg.ResolutionQuality=25", text))
        out["unreal_before"].append(m._optimized_preset(u, g)[0])  # everything as proposed but how much is drawn
        await look("unreal_share", u)
        out["unreal_before"].append(m._optimized_preset(u, g)[0])
        text = FILES["Unreal"].read_text()
        FILES["Unreal"].write_text(re.sub(r"sg\.ResolutionQuality=\d+", "sg.ResolutionQuality=0", text))
        out["unreal_before"].append(m._optimized_preset(u, g)[0])  # Unreal's "not set" is all of it
    finally:
        m.PROFILES_DIR, m._game_running, m._screen_now, m._plugged_now = olds
        shutil.rmtree(dir_)
        for x, raw in was.items():
            x.unlink(missing_ok=True) if raw is None else x.write_bytes(raw)
    return out


async def graphics_flow(p, a, f, spec, files, profile):
    """Asked for the FPS a lighter priority was measured at: what's shown, asked for and written, and what has to stay as it is.
    And four files that say each a thing of frame generation."""
    text, g, out = f.read_text(), "calidad", {}
    olds = m._panel_active, p._power_backend, m._screen_now, m._plugged_now, p._native_ok, m._game_running, p._power_read
    m._panel_active, p._power_backend, p._native_ok = (lambda: False), (lambda: "steamos-manager"), (lambda: True)
    m._screen_now, m._plugged_now, m._game_running = (lambda: "own"), (lambda: False), (lambda *_: False)
    p._power_read = lambda: {"current": 15, "min": 5, "max": 35}
    base = text.replace("FrameGeneration=true\n", "")
    keys = ("ShadowQuality", "FoliageQuality", "TextureQuality", "FSRMode")

    def reset(body=base, **last):
        p._sessions = {}
        for x in (m._last_file(a), m.CAPTURES_DIR / f"{a}.json", m.OVERRIDES_DIR / f"{a}.json"):
            x.unlink(missing_ok=True)
        forget(a)
        m.SESSIONS.write_text("{}")
        m.EVIDENCE.unlink(missing_ok=True)
        m._PROOFS_SEEN.clear()
        m.NATIVE_TDP.write_text("{}")
        f.write_text(body)
        m._set_last(a, goal_key=g, **last)

    def has():
        return [m.GETTERS["ini"](f.read_text(), f"Video/{k}") for k in keys]

    def would():
        pr = m._load_profile(a)["presets"][g]
        v = {c["key"]: str(c["value"]) for c in pr["files"]}
        return [v.get(f"Video/{k}") for k in keys]

    async def said():
        ev = m._game_eval(a, "steamos-manager", False)
        x = ev["proposal"][g]
        lines = [{k: y[k] for k in ("from", "goal", "fps", "why", "watts")} for y in ev["state"]["lines"] if y["code"] == "lighter"]
        return [x["ctx"][:2], would(), x["parts"]["power"]["value"], x["parts"]["power"]["confidence"], lines]
    try:
        reset()
        W = out["walk"] = {}
        for fps in (30, 40, 45, 60, 90, None):
            await p.set_fps_target(a, fps)
            W[str(fps)] = await said()
        await p.set_fps_target(a, 60)
        # shown = asked for = written, table and all; and it's still that one afterwards, there and back
        ev = m._game_eval(a, "steamos-manager", False)
        seen, table = ev["proposal"][g]["parts"]["graphics"]["value"], await p.get_optimal(a, g)
        out["table"] = {r["key"]: str(r["optimal"]) for r in table["rows"]}
        r = await p.apply_graphics(a, g, seen, {"goal": g, "target": 60})
        w = ev["proposal"][g]["parts"]["power"]["value"]
        ok = await p.set_native_tdp(a, w, {"goal": g, "target": 60, "w": w})
        out["applied"] = [r.get("ok"), ok, has(), m._native_get().get(str(a)), (await said())[1:3], m._get_last(a)["goal_key"], m._game_fps(a, g)]
        d = json.loads(profile.read_text())
        kept = json.dumps(d)
        d["presets"]["equilibrado"].pop("measured")
        profile.write_text(json.dumps(d))
        out["profile_later"] = [would(), (await said())[4]]  # in use: what the profile says of it later doesn't move it
        profile.write_text(kept)
        await p.set_fps_target(a, 45)
        out["there"] = would()
        await p.set_fps_target(a, 60)
        out["and_back"] = would()
        m._update_tune(a, g, lambda x: x.update(gfx={"Video/FoliageQuality": "1"}, place=[m.device.detect()["id"], "own", None]), 60)
        out["learned_on_it"] = [would(), (await said())[4]]
        # the queue, with the game open: what was accepted is what's written once it closes
        reset(fps_target=60)
        m._game_running = lambda *_: True
        q = await p.queue_graphics(a, g, m._proposal(m._load_profile(a), g), {"goal": g, "target": 60})
        m._game_running = lambda *_: False
        await p._apply_queued(a, g)
        out["queued"] = [q, has()]
        # what stays
        S = out["stays"] = {}
        for name, last in {"applied": {"preset": g, "fps_cap": 60}, "applied_unsaid": {"preset": g}, "applied_at_45": {"preset": g, "fps_cap": 45},
                           "waits": {"gfx_pending": g, "gfx_for": {"goal": g, "target": 60}}, "waits_other": {"gfx_pending": g, "gfx_for": {"goal": g, "target": 45}}}.items():
            reset(fps_target=60, **last)
            S[name] = would()
        # in use from before it was noted: there and back, by target, by priority, and when the player moves Steam's slider
        async def optimize(goal):
            now = m._load_profile(a)["presets"][goal]
            fps = m._game_fps(a, goal)
            await p.set_fps_cap(a, fps)  # (the limit first: what says at what target it was goes with it)
            r_ = await p.apply_graphics(a, goal, m._proposal({"presets": {goal: now}}, goal))
            return r_.get("ok")
        old = {"preset": g, "fps_cap": 60, "steam": {"fps": 60, "watts": 30}}
        reset(fps_target=60, **old)
        await p.set_fps_target(a, 45)
        S["by_target"] = [await optimize(g)]
        await p.set_fps_target(a, 60)
        S["by_target"].append(would())
        reset(fps_target=60, **old)
        await p.set_game_goal(a, "bateria")
        S["by_priority"] = [await optimize("bateria")]
        await p.set_game_goal(a, g)
        S["by_priority"].append(would())
        reset(fps_target=60, preset=g, steam={"fps": 50}, steam_player={"fps": True})
        S["by_slider"] = would()
        # in use from before, and only an old session says so: the history lets go of it, and it stays
        reset(base.replace("ShadowQuality=3", "ShadowQuality=0"), fps_target=60, preset="bateria", gfx_from={"bateria@60": {"from": "bateria", "device": m.device.detect()["id"]}})
        m.SESSIONS.write_text(json.dumps({str(a): [{"at": "2026-12-01 10:00", "min": 20, "fps": 60, "goal": g, "target": 60, "preset": g}]}))
        S["by_history"] = [would()]
        fake_session(p, a, 60, 58, 90, 20)
        await close(p, a)
        m.SESSIONS.write_text(json.dumps({str(a): json.loads(m.SESSIONS.read_text())[str(a)][1:]}))
        S["by_history"].append(would())
        # applied, played, and put back: it's as if it had never been
        reset(fps_target=60)
        await p.apply_graphics(a, g)
        m._set_last(a, fps_cap=60, steam={"fps": 60, "watts": 25})
        fake_session(p, a, 60, 58, 90, 20)
        await close(p, a)
        rows = json.loads(m.SESSIONS.read_text())[str(a)]
        r = await p.restore_last(a)
        out["restored"] = [r.get("ok"), rows[-1].get("gfx_of"), would()]
        # an improvement offered before frame generation was looked at is still taken back by a session that doesn't hold
        def rec_(fg):
            c = {"goal": g, "target": 60, "fps_limit": {"value": 60}, "plugged": False, "power": {"source": "steam", "limit": None, "auto": False}, "watts_on": 20, "version": "1",
                 "where": {"device": "x", "screen": "own", "size": [1920, 1080]}, "gfx": {"state": "confirmed", "print": "p"}, **({"fg": fg} if fg else {})}
            return {"build": "1", "ctx0": c, "ctx1": c, "perf": {"state": "below"}}
        out["taken_back"] = []
        for fg in (None, "off", "on"):
            gt = {"new": ["A"], "gfx": {"A": "2"}, "unspent": {"as": m.evidence.same_config(rec_(None), plug=False, build=False), "was": {"gfx": {"A": "1"}}}}
            out["taken_back"].append([m._withdraw_spend(gt, rec_(fg)), gt["gfx"]["A"]])
        # a write that fails, and a queue that's called off, leave nothing noted
        reset(fps_target=60)
        real = m._commit
        m._commit = lambda *k, **kw: (_ for _ in ()).throw(m.filesafe.Failed("space"))
        try:
            r = await p.apply_graphics(a, g)
        finally:
            m._commit = real
        out["failed"] = [r.get("ok"), m._get_last(a).get("gfx_from")]
        m._game_running = lambda *_: True
        await p.queue_graphics(a, g, None, {"goal": g, "target": 60})
        waits = [would(), m._get_last(a)["gfx_for"].get("like")]
        await p.queue_graphics(a, None)
        m._game_running = lambda *_: False
        out["called_off"] = [waits, m._get_last(a).get("gfx_from"), m._get_last(a).get("gfx_for")]
        # what Balanced may be raised to is Quality's own, not what Quality starts from
        def column():
            return {r_["key"]: str(r_["optimal"]) for r_ in m._optimal_table(a, g, False)["rows"]}
        top, starts = column(), {r_["key"]: str(r_["optimal"]) for r_ in m._effective_table(a, g)["rows"]}
        await p.set_fps_target(a, 45)
        out["ceiling"] = [top == column(), {k: starts[k] for k in top if k in starts} == top]
        reset(fps_target=60)
        m._update_tune(a, g, lambda x: x.update(gfx={"Video/ShadowQuality": "0"}, place=[m.device.detect()["id"], "own", None]), 60)
        S["learned"] = would()
        reset(fps_target=60)
        m.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        (m.CAPTURES_DIR / f"{a}.json").write_text(json.dumps({g: {"files": files("3", "3", "3", "0"), "captured_at": "2026-12-01"}}))
        S["captured"] = would()
        reset(fps_target=60)
        await p.set_override(a, g, "Video/ShadowQuality", "3")
        S["edited"] = [would(), (await said())[3:]]
        reset(base.replace("FSRMode=0\n", ""), fps_target=60)
        S["cant_be_written"] = would()
        reset(fps_target=60)
        d = json.loads(kept)
        d["presets"]["equilibrado"].pop("measured")
        d["presets"]["bateria"].pop("measured")
        profile.write_text(json.dumps(d))
        S["not_measured"] = would()
        d.pop("provenance")
        for pr in d["presets"].values():
            pr.pop("target_fps"), pr.pop("tdp_w")
        profile.write_text(json.dumps(d))
        for fps in (30, 40, 60, 90):  # a game with nobody's word on its FPS
            await p.set_fps_target(a, fps)
            S[f"no_reference_{fps}"] = would()
        profile.write_text(kept)
        # frame generation
        F = out["fg"] = {}
        for name, line in (("none", ""), ("off", "FrameGeneration=false\n"), ("on", "FrameGeneration=true\n"), ("ambiguous", "FrameGeneration=Auto\n")):
            reset(base + line)
            await p.apply_graphics(a, g)
            m._set_last(a, fps_target=45)
            w = m._power_part(a, g, "steamos-manager")["value"]
            m._set_last(a, steam={"watts": w, "fps": 45}, fps_cap=45)
            m.NATIVE_TDP.write_text(json.dumps({str(a): w}))
            p._power_read = lambda w=w: {"current": w, "min": 5, "max": 35}
            for _ in range(2):  # smooth, at the target and with room to spare
                fake_session(p, a, 45, 44, 50, 14)
                rec = await close(p, a)
            ev = (await p.game_status(a))["eval"]
            t = m._tune_get(a, g)
            F[name] = {"state": m._fg_now(a), "shown": rec["fps"], "session": [rec["perf"]["state"], rec["ev"]["fps"]["why"], rec["ev"]["power"]["why"]], "verdict": [ev["perf"]["verdict"], ev["perf"]["evidence"]],
                       "votes": len(t.get("votes") or []), "learned": [t.get("watts"), t.get("gfx")], "proofs": len((m._proofs().get(str(a)) or {})), "written": "FrameGeneration" in f.read_text() and f.read_text().count(line) or line == "",
                       "why": [ev["state"]["code"], [x.get("why") for x in ev["state"]["lines"] if x["code"] == "not_checked"]], "trial": (p._trial_offer(a) or {}).get("why")}
            if name in ("none", "off"):  # what was proven stays with how it was played
                for then, body in (("none", ""), ("off", "FrameGeneration=false\n"), ("on", "FrameGeneration=true\n")):
                    now = f.read_text()
                    f.write_text(now.replace(line, "") + body)
                    F[name][f"then_{then}"] = m._game_eval(a, "steamos-manager", False)["perf"]["verdict"]
                    f.write_text(now)
        # a file under what the profile says in what nobody can answer for: textures, and frame generation by its switch or an option
        async def raised(body, ups=("1", "2"), extra=()):
            d = json.loads(kept)
            for goal, texture, up in ((g, "3", ups[0]), ("equilibrado", "2", ups[1])):
                fs = files("2" if goal == g else "1", "2", texture, up)
                fs[3]["options"] = {"0": "No", "1": "Calidad", "2": "Equilibrado", "3": "Rendimiento", "4": "FSR 3 + Frame Generation"}
                d["presets"][goal]["files"] = fs + [{"file": spec["file"], "format": "ini", "key": k, "value": v, "label": k, "options": {"0": "No", "1": "Sí"}} for k, v in extra]
            profile.write_text(json.dumps(d))
            reset(body, fps_target=60)
            ev = m._game_eval(a, "steamos-manager", False)
            pr, x = m._load_profile(a)["presets"][g], ev["proposal"][g]["parts"]
            table = {r_["key"]: str(r_["optimal"]) for r_ in (await p.get_optimal(a, g))["rows"]}
            lines = [[y["from"], y["why"]] for y in ev["state"]["lines"] if y["code"] == "lighter"]
            r_ = await p.apply_graphics(a, g, x["graphics"]["value"], {"goal": g, "target": 60})
            wrote = {k: m.GETTERS["ini"](f.read_text(), k) for k in spec["keys"]}
            asked = {c["key"]: str(c["value"]) for c in pr["files"]}
            return {"asked": would(), "keys": sorted(k for k in asked if "Frame" in k), "text": (pr.get("settings") or {}).get("TextureQuality"), "power": [x["power"]["value"], x["power"]["confidence"]], "why": lines, "ok": r_.get("ok"),
                    "same": all(str(wrote[k]) == v for k, v in asked.items() if k in wrote) and all(asked.get(k) == v for k, v in table.items()),
                    "file": has() + [m._fg_now(a)], "after": m._game_eval(a, "steamos-manager", False)["config"]["graphics"]["matches"]}
        low = base.replace("TextureQuality=2", "TextureQuality=0")
        X = out["raises"] = {"textures": await raised(low)}
        X["switch"] = await raised(low + "FrameGeneration=0\n", extra=(("Video/FrameGeneration", "1"),))
        X["option"] = await raised(base, ups=("1", "4"))
        X["both_options"] = await raised(base, ups=("4", "4"))
        X["switched_on_by_player"] = await raised(base + "FrameGeneration=1\n")
        # the player's own value for it, set here, is theirs
        profile.write_text(json.dumps({**json.loads(kept), "presets": {**json.loads(kept)["presets"], g: {**json.loads(kept)["presets"][g], "files": files("2", "2", "2", "1") + [
            {"file": spec["file"], "format": "ini", "key": "Video/FrameGeneration", "value": "0", "label": "FG", "options": {"0": "No", "1": "Sí"}}]}}}))
        reset(base + "FrameGeneration=0\n", fps_target=45)
        await p.set_override(a, g, "Video/FrameGeneration", "1")
        X["edited"] = [str(c["value"]) for c in m._load_profile(a)["presets"][g]["files"] if "Frame" in c["key"]]
        profile.write_text(kept)
        # an option that comes with it: read though it isn't written, and never brought in by what was learned
        menu, me = {"1": "Quality", "4": "FSR 3 + Frame Generation"}, m.device.detect()["id"]
        K, twin = "Graphics/Upscaler", "Graphics/UpscalerCopy"
        cap = {**spec, "keys": ["Video/ShadowQuality", K, twin]}

        def option(v, extra=(), other=None):
            up = lambda x: {"file": spec["file"], "format": "ini", "key": K, "value": x, "label": "Upscaler", "options": menu}
            shadow = files("2", "2", "2", "1")[:1]
            profile.write_text(json.dumps({"appid": a, "device": me, "provenance": {"source": "bundled"}, "adapter_verified": True, "capture": cap, "presets": {
                g: {"target_fps": 45, "tdp_w": 14, "files": [*shadow, up(v), *extra]}, **({"bateria": {"files": [*shadow, up(other)]}} if other else {})}}))

        def opened(v, more=""):
            reset(f"[Video]\nResolutionWidth=1920\nResolutionHeight=1080\nShadowQuality=3\n[Graphics]\nUpscaler={v}\n{more}")

        async def twice():
            m._set_last(a, fps_target=45)
            w = m._power_part(a, g, "steamos-manager")["value"]
            m._set_last(a, steam={"watts": w, "fps": 45}, fps_cap=45)
            m.NATIVE_TDP.write_text(json.dumps({str(a): w}))
            p._power_read = lambda w=w: {"current": w, "min": 3, "max": 35}
            for _ in range(2):
                fake_session(p, a, 45, 44, 50, 13)
                rec = await close(p, a)
            t_ = m._tune_get(a, g)
            ev = (await p.game_status(a))["eval"]["perf"]
            return [rec["ev"]["fps"]["why"], ev["verdict"], ev["evidence"], len(t_.get("votes") or []), bool(t_.get("gfx") or t_.get("watts")), len(m._proofs().get(str(a)) or {})]
        O = out["option"] = {}
        for name, v, other in (("only_entry", "4", None), ("another_says_it", "4", "1")):
            option(v, other=other)
            opened("4")
            pr = m._load_profile(a)["presets"][g]
            r_ = await p.apply_graphics(a, g)
            O[name] = [m._fg_now(a), m._fg_now(a, m._load_profile(a)), [c["key"] for c in pr["files"] if c["key"] == K], r_.get("ok"), m.GETTERS["ini"](f.read_text(), K), await twice()]
        option("1")
        opened("1")
        O["without_it"] = [m._fg_now(a), (await p.apply_graphics(a, g)).get("ok"), await twice()]
        ctx, there = m._tune_ctx(a, g), {"place": [me, "own", None], "at": 1}
        learned = {"gfx": {K: 4}, "new": [K], "dir": "up", "raised": [K], **there}
        copy = {"file": spec["file"], "format": "ini", "key": twin, "value": "1", "label": "Upscaler"}
        for name, tune, extra in (
                ("own", {m._tune_key(g, 45, ctx): learned}, ()), ("elsewhere", {m._tune_key(g, 45, ["external", *ctx[1:]]): learned}, ()), ("higher", {m._tune_key(g, 60, ctx): learned}, ()),
                ("older", {f"{g}@45": {"gfx": {K: 4}}}, ()), ("mirrors", {m._tune_key(g, 45, ctx): {**learned, "gfx": {K: 4, twin: 4, "Video/ShadowQuality": "1"}, "mirrors": {K: [twin]}}}, (copy,)),
                ("only_the_copy", {m._tune_key(g, 45, ctx): {**learned, "gfx": {twin: 4, "Video/ShadowQuality": "1"}, "new": [twin]}}, (copy,)),
                ("last_check", {m._tune_key(g, 45, ctx): {**learned, "gfx": {K: 4, "Video/ShadowQuality": "1"}}}, (copy,))):
            clean_ = m._no_generated
            if name == "last_check":  # what's put together is looked at again, whatever was let through before
                m._no_generated = lambda e, *_: e
            option("1", extra)
            opened("1", "UpscalerCopy=1\n")
            m._set_last(a, fps_target=45)
            m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): tune}))
            raw = m.TUNE_FILE.read_bytes()
            prof = m._load_profile(a)
            ev = m._game_eval(a, "steamos-manager", False)
            r_ = await p.apply_graphics(a, g, ev["proposal"][g]["parts"]["graphics"]["value"], {"goal": g, "target": 45})
            got = f.read_text()
            O[name] = {"asked": {c["key"]: str(c["value"]) for c in prof["presets"][g]["files"]}, "on": any(m._generates(c, prof["menus"]) for c in prof["presets"][g]["files"]), "offered": m._tune_get(a, g).get("new"),
                       "wrote": [r_.get("ok"), *(m.GETTERS["ini"](got, k) for k in (K, twin, "Video/ShadowQuality"))], "fg": m._fg_now(a), "kept": m.TUNE_FILE.read_bytes() == raw}
            m._no_generated = clean_
        # one label isn't one setting; and the profile is read once, however much was learned
        option("1", ({**copy, "value": "2"},))
        O["one_label"] = [sorted(m._menus(m._read_profile_file(a))), m._generates({"key": twin, "value": "4", "format": "ini"}, m._menus(m._read_profile_file(a)))]
        m.TUNE_FILE.write_text(json.dumps({str(a): {f"{g}@={i}|own|?|bat": {"gfx": {"Video/ShadowQuality": "1"}, **there} for i in range(30, 78)}}))
        reads, real = [0], m._read_profile_file

        def counted(i):
            reads[0] += 1
            return real(i)
        m._read_profile_file = counted
        try:
            m._sound(a, m._load_tune()[str(a)])
        finally:
            m._read_profile_file = real
        O["reads"] = reads[0]
        # the player's own are theirs: set here, or captured, and learned besides
        for name in ("edited", "captured"):
            option("1")
            opened("1")
            m._set_last(a, fps_target=45)
            if name == "edited":
                await p.set_override(a, g, K, "4")
            else:
                (m.CAPTURES_DIR / f"{a}.json").write_text(json.dumps({g: {"files": [{"file": spec["file"], "format": "ini", "key": K, "value": "4", "label": "Upscaler"}], "captured_at": "2026-12-01"}}))
            m.TUNE_FILE.write_text(json.dumps({**m._load_tune(), str(a): {m._tune_key(g, 45, ctx): {**learned, "gfx": {K: 1}}}}))
            asked = [str(c["value"]) for c in m._load_profile(a)["presets"][g]["files"] if c["key"] == K]
            r_ = await p.apply_graphics(a, g)
            O[name] = [asked, r_.get("ok"), m.GETTERS["ini"](f.read_text(), K), m._fg_now(a)]
        profile.write_text(kept)
        # the same setting twice, in either order and in two sections: played, and nothing concluded
        D = out["twice"] = {}
        for name, more in (("0_1", "FrameGeneration=0\nFrameGeneration=1\n"), ("1_0", "FrameGeneration=1\nFrameGeneration=0\n"), ("sections", "FrameGeneration=0\n[Render]\nFrameGeneration=1\n"),
                           ("same", "FrameGeneration=0\nFrameGeneration=0\n"), ("compact", "framegenerationenabled=true\n"), ("compact_off", "framegenerationenabled=false\n")):
            reset(base + more)
            await p.apply_graphics(a, g)
            m._set_last(a, fps_target=45)
            w = m._power_part(a, g, "steamos-manager")["value"]
            m._set_last(a, steam={"watts": w, "fps": 45}, fps_cap=45)
            m.NATIVE_TDP.write_text(json.dumps({str(a): w}))
            p._power_read = lambda w=w: {"current": w, "min": 5, "max": 35}
            for _ in range(2):
                fake_session(p, a, 45, 44, 50, 14)
                rec = await close(p, a)
            t_ = m._tune_get(a, g)
            D[name] = [m._fg_now(a), rec["fps"], (await p.game_status(a))["eval"]["perf"]["verdict"], bool(t_.get("gfx") or t_.get("watts") or t_.get("votes")), len(m._proofs().get(str(a)) or {}),
                       f.read_text().endswith(more), m._load_profile(a)["capture"]["file"] == spec["file"]]
        # looked for once each time the file is written, in all of it, whatever its size
        reset(base + "".join(f"Other{i}={i}\n" for i in range(3000)) + "[FrameGeneration]\nEnabled=true\n")
        reads, real = [0], m._read_raw

        def counted(x, *more):
            reads[0] += 1
            return real(x, *more)
        m._read_raw = counted
        try:
            took = time.monotonic()
            states = [m._fg_now(a) for _ in range(20)]
            took = time.monotonic() - took
        finally:
            m._read_raw = real
        out["cost"] = [set(states) == {"on"}, None, took < 5]
        prof, reads[0] = m._load_profile(a), 0
        m._read_raw = counted
        try:
            [m._fg_now(a, prof) for _ in range(20)]
        finally:
            m._read_raw = real
        out["cost"][1] = reads[0]
        f.write_text(f.read_text().replace("Enabled=true", "Enabled=false"))
        out["rewritten"] = m._fg_now(a)
        m._FG_SEEN.clear()

        def denied(x, *more):
            raise PermissionError(13, "no")
        m._read_raw = denied
        try:
            out["unreadable"] = m._fg_now(a, prof)
        finally:
            m._read_raw = real
        js, spec_ = f.with_suffix(".json"), {**prof, "capture": {**prof["capture"], "file": str(prof["capture"]["file"]).replace(f.name, f.with_suffix(".json").name), "format": "json"}}
        out["json"] = []
        for body in ('[{"name": "FrameGeneration", "value": true}]', '{"a": [{"id": "FrameGeneration", "value": false}]}', '{"FrameGeneration": true', '{"Shadows": 1', '{"graphics": {"frameGeneration": {"enabled": true}}}'):
            js.write_text(body)
            m._FG_SEEN.clear()
            out["json"].append(m._fg_now(a, spec_))
        js.unlink()
        f.unlink()
        out["gone"] = m._fg_now(a, prof)
        rows = [{"at": f"2026-12-0{i} 10:00", "min": 20, "fps": v, "goal": g, "target": 60, "ctx0": {"fg": s} if s else {}, "ctx1": {"fg": s} if s else {}} for i, (v, s) in enumerate(((50, None), (110, "on"), (52, "off"), (90, "ambiguous")), 1)]
        out["averages"] = [[m._session_group(r_, g, 60)[k] for k in ("n", "fps")] + [len(m._session_group(r_, g, 60)["rows"])] for r_ in (rows, rows[1:2])]
        reset(base + "FrameGeneration=true\n", fps_target=60)
        out["with_fg"] = [would(), (await said())[3:]]
    finally:
        reset(text)
        m._last_file(a).unlink()
        m._panel_active, p._power_backend, m._screen_now, m._plugged_now, p._native_ok, m._game_running, p._power_read = olds
    return out


async def graphics_start(p, FILES):
    """Plan block 05, second part: the graphics to start with at each FPS target, from made-up games' own files. Only read."""
    a, f = IDS["INI"], FILES["INI"]
    raw, dir_, was, played = f.read_bytes(), Path(tempfile.mkdtemp()), m.PROFILES_DIR, m.SESSIONS.read_bytes() if m.SESSIONS.exists() else None
    m.SESSIONS.write_text("{}")  # nothing played yet
    last = m._last_file(a).read_bytes() if m._last_file(a).exists() else None
    out = {}
    try:
        f.write_text("[Video]\nResolutionWidth=1920\nResolutionHeight=1080\nShadowQuality=3\nFoliageQuality=2\nTextureQuality=2\nFSRMode=0\nRenderScale=100\nFrameGeneration=true\nMystery=7\n")
        spec = {**(m._load_profile(a) or {})["capture"], "format": "ini"}
        spec["keys"] = [f"Video/{k}" for k in ("ResolutionWidth", "ResolutionHeight", "ShadowQuality", "FoliageQuality", "TextureQuality", "FSRMode", "RenderScale", "FrameGeneration", "Mystery")]
        levels = {"0": "Bajo", "1": "Medio", "2": "Alto", "3": "Ultra"}

        def files(shadow, foliage, texture, up):
            return [{"file": spec["file"], "format": "ini", "key": f"Video/{k}", "value": v, "label": k, "options": o} for k, v, o in (
                ("ShadowQuality", shadow, levels), ("FoliageQuality", foliage, levels), ("TextureQuality", texture, levels),
                ("FSRMode", up, {"0": "No", "1": "Calidad", "2": "Equilibrado", "3": "Rendimiento"}))]
        m.PROFILES_DIR = dir_
        (dir_ / f"{a}.json").write_text(json.dumps({
            "appid": a, "device": "rog_ally_x", "provenance": {"source": "bundled"}, "adapter_verified": True, "capture": spec, "presets": {
                "calidad": {"target_fps": 45, "tdp_w": 28, "files": files("2", "2", "2", "1")},
                "equilibrado": {"target_fps": 60, "tdp_w": 25, "measured": {"fps": 60, "watts": 25}, "files": files("1", "2", "2", "2")},
                "bateria": {"target_fps": 60, "tdp_w": 17, "measured": {"fps": 60, "watts": 17}, "files": files("0", "0", "1", "3")}}}))
        m._last_file(a).unlink(missing_ok=True)
        before = [f.read_bytes(), m._proposal(m._load_profile(a), "calidad")]
        out["fps"] = {}
        for fps in (30, 40, 45, 60, 90):
            x = m._graphics_start(a, "calidad", fps)
            c = next(c for c in x["made"] if c["id"] == x["start"]["id"])
            out["fps"][str(fps)] = [x["start"]["id"], x["start"]["why"], x["start"]["sure"], c["drawn"]["internal"], c["drawn"]["framegen"]["state"]]
        x = m._graphics_start(a, "calidad", 60)
        out["made"] = [c["id"] for c in x["made"]]
        out["now"] = x["made"][0]["drawn"]
        # each one is a file the game would read back as it was meant, with everything else as it was
        text, bad = f.read_text(), []
        for c in x["made"]:
            t_ = text
            for k, v in c["values"].items():
                t_ = m.SETTERS["ini"](t_, k, v)
            f.write_text(t_)
            got = m._read_values(a, spec)
            start = {k: m.GETTERS["ini"](text, k) for k in spec["keys"]}
            bad += [[c["id"], k, got[k]] for k in spec["keys"] if str(got[k]) != str(c["values"].get(k, start[k]))]
            f.write_text(text)
        out["bad"] = bad
        m._set_last(a, preset="calidad", goal_key="calidad", fps_cap=90)
        out["in_use"] = [m._graphics_start(a, "calidad", 90)["start"]["why"]]
        m._last_file(a).unlink()
        m.SESSIONS.write_text(json.dumps({str(a): [{"at": "2026-12-01 10:00", "min": 20, "fps": 90, "goal": "calidad", "target": 90}]}))
        out["in_use"] += [m._graphics_start(a, "calidad", 90)["start"]["why"], m._graphics_start(a, "calidad", 45)["start"]["why"]]
        m.SESSIONS.write_text("{}")
        out["untouched"] = [f.read_bytes(), m._proposal(m._load_profile(a), "calidad")] == before
        out["flow"] = await graphics_flow(p, a, f, spec, files, dir_ / f"{a}.json")
    finally:
        m.PROFILES_DIR = was
        f.write_bytes(raw)
        shutil.rmtree(dir_)
        m._last_file(a).unlink(missing_ok=True)
        if last is not None:
            m._last_file(a).write_bytes(last)
    # Unreal: no profile, each group said twice where the game does, and the graphics of each priority the plugin's own
    u = m._graphics_start(IDS["Unreal"], "calidad", 90)
    out["unreal"] = u and [[c["id"], c["drawn"]["share"], c["drawn"]["why"], c["left"]] for c in u["made"]] + [u["start"]]
    out["none"] = m._graphics_start(IDS["Empty"], "calidad", 60)
    m.SESSIONS.unlink() if played is None else m.SESSIONS.write_bytes(played)
    return out


STRAY = []  # what a scenario left running when it ended, by name


async def between(name):
    """Nothing one scenario started may happen in the next: whatever it left is waited for, and what never ends is told. A launch's
    notice comes seconds later by design (LAUNCH_NOTICE_S): the made-up launches are over, so theirs are called off."""
    me = asyncio.current_task()
    for x in asyncio.all_tasks():
        if x is not me and getattr(x.get_coro(), "__name__", "") == "_launch_notice":
            x.cancel()
    left = [x for x in asyncio.all_tasks() if x is not me]
    if left:
        done, late = await asyncio.wait(left, timeout=30)
        STRAY.extend([name, repr(x.exception())] for x in done if not x.cancelled() and x.exception())
        for x in late:
            STRAY.append([name, getattr(x.get_coro(), "__qualname__", "?")])
            x.cancel()


async def launches(p):
    """A launch says how the game is once, a few seconds later: not if it's closed by then, nor twice if it was opened again. No real time goes by:
    each notice is counted as it's made and held where it'd wait, till every step is over, however long they take; then they go on one by one, the oldest
    first and the newest first. "by": which of them said it."""
    a, was, wait, sleep, tell = IDS["JSON"], p._notice, m.LAUNCH_NOTICE_S, asyncio.sleep, p._launch_notice
    made, got = [], []

    def me():
        return next((n for n in made if n["task"] is asyncio.current_task()), None)

    def notice(appid):  # called as the task is made
        n = {"task": None, "there": asyncio.Event(), "go": asyncio.Event()}
        made.append(n)

        async def _launch_notice():
            n["task"] = asyncio.current_task()
            try:
                await tell(appid)
            finally:
                n["there"].set()
        return _launch_notice()

    async def held(s, *x):
        if s is not m.LAUNCH_NOTICE_S or me() is None:
            return await sleep(s, *x)
        me()["there"].set()
        await me()["go"].wait()

    async def keep(appid, d):
        n = me()
        got.append([made.index(n) if n else None, appid, d["kind"]])  # (None: said by something that isn't a launch's notice)
    out = {}
    p._notice, p._launch_notice, asyncio.sleep, m.LAUNCH_NOTICE_S = keep, notice, held, float("inf")  # (whatever isn't held would never end)
    m._set_last(a, preset="bateria", goal_key="bateria")
    try:
        for name, steps in (("once", "o"), ("closed", "oc"), ("again", "oco"), ("both", "oo")):
            for order in (1, -1):
                made.clear()
                got.clear()
                p._sessions = {}
                for s in steps:
                    if s == "o":
                        await p._on_start(a)
                        p._sessions[a].pop("late", None)
                    else:
                        p._sessions.pop(a)
                for n in made:
                    await n["there"].wait()
                early = [x for x in made if x["task"].done()]
                for n in made[::order]:
                    n["go"].set()
                    await n["task"]
                out.setdefault(name, []).append({"made": len(made), "early": len(early), "said": [[x, k] for _, x, k in got if x == a], "by": [n for n, x, _ in got if x == a]})
    finally:
        for n in made:
            n["go"].set()
        p._notice, asyncio.sleep, m.LAUNCH_NOTICE_S = was, sleep, wait
        del p._launch_notice
        p._sessions = {}
    return out


async def run():
    p = m.Plugin()
    res = {"device": m.device.detect()["id"], "variant": VARIANT, "boottime_simulated": time.CLOCK_BOOTTIME == -7, "index_entries": INDEX, "runs": []}
    decoys = {}
    for name in CASES:
        FILES[name], dc = place(name)
        decoys.update(dc)
    for _ in range(2 if VARIANT == "history" else 1):
        res["runs"].append({name: await one(p, name, FILES, decoys if name == "Decoy" else {}) for name in CASES})
    res["research"] = await research_gate(p)
    await between("research")
    res["research_panel"] = await research_panel(p)
    await between("research_panel")
    res["install_info"] = await p.get_install_info()
    await between("install_info")
    res["sessions"] = await sessions(p)
    await between("sessions")
    res["partial"] = await partial(p)
    await between("partial")
    res["legacy_template"] = await legacy_template(p)
    await between("legacy_template")
    res["upgrade"] = await upgrade(p)
    await between("upgrade")
    res["ambiguity"] = await ambiguity(p)
    await between("ambiguity")
    res["lifecycle"] = await lifecycle(p)
    await between("lifecycle")
    res["after_write"] = await after_write(p)
    await between("after_write")
    res["transaction"] = await transaction(p)
    await between("transaction")
    res["later_choices"] = await later_choices(p)
    await between("later_choices")
    if VARIANT != "bare":
        res["editions"] = await editions(p)
        await between("editions")
    res["capabilities"] = await capabilities_scenario(p)
    await between("capabilities")
    res["sequences"] = await sequences(p)
    await between("sequences")
    res["evidence"] = await evidence_scenario(p)
    await between("evidence")
    res["u2_review"] = await u2_review(p)
    await between("u2_review")
    res["context_changes"] = await context_changes(p)
    await between("context_changes")
    res["measure_view"] = await measure_view(p)
    await between("measure_view")
    res["block01"] = await block01(p, FILES)
    await between("block01")
    res["block02"] = await block02(p, FILES)
    await between("block02")
    res["launches"] = await launches(p)
    await between("launches")
    res["block03"] = await block03(p, FILES)
    await between("block03")
    res["block04"] = await block04(p, FILES)
    await between("block04")
    res["block05"] = await block05(p, FILES)
    await between("block05")
    res["graphics_start"] = await graphics_start(p, FILES)
    await between("graphics_start")
    res["effective_column"] = await effective_column(p, FILES)
    await between("effective_column")
    res["trial_flow"] = await trial_flow(p)
    await between("trial_flow")
    res["blocked"], res["stray"] = sorted(set(BLOCKED)), STRAY
    return res


print(json.dumps(asyncio.run(run()), default=str))
