"""Native and external installs (plan block U4, docs/design/u4): where a game's settings are, and whose they are.

Plain script (no pytest needed):  python3 tests/test_installs.py
Fictional games in temporary directories, the backend with a fake Decky; no network, no processes, no real library.
Diablo IV and Forza appear only as regressions of their bundled profiles, with made-up files.
"""
import asyncio
import concurrent.futures
import contextlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path


def _blocked(*a, **k):
    raise OSError("blocked in tests")


subprocess.run = subprocess.Popen = subprocess.check_output = _blocked
socket.socket.connect = socket.create_connection = _blocked
# macOS has no CLOCK_BOOTTIME: tests only, a boot clock that doesn't sleep (SWEETSPOT_TEST_NO_BOOTTIME simulates that)
if os.environ.get("SWEETSPOT_TEST_NO_BOOTTIME") and hasattr(time, "CLOCK_BOOTTIME"):
    del time.CLOCK_BOOTTIME
if not hasattr(time, "CLOCK_BOOTTIME"):
    time.CLOCK_BOOTTIME, _clock = -7, getattr(time, "clock_gettime", None)
    time.clock_gettime = lambda c: time.monotonic() if c == time.CLOCK_BOOTTIME else _clock(c)
OWN = Path(tempfile.mkdtemp(prefix="sweetspot-installs-"))
os.environ.update(HOME=str(OWN / "home"), DECKY_PLUGIN_SETTINGS_DIR=str(OWN / "settings"))
for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_device as t  # noqa: E402

os.environ["SWEETSPOT_SYSROOT"] = str(t.ROOTS["rog_ally_x"])
m = t.import_main()
HOME, STEAM = m.HOME, m.STEAM
assert HOME.resolve().is_relative_to(t.TMP.resolve()) and STEAM.resolve().is_relative_to(t.TMP.resolve())
os.environ["HOME"] = str(HOME)  # one home, as on the console
RUNNING = set()
m._game_running = lambda a: a in RUNNING
m._situation = lambda: "bateria"
m._http_json = lambda *a, **k: None
m.CLOSED_QUIET_S = 0
m.SHORTCUTS_WAIT = 0
m.ludusavi.DATA, m.ludusavi.FRESH = OWN / "no-index", OWN / "no-index"
SHIPPED = m.PROFILES_DIR
m.PROFILES_DIR = OWN / "profiles"
m.PROFILES_DIR.mkdir(parents=True)

TESTS = []
INI = "[Video]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nEffectsQuality=High\nVSync=true\n"
RICH = INI + "AntiAliasingQuality=High\nFoliageQuality=High\nPostProcessQuality=High\n"
ELF = b"\x7fELF\x02\x01\x01" + b"\0" * 9 + struct.pack("<H", 3) + b"\0" * 100
PE = b"MZ" + b"\0" * 200
_id = [1888000]


def test(fn):
    TESTS.append(fn)
    return fn


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def put(path, data=INI, mtime=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    if mtime:
        os.utime(path, (mtime, mtime))
    return path


def anew(path, data):
    """Written as another file in its place, for what goes by a write being noticed: with the same contents and size, only its times would tell, and two writes may have
    the same ones. Those before are kept, so that none gets the inode of one there was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    before = sorted(path.parent.glob(f"{path.name}.was-*"))
    if path.exists():
        os.link(path, path.with_name(f"{path.name}.was-{len(before):04d}"))
    new = path.with_name(f"{path.name}.new")
    new.write_bytes(data)
    assert new.stat().st_ino not in {f.stat().st_ino for f in path.parent.glob(f"{path.name}.was-*")}
    os.replace(new, path)
    return path


def steam(name, files=None, installdir=None, prefix=False, appid=None):
    """A Steam game: (app id, install folder). files: {relative path: contents}."""
    if appid is None:
        _id[0] += 1
        appid = _id[0]
    d = STEAM / "steamapps/common" / (installdir or name)
    d.mkdir(parents=True, exist_ok=True)
    put(STEAM / f"steamapps/appmanifest_{appid}.acf",
        f'"AppState"\n{{\n"appid" "{appid}"\n"name" "{name}"\n"installdir" "{installdir or name}"\n}}\n')
    for rel, data in (files or {}).items():
        put(d / rel, data)
    if prefix:
        user(appid).mkdir(parents=True, exist_ok=True)
    return appid, d


def user(appid):
    return STEAM / f"steamapps/compatdata/{appid}/pfx/drive_c/users/steamuser"


def shortcuts(rows, account="1", write=put):
    """shortcuts.vdf as Steam writes it: [(app id, name, exe[, launch options])]. write: put, in place, or anew."""
    b = b"\0shortcuts\0"
    for i, (a, name, exe, *options) in enumerate(rows):
        b += b"\0" + str(i).encode() + b"\0" + b"\x02appid\0" + struct.pack("<I", a)
        for k, v in (("AppName", name), ("Exe", f'"{exe}"'), ("StartDir", f'"{Path(str(exe)).parent}"'), ("LaunchOptions", "".join(options))):
            b += b"\x01" + k.encode() + b"\0" + str(v).encode() + b"\0"
        b += b"\x02IsHidden\0" + struct.pack("<I", 0) + b"\0tags\0\x08\x08"
    write(STEAM / f"userdata/{account}/config/shortcuts.vdf", b + b"\x08\x08")


def run(coro):
    return asyncio.run(coro)


def look(appid):
    d = run(m.Plugin().get_game(appid))
    return d, ((d["profile"] or {}).get("capture") or {}).get("file")


def round_trip(appid, real, others=()):
    """Optimize then Restore: only `real` changes, and it comes back byte for byte."""
    before, rest = real.read_bytes(), {p: p.read_bytes() for p in others}
    r = run(m.Plugin().apply_graphics(appid, "equilibrado"))
    assert r["ok"], r
    assert real.read_bytes() != before, "nothing written"
    eq({p: p.read_bytes() for p in others}, rest, "other files")
    copy = m.BACKUP_DIR / str(appid) / r["backup"]  # this Optimize's own copy, among the game's others
    files = json.loads((copy / "manifest.json").read_text())["files"]
    eq([Path(e["path"]).resolve() for e in files], [real.resolve()], "the copy names the right file")
    eq((copy / files[0]["backup"]).read_bytes(), before, "and holds what it had")
    r = run(m.Plugin().restore_last(appid))
    assert r["ok"], r
    eq(real.read_bytes(), before, "restored")
    eq({p: p.read_bytes() for p in others}, rest, "other files after restoring")


# ------------------------------------------------------------------ native games, no Proton prefix

@test
def native_settings_in_the_install_folder():
    a, d = steam("Umbral Kart", {"umbral.x86_64": ELF, "config/settings.ini": INI})
    _, f = look(a)
    eq(f, "{install}/config/settings.ini")
    round_trip(a, d / "config/settings.ini")


@test
def native_settings_in_the_home_folders():
    """By the game's exact name, in each place native games use; neighbours are never read or written."""
    for i, (name, inst, rel) in enumerate((
            ("Vela Norte", {"vela.x86_64": ELF}, ".config/Vela Norte/settings.ini"),
            ("Cobre Hondo", {"start": ELF}, ".local/share/cobre-hondo/settings.ini"),
            ("Tundra Nine", {"t9": ELF}, ".tundranine/video.cfg"),
            ("Pixel Farol", {"pf.x86_64": ELF}, ".local/share/godot/app_userdata/Pixel Farol/settings.cfg"),
            ("Faro Austral", {"fa.x86_64": ELF, "fa_Data/app.info": "Taller Azul\nFaroAustral"},
             ".config/unity3d/Taller Azul/FaroAustral/settings.ini"))):
        a, _ = steam(name, inst)
        real = put(HOME / rel)
        near = put(real.parent.with_name(real.parent.name + " II") / real.name, RICH)
        _, f = look(a)
        eq(f, "{home}/" + rel, name)
        round_trip(a, real, [near])


@test
def native_unreal_by_its_project():
    a, d = steam("Un Nombre Largo", {"Duna/Binaries/Linux/Duna-Linux-Shipping": ELF})
    real = put(HOME / ".config/Epic/Duna/Saved/Config/Linux/GameUserSettings.ini",
               "[/Script/Engine.GameUserSettings]\nbUseVSync=True\n[ScalabilityGroups]\nsg.ShadowQuality=3\n"
               "sg.TextureQuality=3\nsg.EffectsQuality=3\n")
    _, f = look(a)
    eq(f, "{home}/.config/Epic/Duna/Saved/Config/Linux/GameUserSettings.ini")
    round_trip(a, real)


@test
def the_home_folder_is_never_walked():
    """A richer file outside the game's own folders isn't found, not even in a folder that holds its name."""
    a, _ = steam("Loma Verde", {"loma.x86_64": ELF})
    for rel in ("Documents/settings.ini", ".config/settings.ini", ".config/Otro/Loma Verde/settings.ini",
                ".config/Loma Verde Remake/settings.ini", "Games/Loma Verde/settings.ini"):
        put(HOME / rel, RICH)
    eq(look(a)[1], None)


@test
def generic_names_identify_nothing():
    a, _ = steam("Game", {"launcher": ELF, "start": ELF})
    for n in ("Game", "launcher", "start", "game"):
        put(HOME / ".config" / n / "settings.ini", RICH)
    eq(look(a)[1], None)


@test
def a_windows_game_never_opened_is_not_searched():
    """What a Proton game's folder has before its first run are the files it ships, not the player's."""
    a, d = steam("Sin Estrenar", {"game.exe": PE, "settings.ini": INI})
    put(HOME / ".config/Sin Estrenar/settings.ini")
    eq(look(a)[1], None)
    user(a).mkdir(parents=True)  # opened once: searched as always, its prefix and its folder, never the home folder
    eq(look(a)[1], "{install}/settings.ini")


@test
def a_proton_game_never_gets_a_native_folder():
    a, _ = steam("Doble Vida", {"dv.exe": PE}, prefix=True)
    put(HOME / ".config/Doble Vida/settings.ini", RICH)
    eq(look(a)[1], None)
    own = put(user(a) / "AppData/Local/Doble Vida/settings.ini")
    eq(look(a)[1], "{user}/AppData/Local/Doble Vida/settings.ini")
    round_trip(a, own, [HOME / ".config/Doble Vida/settings.ini"])


@test
def a_native_game_with_an_old_prefix_uses_the_copy_in_use():
    a, _ = steam("Mudanza", {"mudanza.x86_64": ELF}, prefix=True)
    old = put(user(a) / "AppData/Local/Mudanza/settings.ini", RICH, mtime=1_600_000_000)
    new = put(HOME / ".config/Mudanza/settings.ini", INI, mtime=1_700_000_000)
    eq(look(a)[1], "{home}/.config/Mudanza/settings.ini")
    round_trip(a, new, [old])


@test
def an_unknown_platform_waits_for_a_session():
    """A script as the only program, or builds for both systems: nothing until played; Proton would have made a
    prefix, so a game played without one is native."""
    for name, inst in (("Guion Solo", {"run.sh": b"#!/bin/sh\n"}), ("Ambos Mundos", {"tienda.exe": PE, "servidor.x86_64": ELF})):
        a, _ = steam(name, inst)
        real = put(HOME / f".config/{name}/settings.ini")
        eq(look(a)[1], None, name)
        p = m.Plugin()
        run(session(p, a, lambda: put(real, INI.replace("ShadowQuality=High", "ShadowQuality=Low"))))
        eq(look(a)[1], f"{{home}}/.config/{name}/settings.ini", name)
        round_trip(a, real)


async def session(p, a, play, secs=3600):
    """The watcher's open and close of a game, with what the game does in between."""
    p._watch_ticked = True  # (the plugin was there as it opened)
    await p._on_start(a)
    ses = p._sessions[a]
    for k in ("m0", "boot0", "t0"):
        ses[k] -= secs
    for _ in range(50):
        await p.add_fps(a, 60.0, 55.0, 30)
    play()
    await p._on_exit(a)


@test
def the_same_file_when_looked_at_opened_and_closed():
    a, _ = steam("Tres Miradas", {"tm.x86_64": ELF})
    real = HOME / ".local/share/Tres Miradas/settings.ini"
    eq(look(a)[1], None)
    run(session(m.Plugin(), a, lambda: put(real)))  # the first session writes it
    eq(m._load_discovered(a)["file"], "{home}/.local/share/Tres Miradas/settings.ini", "at close")
    run(m.Plugin().forget_detection(a))
    eq(look(a)[1], "{home}/.local/share/Tres Miradas/settings.ini", "looking")


@test
def learn_works_without_a_prefix():
    a, _ = steam("Aprende Solo", {"as.x86_64": ELF})
    real = put(HOME / ".config/Aprende Solo/data.txt", "[Video]\nShadowQuality=High\n")
    p = m.Plugin()
    r = run(p.learn_start(a))
    assert r["ok"], r
    put(real, "[Video]\nShadowQuality=Low\n")
    r = run(p.learn_finish(a))
    eq((r["ok"], r.get("file")), (True, "{home}/.config/Aprende Solo/data.txt"))


# ------------------------------------------------------------------ decoys, links, ambiguity

@test
def native_decoys_are_never_written():
    a, d = steam("Senuelo Sur", {"ss.x86_64": ELF, "DefaultSettings.ini": RICH, "Templates/settings.ini": RICH})
    cfg = HOME / ".config/Senuelo Sur"
    decoys = [d / "DefaultSettings.ini", d / "Templates/settings.ini", put(cfg / "saves/slot1/settings.ini", RICH),
              put(cfg / "save_options.ini", RICH), put(cfg / "Backup_2025/settings.ini", RICH)]
    eq(look(a)[1], None, "only decoys")
    real = put(cfg / "settings.ini")
    eq(look(a)[1], "{home}/.config/Senuelo Sur/settings.ini")
    round_trip(a, real, decoys)


@test
def saved_games_are_decoys_under_proton_too():
    a, _ = steam("Partida Doble", {"pd.exe": PE}, prefix=True)
    save = put(user(a) / "AppData/Local/Partida Doble/SaveGames/settings.ini", RICH)
    eq(look(a)[1], None)
    real = put(user(a) / "AppData/Local/Partida Doble/settings.ini")
    round_trip(a, real, [save]) if look(a)[1] else eq(True, False, "not found")
    # Unreal keeps its settings under a folder called Saved: that isn't a saved game
    b, _ = steam("Irreal", {"i.exe": PE}, prefix=True)
    put(user(b) / "AppData/Local/Irreal/Saved/Config/Windows/GameUserSettings.ini",
        "[ScalabilityGroups]\nsg.ShadowQuality=3\nsg.TextureQuality=3\nsg.EffectsQuality=3\n")
    assert look(b)[1], "Unreal's Saved folder"


@test
def links_that_leave_the_folder_are_never_followed():
    outside = put(OWN / "elsewhere/settings.ini", RICH)
    a, d = steam("Enlace Roto", {"er.x86_64": ELF})
    (d / "settings.ini").symlink_to(outside)                                    # a file
    (HOME / ".config/Enlace Roto").symlink_to(outside.parent)                   # the game's folder
    eq(look(a)[1], None)
    b, _ = steam("Enlace Proton", {"ep.exe": PE}, prefix=True)
    (user(b) / "AppData/Local/Enlace Proton").mkdir(parents=True)
    (user(b) / "AppData/Local/Enlace Proton/settings.ini").symlink_to(outside)
    eq(look(b)[1], None)
    c, _ = steam("Enlace Carpeta", {"ec.exe": PE}, prefix=True)
    (user(c) / "Documents").symlink_to(outside.parent)                          # a whole user folder
    eq(look(c)[1], None)
    eq(outside.read_text(), RICH)


@test
def a_link_placed_after_detecting_is_not_written():
    a, d = steam("Cambio Tardio", {"ct.x86_64": ELF, "settings.ini": INI})
    assert look(a)[1]
    outside = put(OWN / "later/settings.ini", INI)
    (d / "settings.ini").unlink()
    (d / "settings.ini").symlink_to(outside)
    r = run(m.Plugin().apply_graphics(a, "equilibrado"))
    eq((r["ok"], r.get("code")), (False, "outside"))
    assert (d / "settings.ini").is_symlink() and outside.read_text() == INI


@test
def a_library_moved_with_a_link_still_works():
    """compatdata on another drive through a link (common on handhelds) is the prefix, not a way out of it."""
    a, _ = steam("Otra Unidad", {"ou.exe": PE})
    far = OWN / "sdcard/compat"
    real = put(far / "pfx/drive_c/users/steamuser/AppData/Local/Otra Unidad/settings.ini")
    (STEAM / "steamapps/compatdata").mkdir(parents=True, exist_ok=True)
    (STEAM / f"steamapps/compatdata/{a}").symlink_to(far)
    eq(look(a)[1], "{user}/AppData/Local/Otra Unidad/settings.ini")
    before = real.read_bytes()
    assert run(m.Plugin().apply_graphics(a, "equilibrado"))["ok"] and real.read_bytes() != before
    assert run(m.Plugin().restore_last(a))["ok"] and real.read_bytes() == before


@test
def two_native_copies_nothing_tells_apart():
    a, _ = steam("Gemelos", {"g.x86_64": ELF})
    now = 1_700_000_000
    x = put(HOME / ".config/Gemelos/settings.ini", INI, mtime=now)
    y = put(HOME / ".local/share/Gemelos/settings.ini", INI, mtime=now + 5)
    eq(look(a)[1], None)
    os.utime(y, (now + 3600, now + 3600))  # now one is clearly the one in use
    eq(look(a)[1], "{home}/.local/share/Gemelos/settings.ini")
    round_trip(a, y, [x])


# ------------------------------------------------------------------ installs never share a folder

@test
def two_installs_with_the_same_name_share_no_native_folder():
    shared = put(HOME / ".config/Homonimo/settings.ini", RICH)
    a, da = steam("Homonimo", {"h.x86_64": ELF}, installdir="HomonimoA")
    eq(look(a)[1], "{home}/.config/Homonimo/settings.ini", "alone")
    b, db = steam("Homonimo", {"h.x86_64": ELF, "settings.ini": INI}, installdir="HomonimoB")
    r = run(m.Plugin().apply_graphics(a, "equilibrado"))
    eq(r["ok"], False, "detected before the other one was installed")
    eq(shared.read_text(), RICH)
    eq(look(a)[1], None, "now it can't be told whose it is")
    eq(look(b)[1], "{install}/settings.ini", "its own folder is still its own")
    round_trip(b, db / "settings.ini", [shared])


@test
def a_windows_homonym_does_not_claim_the_native_folder():
    real = put(HOME / ".config/Bifronte/settings.ini")
    a, _ = steam("Bifronte", {"b.x86_64": ELF}, installdir="BifronteLinux")
    b, _ = steam("Bifronte", {"b.exe": PE}, installdir="BifronteWin", prefix=True)
    eq((look(a)[1], look(b)[1]), ("{home}/.config/Bifronte/settings.ini", None))


@test
def a_folder_whose_name_starts_like_another():
    """`common/Saga` and `common/Saga 2`: one's path is never written as the other's."""
    a, _ = steam("Saga", {"s.x86_64": ELF})
    b, db = steam("Saga 2", {"s2.x86_64": ELF, "settings.ini": INI})
    eq(m.discovery.to_token(db / "settings.ini", Path(m._find_app(a)["prefix"]), m._find_app(a)["install_dir"])[:9],
       "{home}/.l", "not {install} of Saga")
    eq((look(a)[1], look(b)[1]), (None, "{install}/settings.ini"))


# ------------------------------------------------------------------ non-Steam shortcuts

N1, N2, N3 = 3100001001, 3100001002, 3100001003


@test
def a_native_shortcut_has_an_install_folder():
    d = HOME / "Juegos/Brisa"
    put(d / "brisa.x86_64", ELF)
    real = put(d / "settings.ini")
    shortcuts([(N1, "Mi Brisa", d / "brisa.x86_64")])
    eq(look(N1)[1], "{install}/settings.ini")
    round_trip(N1, real)


@test
def a_shared_or_common_folder_is_nobodys():
    g = HOME / "Games"
    put(g / "uno.x86_64", ELF), put(g / "settings.ini", RICH)
    multi = HOME / "Coleccion"
    put(multi / "a.x86_64", ELF), put(multi / "b.x86_64", ELF), put(multi / "settings.ini", RICH)
    _, sd = steam("Edicion Steam", {"es.x86_64": ELF, "settings.ini": RICH})
    script = put(HOME / "Scripts/lanza/lanza.sh", b"#!/bin/sh\n")
    put(script.parent / "settings.ini", RICH)
    hidden = put(HOME / ".local/bin/tool", ELF)
    put(hidden.parent / "settings.ini", RICH)
    rows = [("Uno", g / "uno.x86_64"), ("A", multi / "a.x86_64"), ("B", multi / "b.x86_64"),
            ("De Steam", sd / "es.x86_64"), ("Guion", script), ("Oculto", hidden),
            ("secreto", put(HOME / ".secreto/secreto.x86_64", ELF)),
            ("Biblioteca", put(HOME / "Disco2/steamapps/common/lejano/lejano.x86_64", ELF)),
            ("Flatpak", "/usr/bin/flatpak"),
            ("No existe", HOME / "Juegos/nada/x.x86_64")]
    rows = [(3100002000 + i, n, e) for i, (n, e) in enumerate(rows)]
    shortcuts(rows)
    for a, n, _ in rows:
        eq((m._find_app(a)["install_dir"], look(a)[1]), (None, None), n)


@test
def accounts_that_disagree_about_a_shortcut():
    for n in ("xilofono", "yunque"):
        put(HOME / f"Juegos/{n}/{n}.x86_64", ELF), put(HOME / f"Juegos/{n}/settings.ini")
    shortcuts([(N1, "X", HOME / "Juegos/xilofono/xilofono.x86_64")])
    assert m._find_app(N1)["install_dir"], "one account"
    shortcuts([(N1, "X", HOME / "Juegos/yunque/yunque.x86_64")], account="2")
    try:
        eq(m._find_app(N1)["install_dir"], None)
    finally:
        shutil.rmtree(STEAM / "userdata/2")


@test
def a_broken_shortcuts_file_breaks_nothing():
    f = STEAM / "userdata/1/config/shortcuts.vdf"
    shortcuts([(N1, "X", HOME / "Juegos/x/x.x86_64")])
    whole = f.read_bytes()
    for data in (b"", b"\0", whole[:40], whole[:-7], b"\xff" * 300, b"\0a\0" * 5000):
        put(f, data)
        os.utime(f, ns=(1, hash(data) & 0xFFFFFFFF))
        assert isinstance(m._find_app(N1), dict)
    eq(m._app_name(N2), "")


KV = "".join(f'{k} "{v}"\n' for k, v in (("ShadowQuality", 2), ("TextureQuality", 2), ("ReflectionQuality", 1),
                                        ("FogQuality", 1), ("MusicVolume", 7)))


def adapter(pid=2900000001, exe="Quimera.exe", title="Quimera", **extra):
    """A fictional title's bundled profile, made for one shortcut's id."""
    files = lambda v: [{"file": "{user}/Documents/Quimera/prefs.txt", "format": "kv", "key": k, "value": f'"{v}"',  # noqa: E731
                        "label": k, "options": {"0": "Bajo", "1": "Medio", "2": "Alto"}}
                       for k in ("ShadowQuality", "TextureQuality", "ReflectionQuality", "FogQuality")]
    put(m.PROFILES_DIR / f"{pid}.json", json.dumps({
        "appid": pid, "name": f"{title} (Tienda)", "device": "rog_ally_x", "adapter_verified": True,
        "shortcut": {"executable": exe, "title": title},
        "capture": {"file": "{user}/Documents/Quimera/prefs.txt", "format": "kv", "keys": [f["key"] for f in files(0)]},
        "presets": {p: {"files": files(i % 3), "tdp_w": 15, "target_fps": 60} for i, p in enumerate(m.PRESETS)}, **extra}))


def external(appid, folder="Quimera", exe="Quimera.exe", text=KV, data=PE):
    e = put(HOME / f"Juegos/{appid}/{folder}/{exe}", data)
    f = put(user(appid) / "Documents/Quimera/prefs.txt", text) if text else None
    return e, f


def profile_of(appid):
    d, _ = look(appid)
    return (d["profile"] or {}).get("name"), d["can_apply_graphics"]


@test
def one_profile_serves_two_compatible_shortcuts_without_sharing():
    """Neither the shortcut's id nor its name matters: the program and the settings file do."""
    adapter()
    (e1, f1), (e2, f2) = external(N1), external(N2)
    shortcuts([(N1, "Quimera", e1), (N2, "otro nombre", e2)])
    for a in (N1, N2):
        eq(profile_of(a), ("Quimera (Tienda)", True), a)
        eq(m._load_profile(a)["appid"], a, "the profile answers as this install")
    round_trip(N1, f1, [f2])
    round_trip(N2, f2, [f1])
    # apply to one: the other keeps no record, no copy and no changed file of it
    assert run(m.Plugin().apply_graphics(N1, "calidad"))["ok"]
    eq((m._get_applied(N2) or {}).get("preset"), None)
    eq(f2.read_text(), KV)
    assert run(m.Plugin().restore_last(N1))["ok"]
    assert not (m.PROFILES_DIR / f"{N1}.json").exists() and not (m.USER_PROFILES_DIR / f"{N1}.json").exists()


@test
def a_namesake_never_gets_the_profile():
    adapter()
    cases = {
        "other program": dict(exe="Otra.exe"),
        "not a Windows program": dict(data=ELF),
        "a key the profile writes is missing": dict(text=KV.replace('FogQuality "1"\n', "")),
        "levels are words, not numbers": dict(text=KV.replace('"2"', '"High"').replace('"1"', '"High"')),
        "values without quotes": dict(text=KV.replace('"', "")),
        "another format": dict(text=json.dumps({"ShadowQuality": 2, "TextureQuality": 2})),
        "no settings file yet": dict(text=None),
    }
    for i, (why, kw) in enumerate(cases.items()):
        a = 3100003000 + i
        e, f = external(a, **kw)
        shortcuts([(a, "Quimera", e)])
        eq(m._read_profile_file(a), None, why)
        before = f and f.read_bytes()
        run(m.Plugin().apply_graphics(a, "equilibrado")) if why != "levels are words, not numbers" else None
        if why in ("other program", "a key the profile writes is missing"):
            eq(f.read_bytes(), before, why)


@test
def the_steam_edition_run_as_a_shortcut_is_not_the_other_edition():
    adapter()
    _, d = steam("Quimera", {"Quimera.exe": PE})
    put(user(N1) / "Documents/Quimera/prefs.txt", KV)
    shortcuts([(N1, "Quimera", d / "Quimera.exe")])
    eq(m._read_profile_file(N1), None)


@test
def not_even_the_profiles_own_id_is_enough():
    adapter(pid=N3)
    e, _ = external(N3, exe="Otra.exe")
    shortcuts([(N3, "Quimera", e)])
    eq(m._read_profile_file(N3), None)


@test
def a_store_launcher_needs_the_game_in_its_prefix_and_its_name():
    """The shortcut opens a store: the game's program is in the shortcut's own prefix."""
    adapter()
    store = put(HOME / "Descargas/Tienda-Setup.exe", PE)
    put(user(N1) / "Documents/Quimera/prefs.txt", KV)
    shortcuts([(N1, "Quimera en la tienda", store)])
    eq(m._read_profile_file(N1), None, "the game isn't installed in the prefix")
    game = put(user(N1).parents[1] / "Program Files (x86)/Quimera/Quimera.exe", PE)
    eq((m._read_profile_file(N1) or {}).get("name"), "Quimera (Tienda)")
    shortcuts([(N1, "Tienda", store)])
    eq(m._read_profile_file(N1), None, "the store may run other games")
    shortcuts([(N1, "Quimera en la tienda", store), (N2, "Quimera", store)])
    put(user(N2) / "Documents/Quimera/prefs.txt", KV)
    eq(m._read_profile_file(N2), None, "another prefix's program proves nothing here")
    game.unlink()


@test
def two_profiles_that_fit_are_no_evidence():
    adapter()
    adapter(pid=2900000002)
    e, _ = external(N1)
    shortcuts([(N1, "Quimera", e)])
    eq(m._read_profile_file(N1), None)


def two_programs(appid, first="alfa", second="bravo", exe=None, title="Atajo"):
    """A shortcut and the two native games it may open: (open(n), {n: its settings.ini})."""
    ini = {}
    for n in (first, second):
        put(HOME / f"Juegos/{n}/{exe or n + '.x86_64'}", ELF)
        ini[n] = put(HOME / f"Juegos/{n}/settings.ini", INI + f"Owner={n}\n")

    def point(n):
        shortcuts([(appid, title or n, HOME / f"Juegos/{n}/{exe or n + '.x86_64'}")])
    point(first)
    return point, ini


@test
def nothing_crosses_to_the_program_a_shortcut_opens_now():
    """Steam keeps the id. Straight after the change, before the panel looks: no copy listed, none restored, not even
    by its stamp; no queue, capture, edit, record, proposal or history of the game before. All of it is back when the
    shortcut opens that game again, and Restore works."""
    a, p = 3100004567, m.Plugin()
    for exe in (None, "game.x86_64"):  # also when both programs have the same file name
        a += 1
        point, ini = two_programs(a, *(("alfa", "bravo") if exe is None else ("cobalto", "dorado")), exe=exe,
                                  title="Atajo" if exe is None else None)  # (a generic program: its folder is known by the title)
        one, two = ini
        look(a)
        r = run(p.capture_preset(a, "calidad"))
        assert r["ok"], (exe, r, m._find_app(a))
        run(p.set_override(a, "bateria", "Video/ShadowQuality", "Low"))
        run(p.set_fps_target(a, 45))
        run(p.set_tdp_pending(a, None, 11))
        r = run(p.apply_graphics(a, "equilibrado"))
        assert r["ok"], r
        stamp, applied = r["backup"], ini[one].read_text()
        run(p.queue_graphics(a, "calidad"))
        m._set_last(a, gfx_pending="calidad")
        put(m.SESSIONS, json.dumps({str(a): [{"fps": 60}], "77": [1]}))
        put(m.USER_PROFILES_DIR / f"{a}.json", json.dumps({"appid": a, "name": "IA de " + one, "research": True,
                                                         "adapter_verified": False, "presets": {}}))
        point(two)
        for call in (lambda: p.restore_backup(a, stamp), lambda: p.restore_last(a)):
            r = run(call())
            eq((r["ok"], ini[one].read_text(), ini[two].read_text()), (False, applied, INI + f"Owner={two}\n"), r)
        run(p._apply_queued(a, "calidad"))
        eq(ini[two].read_text(), INI + f"Owner={two}\n", "the queued change")
        d, f = look(a)
        eq((f, d["backups"], (d["profile"] or {}).get("name")), ("{install}/settings.ini", [], None))
        run(p._apply_queued(a, "calidad"))  # and once the panel has found the new game's file
        eq(ini[two].read_text(), INI + f"Owner={two}\n", "the queued change, after looking")
        last = m._get_last(a) or {}
        eq([last.get(k) for k in ("gfx_pending", "fps_target", "preset")], [None] * 3)
        eq((m._load_captures(a), m._load_overrides(a), m._get_applied(a)), ({}, {}, None))
        eq((json.loads(m.SESSIONS.read_text()), json.loads(m.PDC_PENDING.read_text()).get(str(a))), ({"77": [1]}, None))
        # the new game's own Optimize and Restore, then back to the first one
        round_trip(a, ini[two], [ini[one]])
        assert run(p.apply_graphics(a, "calidad"))["ok"]
        point(one)
        eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
        eq((m._get_last(a)["fps_target"], bool(m._load_captures(a)), json.loads(m.SESSIONS.read_text())[str(a)]),
           (45, True, [{"fps": 60}]))
        assert run(p.restore_backup(a, stamp))["ok"]
        eq(ini[one].read_text(), INI + f"Owner={one}\n")
        assert "Owner=" + two in ini[two].read_text() and ini[two].read_text() != INI + f"Owner={two}\n", "still its own"


@test
def a_change_of_program_cut_short_is_finished():
    a = 3100004600
    point, ini = two_programs(a, "etna", "fuego")
    look(a)
    stamp = run(m.Plugin().apply_graphics(a, "equilibrado"))["backup"]
    run(m.Plugin().set_fps_target(a, 45))
    point("fuego")
    real = m.custody._move
    for stop in range(1, 6):
        n = [0]

        def cut(src, dst):
            n[0] += 1  # (n and stop are read when it runs)
            if n[0] == stop:
                raise OSError("cut")
            real(src, dst)
        m.custody._move = cut
        try:
            r = run(m.Plugin().restore_backup(a, stamp))
            eq(r["ok"], False, stop)
        finally:
            m.custody._move = real
    eq((look(a)[0]["backups"], (m._get_last(a) or {}).get("fps_target")), ([], None))
    run(m.Plugin().set_fps_target(a, 30))
    point("etna")  # and on the way back: nothing of one ends up in the other's box
    back = [0]

    def cut_coming_back(src, dst):
        if Path(src).is_relative_to(m.OTHER_PROGRAMS):
            back[0] += 1
            if back[0] > 1:  # one file is back in its place, the rest isn't
                raise OSError("cut")
        real(src, dst)
    m.custody._move = cut_coming_back
    try:
        eq(run(m.Plugin().restore_backup(a, stamp))["ok"], False)
    finally:
        m.custody._move = real
    eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
    eq((m._get_last(a)["fps_target"], bool(m._get_applied(a))), (45, True))
    point("fuego")
    eq((look(a)[0]["backups"], m._get_last(a)["fps_target"]), ([], 30))
    eq(m._get_applied(a), None)


@test
def a_session_is_not_kept_for_another_program():
    """The shortcut is changed while the game is open."""
    a, p = 3100004700, m.Plugin()
    point, _ = two_programs(a, "gris", "hierro")
    look(a)

    async def go(change):
        await p._on_start(a)
        for k in ("m0", "boot0", "t0"):
            p._sessions[a][k] -= 3600
        for _ in range(50):
            await p.add_fps(a, 60.0, 55.0, 30)
        if change:
            point("hierro")
        await p._on_exit(a)
    count = lambda: len(m._sessions_all().get(str(a)) or [])  # noqa: E731
    run(go(False))
    eq(count(), 1, "a session of its own is kept")
    run(go(True))
    eq((a in p._sessions, count()), (False, 0))
    point("gris")
    look(a)
    eq(count(), 1, "nor for the game before")


@test
def the_same_install_keeps_its_data():
    """Moved to another folder (the old one is gone and it is the same file, not one like it), or updated in place."""
    a, p = 3100004800, m.Plugin()
    point, ini = two_programs(a, "levante", "poniente")
    look(a)
    assert run(p.capture_preset(a, "calidad"))["ok"]
    put(HOME / "Juegos/levante/levante.x86_64", ELF + b"updated")
    look(a)
    (HOME / "Mudado").mkdir()
    shutil.move(HOME / "Juegos/levante", HOME / "Mudado/levante")
    shortcuts([(a, "Atajo", HOME / "Mudado/levante/levante.x86_64")])
    look(a)
    assert m._load_captures(a), "moved"
    # not a move: a second folder with the same file while the first is still there, or another file of that name
    shutil.copytree(HOME / "Mudado/levante", HOME / "Doble/levante")
    shortcuts([(a, "Atajo", HOME / "Doble/levante/levante.x86_64")])
    look(a)
    eq(m._load_captures(a), {}, "a second copy of the game")
    assert run(p.capture_preset(a, "calidad"))["ok"]
    shutil.rmtree(HOME / "Doble")
    put(HOME / "Tercero/levante/levante.x86_64", ELF + b"another game"), put(HOME / "Tercero/levante/settings.ini")
    shortcuts([(a, "Atajo", HOME / "Tercero/levante/levante.x86_64")])
    look(a)
    eq(m._load_captures(a), {}, "another program with that name")


@test
def programs_that_share_a_prefix_share_nothing_else():
    """The new program is in the shortcut's own prefix, as after an installer: the prefix is the shortcut's, whatever
    it opens, so it proves nothing. What the first one left there is still its file until something rewrites it."""
    p = m.Plugin()
    for k, (alfa_stays, rewritten) in enumerate(((True, True), (True, False), (False, True))):
        a = 3100005600 + k
        first = put(HOME / f"Juegos/alfa{k}/alfa{k}.exe", PE)
        f = put(user(a) / "AppData/Local/Atajo/settings.ini")
        shortcuts([(a, "Atajo", first)])
        look(a)
        assert run(p.capture_preset(a, "calidad"))["ok"]
        stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
        put(m.SESSIONS, json.dumps({str(a): [{"fps": 60}]}))
        m._set_last(a, gfx_pending="calidad")
        first.unlink() if not alfa_stays else None
        second = put(user(a).parents[1] / "Bravo/Bravo.exe", PE)
        shortcuts([(a, "Atajo", second)])
        text = put(f, RICH).read_text() if rewritten else f.read_text()
        for call in (lambda: p.restore_backup(a, stamp), lambda: p.restore_last(a), lambda: p._apply_queued(a, "calidad"),
                     lambda: p.apply_graphics(a, "calidad")):
            r = run(call())
            eq(((r or {}).get("ok", False), f.read_text()), (False, text), (k, r))
        d, found = look(a)
        eq((found, d["can_apply_graphics"]), (None, False), "what the first one left isn't the second one's")
        eq((d["backups"], m._load_captures(a), m._get_applied(a), json.loads(m.SESSIONS.read_text())), ([], {}, None, {}))
        eq((run(p.apply_graphics(a, "calidad"))["ok"], f.read_text()), (False, text), "whose file it is isn't known")
        run(session(p, a, lambda: put(f, RICH + "Bravo=1\n")))  # the new program is seen writing it: its own now
        eq(look(a)[1], "{user}/AppData/Local/Atajo/settings.ini")
        round_trip(a, f)
        shortcuts([(a, "Atajo", put(first, PE))])  # back to the first: the file there is the second one's
        eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
        eq((run(p.restore_backup(a, stamp)).get("code"), f.read_text()), ("outside", RICH + "Bravo=1\n"))
        run(session(p, a, lambda: put(f, INI + "Alfa=1\n")))
        assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


@test
def what_was_only_detected_stays_with_its_program():
    """Nothing was ever applied, so no copy names the file. And a second name for the same file is a second program
    while the first one is there."""
    a = 3100005650
    first = put(HOME / "Juegos/solodet/solodet.exe", PE)
    put(user(a) / "AppData/Local/SD/settings.ini")
    shortcuts([(a, "Atajo", first)])
    assert look(a)[1]
    second = user(a).parents[1] / "Bravo/solodet.exe"
    second.parent.mkdir(parents=True)
    os.link(first, second)
    shortcuts([(a, "Atajo", second)])
    eq(look(a)[1], None)


@test
def what_was_detected_at_close_stays_with_its_program():
    """Played without ever opening its panel."""
    a, p = 3100005660, m.Plugin()
    first = put(HOME / "Juegos/alcierre/alcierre.exe", PE)
    user(a).mkdir(parents=True)
    f = user(a) / "AppData/Local/AC/settings.ini"
    shortcuts([(a, "Atajo", first)])
    run(session(p, a, lambda: put(f)))
    assert m._load_discovered(a)
    shortcuts([(a, "Atajo", put(user(a).parents[1] / "Bravo/bravo.exe", PE))])
    eq((look(a)[1], run(p.apply_graphics(a, "equilibrado"))["ok"], f.read_text()), (None, False, INI))


@test
def a_store_told_to_open_another_game():
    """The same program and prefix: the launch options say which game. Other options say nothing."""
    a, p = 3100005670, m.Plugin()
    store = put(HOME / "Juegos/latienda/latienda.exe", PE)
    f = put(user(a) / "AppData/Local/Fen/settings.ini")
    point = lambda o: shortcuts([(a, "Atajo", store, o)])  # noqa: E731
    point('--exec="launch Fen"')
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    text = f.read_text()
    point('MANGOHUD=1 %command% --exec="launch Fen" -novid')
    eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp], "the same game with other options")
    for other in ('--exec="launch Bruma"', "tienda://launch/77", ""):
        point(other)
        eq((run(p.restore_backup(a, stamp))["ok"], look(a)[0]["backups"], look(a)[1], f.read_text()), (False, [], None, text), other)
    point('--exec="launch Fen"')
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


def owner_changes():
    """{name: (set up as Alfa, change to Bravo, back to Alfa)} for a shortcut whose id and title never change."""
    def link(a):
        exes = [put(HOME / f"Juegos/enlace{a}/{n}.exe", PE + n.encode()) for n in ("Alfa", "Bravo")]
        cur = exes[0].parent / "current.exe"

        def to(e):
            cur.unlink(missing_ok=True)
            cur.symlink_to(e)
        return (lambda: (to(exes[0]), shortcuts([(a, "Atajo", cur)])), lambda: to(exes[1]), lambda: to(exes[0]))

    def folder(a):
        exes = [put(HOME / f"Juegos/carpeta{a}/{n}/juego.exe", PE + n.encode()) for n in ("v1", "v2")]
        cur = exes[0].parents[1] / "actual"

        def to(e):
            cur.unlink(missing_ok=True)
            cur.symlink_to(e.parent)
        return (lambda: (to(exes[0]), shortcuts([(a, "Atajo", cur / "juego.exe")])), lambda: to(exes[1]), lambda: to(exes[0]))

    def accounts(a, same_exe=False):
        exes = [put(HOME / f"Juegos/cuentas{a}/{n}.exe", PE + n.encode()) for n in ("Alfa", "Bravo")]
        second = (a, "Atajo", exes[0], "--game-id bravo") if same_exe else (a, "Atajo", exes[1])
        return (lambda: shortcuts([(a, "Atajo", exes[0]) + (("--game-id alfa",) if same_exe else ())]),
                lambda: shortcuts([second], account="2"), lambda: shutil.rmtree(STEAM / "userdata/2"))

    def options(one, two):
        def make(a):
            exe = put(HOME / f"Juegos/lanzador{a}/Launcher.exe", PE)
            point = lambda o: lambda: shortcuts([(a, "Atajo", exe, o)])  # noqa: E731
            return point(one), point(two), point(one)
        return make
    def target(quoted):
        def make(a):
            exe = put(HOME / f"Juegos/destino{a}/emu.sh", b"#!/bin/sh\n")

            def point(rom):
                shortcuts([(a, "Atajo", exe)])
                f = STEAM / "userdata/1/config/shortcuts.vdf"
                new = f'"{exe}" "{rom}"' if quoted else f"{exe} {rom}"
                put(f, f.read_bytes().replace(f'\x01Exe\0"{exe}"\0'.encode(), f"\x01Exe\0{new}\0".encode()))
            return lambda: point("/roms/alfa.zip"), lambda: point("/roms/bravo.zip"), lambda: point("/roms/alfa.zip")
        return make
    out = {"target": target(True), "target without quotes": target(False), "link": link, "folder link": folder, "accounts": accounts, "accounts, same program": lambda a: accounts(a, True)}
    for one, two in (("--game-id alfa", "--game-id bravo"), ('--exec "launch Alfa"', '--exec "launch Bravo"'),
                     ("--exec 'launch Alfa'", "--exec 'launch Bravo'"), ("--launch alfa", "--launch bravo"),
                     ("--launch=alfa", "--launch=bravo"), ("-applaunch 10", "-applaunch 20"), ("--appid 1", "--appid 2"),
                     ("run alfa", "run bravo"), ("tienda://run/1", "tienda://run/2"), ("alfa", "bravo"),
                     ("MANGOHUD=1 %command% -f --game alfa", "MANGOHUD=1 %command% -f --game bravo"),
                     ("--fullscreen /juegos/alfa.rom", "--fullscreen /juegos/bravo.rom"), ("--game-id alfa", ""),
                     ("-L nucleo.so /roms/a.sfc", "-L nucleo.so /roms/b.sfc"), ("-jar alfa.jar", "-jar bravo.jar"),
                     ("GAME_ID=123 %command%", "GAME_ID=456 %command%"), ("GAMEID=a", "GAMEID=b"), ("--fullscreen alfa", "--fullscreen bravo"),
                     ("--appid=7", "--appid=8"), ("-w 1280 7", "-w 1280 8"), ("Launcher 5", "Launcher2 5"),
                     ("--file=/roms/a.iso", "--file=/roms/b.iso"), ('--no-gui "%RPCS3_GAMEID%:A1"', '--no-gui "%RPCS3_GAMEID%:B1"')):
        out[f"{one} -> {two}"] = options(one, two)
    return out


@test
def one_id_and_title_two_games():
    """What tells them apart is where the program's path leads, the account, or what its launcher is told to open.
    With and without looking first: no copy, queue, capture or history crosses, and Alfa's are all back afterwards."""
    a = 3100014567
    for name, make in owner_changes().items():
        for looks in (True, False):
            a, p, what = a + 1, m.Plugin(), (name, looks)
            alfa, bravo, back = make(a)
            alfa()
            f = put(user(a) / "AppData/Local/Atajo/settings.ini")
            look(a)
            assert run(p.capture_preset(a, "calidad"))["ok"], what
            r = run(p.apply_graphics(a, "equilibrado"))
            assert r["ok"], (what, r)
            put(m.SESSIONS, json.dumps({str(a): [{"fps": 60}]}))
            m._set_last(a, gfx_pending="calidad", fps_target=45)
            bravo()
            put(f, RICH)
            if looks:
                d, found = look(a)
                eq((d["backups"], found, d["can_apply_graphics"]), ([], None, False), what)
            for call in (lambda: p.restore_last(a), lambda: p.restore_backup(a, r["backup"]),
                         lambda: p._apply_queued(a, "calidad"), lambda: p.apply_graphics(a, "calidad")):
                got = run(call()) or {}
                eq((got.get("ok", False), f.read_text()), (False, RICH), what)
            eq((look(a)[0]["backups"], m._load_captures(a), (m._get_last(a) or {}).get("fps_target"),
                m._sessions_all().get(str(a))), ([], {}, None, None), what)
            run(session(p, a, lambda: None))  # a session meanwhile isn't Alfa's either
            if name.startswith("accounts"):  # and whose a file written since is can't be told
                put(f, RICH + "Later=1\n")
                eq((look(a)[1], run(p.apply_graphics(a, "calidad"))["ok"], m._who(a)["conflict"]), (None, False, True), what)
            back()
            eq(([c["stamp"] for c in look(a)[0]["backups"]], m._get_last(a)["fps_target"], bool(m._load_captures(a)),
                m._sessions_all().get(str(a))), ([r["backup"]], 45, True, [{"fps": 60}]), what)
            assert run(p.restore_backup(a, r["backup"]))["ok"], what
            eq(f.read_text(), INI, what)


UNSURE = (("-p Alfa -b Juegos", "-p Bravo -b Juegos"), ("PARTIDA=1 %command%", "PARTIDA=2 %command%"), ("-p 1", "-p 2"),
          ("/g/alfa.sh %command%", "/g/bravo.sh %command%"), ("--alfa", "--bravo"), ("-conf alfa.conf", "-conf bravo.conf"),
          ("gamescope -f /g/alfa.sh %command%", "gamescope -f /g/bravo.sh %command%"),
          ("gamescope -f heroic --game-id alfa -- %command%", "gamescope -f heroic --game-id bravo -- %command%"),
          ("nice -n19 /g/alfa.sh %command%", "nice -n19 /g/bravo.sh %command%"),
          ("mangohud --dlsym /g/alfa.sh %command%", "mangohud --dlsym /g/bravo.sh %command%"),
          ("env -S '/g/alfa.sh' %command%", "env -S '/g/bravo.sh' %command%"), ("env -C /g/alfa %command%", "env -C /g/bravo %command%"),
          ("%command% >/dev/null;./alfa", "%command% >/dev/null;./bravo"), ("%command% 2>&1|./alfa", "%command% 2>&1|./bravo"),
          ("%command% >$(alfa)", "%command% >$(bravo)"), ("%command% # alfa", "%command% # bravo"),
          ("PROTON_REMOTE_DEBUG_CMD=a %command%", "PROTON_REMOTE_DEBUG_CMD=b %command%"),
          ("LD_PRELOAD=/a %command%", "LD_PRELOAD=/b %command%"),
          ("-ini:Engine:[/Script/Engine.X]:r.A=0", "-ini:Engine:[/Script/Engine.X]:r.A=1"),
          ("DXVK_APP=uno %command%", "DXVK_APP=dos %command%"),
          ("STEAM_COMPAT_APP_ID=1 %command%", "STEAM_COMPAT_APP_ID=2 %command%"), ("WINEPREFIX=/a %command%", "WINEPREFIX=/b %command%"),
          ("bash -c 'alfa' -- %command%", "bash -c 'bravo' -- %command%"), ("%command%; ./alfa", "%command%; ./bravo"),
          ("-novid +map uno", "-novid +map dos"), ("lanza 5", "lanza 6"), ("", "-w ancho"), ("", None))


@test
def options_that_may_name_a_game():
    """Nobody can say whether it's another game: nothing is lost or hidden, and whatever depends on which one it is
    waits. With the options as they were, all of it goes on; "search again" starts over with the new ones."""
    a = 3100017000
    for one, two in UNSURE:
        for looks in (True, False):
            a, p, what = a + 1, m.Plugin(), (one, two, looks)
            exe = put(HOME / f"Juegos/quiza{a}/Launcher.exe", PE)

            def point(o):
                shortcuts([(a, "Atajo", exe, o or "")])
                if o is None:  # another folder to start in
                    f = STEAM / "userdata/1/config/shortcuts.vdf"
                    put(f, f.read_bytes().replace(f'StartDir\0"{exe.parent}"'.encode(), b'StartDir\0"/otra/carpeta"'))
            point(one)
            f = put(user(a) / "AppData/Local/Atajo/settings.ini")
            look(a)
            assert run(p.capture_preset(a, "calidad"))["ok"]
            stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
            assert run(p.queue_graphics(a, "bateria"))
            run(p.set_tdp_pending(a, None, 11))
            put(m.SESSIONS, json.dumps({str(a): [{"fps": 60}]}))
            point(two)
            put(f, RICH)
            if looks:
                d, _ = look(a)
                eq((d["can_apply_graphics"], [c["stamp"] for c in d["backups"]]), (False, [stamp]), what)
            for call in (lambda: p.restore_last(a), lambda: p.restore_backup(a, stamp), lambda: p.apply_graphics(a, "calidad"),
                         lambda: p.capture_preset(a, "bateria"), lambda: p.learn_start(a), lambda: p.research_game(a, "x")):
                eq((run(call()).get("code"), f.read_text()), ("identity", RICH), what)
            run(p._apply_queued(a, "bateria"))
            eq((f.read_text(), run(p.queue_graphics(a, "equilibrado")), str(a) in run(p.get_tdp_pending())), (RICH, False, False), what)
            run(session(p, a, lambda: None))
            # as they were: nothing was lost, and what waited goes on
            point(one)
            eq((m._get_last(a)["gfx_pending"], m._sessions_all()[str(a)], str(a) in run(p.get_tdp_pending())),
               ("bateria", [{"fps": 60}], True), what)
            run(p._apply_queued(a, "bateria"))
            assert f.read_text() != RICH, what
            assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI, what
            # the file as SweetSpot left it is the one the copy was taken from, whatever the options say
            run(p.apply_graphics(a, "equilibrado"))
            point(two)
            assert run(p.restore_last(a))["ok"] and f.read_text() == INI, what
            # the player's word: start over. What holds what SweetSpot knows is still the earlier game's
            run(p.forget_detection(a))
            eq(look(a)[1], None, what)
            put(f, RICH + "New=1\n")
            assert look(a)[1], what
            point(one)
            look(a)
            point("-otra cosa" if two else "-x y")
            run(p.set_fps_target(a, 45))  # something is kept, so it asks again
            put(f, RICH + "New=2\n")
            assert run(p.forget_detection(a))["ok"]
            d, found = look(a)
            eq((bool(found), d["backups"], m._load_captures(a), m._sessions_all().get(str(a))), (True, [], {}, None), what)
            round_trip(a, f)
            point(one)
            look(a)
            assert (m.BACKUP_DIR / str(a) / stamp).exists() and m._load_captures(a), what


@test
def back_to_a_game_with_other_options():
    """Another game in between, and the first one again with an option nobody knows: its own data, still unconfirmed."""
    a, p = 3100015050, m.Plugin()
    exe = put(HOME / "Juegos/vuelve/Launcher.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    shortcuts([(a, "Atajo", exe, "--game-id alfa")])
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    shortcuts([(a, "Atajo", exe, "--game-id bravo")])
    look(a)
    shortcuts([(a, "Atajo", exe, "--game-id alfa -x y")])
    put(f, RICH)
    eq(([c["stamp"] for c in look(a)[0]["backups"]], run(p.restore_backup(a, stamp)).get("code"), f.read_text()),
       ([stamp], "identity", RICH))
    shortcuts([(a, "Atajo", exe, "--game-id alfa")])
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


@test
def unsure_options_with_nothing_kept_just_start_over():
    a, p = 3100015060, m.Plugin()
    exe = put(HOME / "Juegos/sinnada/Launcher.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    shortcuts([(a, "Atajo", exe, "-p uno")])
    look(a)
    shortcuts([(a, "Atajo", exe, "-p dos")])
    round_trip(a, f) if look(a)[1] else eq(True, False, "not found")


@test
def whatever_is_kept_makes_it_ask():
    """A limit, a preset being learned, values seen: any of them is some game's, so nothing just starts over. What the
    panel leaves by itself isn't."""
    a, p = 3100016000, m.Plugin()
    exe = put(HOME / "Juegos/algo/Launcher.exe", PE)
    kept = {"a limit waiting": lambda: run(p.set_tdp_pending(a, None, 11)),
            "a limit": lambda: put(m.NATIVE_TDP, json.dumps({str(a): 9})),
            "Learn": lambda: run(p.learn_start(a)),
            **{f.name: (lambda f=f: put(f, json.dumps({str(a): {"x": 1}}))) for f in (m.TUNE_FILE, m.LAB_FILE, m.CRASHES, m.POWER_LOG)},
            **{d.name: (lambda d=d: put(d / f"{a}.json", "{}")) for d in (m.SEEN_DIR, m.PRESETS_SEEN_DIR, m.OVERRIDES_DIR)}}
    for name, keep in {**kept, "nothing": lambda: (lambda w: (run(p.game_state(a, w)), run(p.set_panel_state(a, {"state": "x", **w})) or 1 / 0))({"whose": run(p.get_game(a))["whose"]})}.items():
        a += 1
        user(a).mkdir(parents=True)
        shortcuts([(a, "Atajo", exe, "-p alfa")])
        look(a)
        keep()
        shortcuts([(a, "Atajo", exe, "-p bravo")])
        look(a)
        eq(m._unconfirmed(a), name != "nothing", name)
        if name == "Learn":
            eq(run(p.learn_finish(a)).get("code"), "identity")
        if name.startswith("a limit"):
            eq(run(p.get_tdp_pending()).get(str(a)), None)
        for f in (m.TUNE_FILE, m.LAB_FILE, m.CRASHES, m.POWER_LOG, m.NATIVE_TDP, m.PDC_PENDING):
            f.unlink(missing_ok=True)


@test
def an_interrupted_write_waits_until_the_game_is_known():
    p = m.Plugin()
    for i, state in enumerate(("cut", "unsure", "account")):
        a = 3100016100 + i
        exe = put(HOME / f"Juegos/corte{i}/Launcher.exe", PE)
        f = put(user(a) / "AppData/Local/Atajo/settings.ini")
        shortcuts([(a, "Atajo", exe)])
        look(a)
        r = run(p.apply_graphics(a, "equilibrado"))
        copy, written = m.BACKUP_DIR / str(a) / r["backup"], f.read_bytes()
        put(m._journal(a), json.dumps({"files": [str(f)], "copy": str(copy), "own_copy": True, "state": "replacing",
                                       "written": {str(f): m.filesafe._digest(written)}}))
        vdf = STEAM / "userdata/1/config/shortcuts.vdf"
        whole = vdf.read_bytes()
        if state == "cut":
            put(vdf, whole[:-3])
        elif state == "unsure":
            shortcuts([(a, "Atajo", exe, "-p x")])
            put(f, written + b"Other=1\n")
        else:
            put(STEAM / "userdata/2/config/shortcuts.vdf", b"")
        run(p._recover_pending(set()))
        eq((run(p.restore_backup(a, r["backup"]))["ok"], m._journal(a).exists(), list(copy.parent.glob("journal.outside*"))),
           (False, True, []), state)
        put(vdf, whole)
        put(f, written)
        shutil.rmtree(STEAM / "userdata/2", True)
        run(p._recover_pending(set()))
        eq((f.read_text(), m._journal(a).exists()), (INI, False), state)


@test
def what_waited_is_done_once_the_game_is_known_again():
    """A queued Optimize that met a file half written, or unsure options: done when the panel looks and all is well.
    And a file being written just as the game opens or closes gets a moment."""
    a, p = 3100016200, m.Plugin()
    exe = put(HOME / "Juegos/espera/Launcher.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    vdf = STEAM / "userdata/1/config/shortcuts.vdf"
    shortcuts([(a, "Atajo", exe)])
    look(a)
    whole = vdf.read_bytes()
    assert run(p.queue_graphics(a, "bateria"))
    put(vdf, whole[:-3])
    run(p._apply_queued(a, "bateria"))
    eq(f.read_text(), INI)
    put(vdf, whole)

    async def opened():
        await p.get_game(a)
        for _ in range(100):
            await asyncio.sleep(0.02)
            if f.read_text() != INI:
                return
    run(opened())
    assert f.read_text() != INI and not m._get_last(a).get("gfx_pending")

    async def played():
        put(vdf, whole[:-3])
        asyncio.get_running_loop().call_later(0.5, put, vdf, whole)
        await session(p, a, lambda: put(vdf, whole[:-3]) and asyncio.get_running_loop().call_later(0.5, put, vdf, whole))
    m.SHORTCUTS_WAIT = 5
    try:
        run(played())
    finally:
        m.SHORTCUTS_WAIT = 0
    eq(len(m._sessions_all()[str(a)]), 1)


@test
def playing_while_it_waits_teaches_nothing():
    a, p = 3100016300, m.Plugin()
    exe = put(HOME / "Juegos/ensena/Launcher.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    shortcuts([(a, "Atajo", exe)])
    look(a)
    assert run(p.apply_graphics(a, "equilibrado"))["ok"]
    real = m._battery
    m._battery = lambda: {**real(), "status": "Discharging", "power_w": 12.0, "pct": 50}

    async def go():
        shortcuts([(a, "Atajo", exe, "-p otro")])
        await p._on_start(a)
        for k in ("m0", "boot0", "t0"):
            p._sessions[a][k] -= 3600
        put(f, INI.replace("High", "Ultra"))
        p._watch_graphics(a)
        p._sample_power({a})
        await p._on_exit(a)
    try:
        run(go())
    finally:
        m._battery = real
    shortcuts([(a, "Atajo", exe)])
    look(a)
    assert "Ultra" not in json.dumps(m._load_seen(a)) and str(a) not in (getattr(p, "_power_log", None) or {})


@test
def accounts_that_may_differ():
    """The same program with an option nobody knows in one of them: it asks, also the first time, and "search again" is
    the player's word that it's one game."""
    p = m.Plugin()
    for i, first in enumerate((False, True)):
        a = 3100016400 + i
        exe = put(HOME / f"Juegos/ambas{i}/Launcher.exe", PE)
        f = put(user(a) / "AppData/Local/Atajo/settings.ini")
        shortcuts([(a, "Atajo", exe)])
        if first:
            look(a)
            stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
        shortcuts([(a, "Atajo", exe, "-skipmovies")], account="2")
        try:
            put(f, RICH)
            look(a)
            eq((run(p.apply_graphics(a, "calidad")).get("code"), f.read_text()), ("identity", RICH), first)
            if first:
                eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
            assert run(p.forget_detection(a))["ok"]
            assert look(a)[1], first
            round_trip(a, f)
        finally:
            shutil.rmtree(STEAM / "userdata/2")
        if first:
            shortcuts([(a, "Atajo", exe)])
            eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp], "and the one account's own is back")


@test
def a_file_that_stays_cut_is_not_read_every_time():
    shortcuts([(N1, "X", put(HOME / "Juegos/unavez/unavez.exe", PE))])
    vdf = STEAM / "userdata/1/config/shortcuts.vdf"
    put(vdf, vdf.read_bytes()[:-3])
    m.installs.shortcuts(STEAM)
    reads = []
    real, m.installs._vdf = m.installs._vdf, lambda data: reads.append(1) or real(data)
    try:
        eq((m.installs.shortcuts(STEAM).sure, reads), (False, []))
    finally:
        m.installs._vdf = real


@test
def a_shortcuts_file_that_is_not_whole():
    """Cut anywhere, or unreadable, with and without what was read before, also when it's another account's: which game
    the shortcut opens isn't known, so nothing is written, offered or lost. With it whole, everything goes on."""
    a, p = 3100015800, m.Plugin()
    exe = put(HOME / "Juegos/entero/Launcher.exe", PE)
    f, vdf = put(user(a) / "AppData/Local/Atajo/settings.ini"), STEAM / "userdata/1/config/shortcuts.vdf"
    rows = lambda o: [(a, "Atajo", exe, o), (3100015801, "Otro", exe.with_name("otro.exe"))]  # noqa: E731
    shortcuts(rows("--game-id bravo"))
    bravo = vdf.read_bytes()
    between = bravo.index(b"\x001\0\x02appid")  # right after the first record is closed
    shortcuts(rows("--game-id alfa"))
    alfa = vdf.read_bytes()
    look(a)
    assert run(p.capture_preset(a, "calidad"))["ok"]
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    m._set_last(a, gfx_pending="calidad")
    put(f, RICH)

    def refused(what):
        for call in (lambda: p.restore_backup(a, stamp), lambda: p.restore_last(a), lambda: p.apply_graphics(a, "calidad"),
                     lambda: p.capture_preset(a, "bateria")):
            eq((run(call())["ok"], f.read_text()), (False, RICH), what)
        run(p._apply_queued(a, "calidad"))
        run(session(p, a, lambda: None))
        d, _ = look(a)
        eq((d["backups"], d["can_apply_graphics"], f.read_text(), m._sessions_all().get(str(a))), ([], False, RICH, None), what)
        assert (m.BACKUP_DIR / str(a) / stamp).exists() and m._load_captures(a), what

    def forget():
        m.installs._parsed = (None, [], m.installs.Rows())
    for cached in (True, False):
        for name, data in (("6 bytes", bravo[:-6]), ("1 byte", bravo[:-1]), ("the end", bravo[:-2]), ("between records", bravo[:between]),
                           ("in the options", bravo[:bravo.index(b"bravo") + 2]), ("empty", b""), ("more after it", bravo + b"\0x"),
                           ("two records in one place", bravo.replace(b"\x001\0\x02appid", b"\x000\0\x02appid"))):
            put(vdf, alfa)
            assert m._who(a)
            put(vdf, data)
            forget() if not cached else None
            refused((name, cached))
        put(vdf, alfa)
        assert m._who(a)
        for hidden in (vdf, vdf.parent, vdf.parents[2]):  # it can't be read, or looked for
            mode = hidden.stat().st_mode
            hidden.chmod(0)
            try:
                forget() if not cached else None
                refused((hidden.name, cached))
            finally:
                hidden.chmod(mode)
    # another account's file, which may say otherwise
    second = put(STEAM / "userdata/2/config/shortcuts.vdf", bravo[:-6])
    try:
        refused("another account")
    finally:
        shutil.rmtree(second.parents[1])
    assert m._who(a) and not m._unknown_owner(3100015899)
    shortcuts(rows("--game-id bravo"), account="2")  # it does say otherwise, and then it can't be read or looked for
    second = STEAM / "userdata/2/config/shortcuts.vdf"
    for hidden in (second, second.parent, vdf.parents[2]):
        mode = hidden.stat().st_mode
        hidden.chmod(0)
        try:
            refused(("another account's", hidden.name))
            assert m._unknown_owner(3100015899), "nor of a shortcut never seen"
        finally:
            hidden.chmod(mode)
    shutil.rmtree(second.parents[1])
    put(vdf, bravo)  # whole: it is the other game
    eq((run(p.restore_backup(a, stamp))["ok"], look(a)[0]["backups"], f.read_text()), (False, [], RICH))
    put(vdf, alfa)
    eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


def calm_look(a):
    """A look that only notes which queued Optimize it would let go on: (its data, [presets])."""
    real, resumed = m.Plugin._apply_queued, []

    async def noted(self, appid, preset):
        resumed.append(preset)
    m.Plugin._apply_queued = noted
    try:
        return look(a)[0], resumed
    finally:
        m.Plugin._apply_queued = real


def swap_unseen(vdf, data):
    """Write a file in place so that its inode, size and date say nothing changed."""
    st = vdf.stat()
    assert len(data) == st.st_size, "the test needs both files to be as long"
    with open(vdf, "r+b") as h:
        h.write(data)
    os.utime(vdf, ns=(st.st_atime_ns, st.st_mtime_ns))
    now = vdf.stat()
    eq((now.st_ino, now.st_size, now.st_mtime_ns), (st.st_ino, st.st_size, st.st_mtime_ns))


@contextlib.contextmanager
def blind_stamps(on):
    """on: not even the change time or the drive tell (a clock too coarse, another filesystem)."""
    real = m.installs._stamp
    m.installs._stamp = (lambda f: (str(f),)) if on else real
    try:
        yield
    finally:
        m.installs._stamp = real


@contextlib.contextmanager
def equal_times():
    """Two writes of a file have the same times (a system with coarse ones): only which file it is and its size tell"""
    real = m.installs._stamp
    m.installs._stamp = lambda f: real(f)[:4]
    try:
        yield
    finally:
        m.installs._stamp = real


@contextlib.contextmanager
def two_alike(a, name):
    """A shortcut that opens Alfa: (the file, what it has with Alfa, and with Bravo as long)"""
    vdf = STEAM / "userdata/1/config/shortcuts.vdf"
    alfa, bravo = (put(HOME / f"Juegos/{name}/{x}/{x}.exe", PE) for x in ("alfa1", "bravo"))
    shortcuts([(a, "Atajo", bravo)])
    b = vdf.read_bytes()
    shortcuts([(a, "Atajo", alfa)])
    look(a)
    with equal_times():
        yield vdf, vdf.read_bytes(), b


def read_with(a, meanwhile, times=1):
    """What's told of the program in a read during which that happens, the first times: ([each one looked at], how many reads it took)"""
    n = []

    async def read():
        n.append(1)
        got = [m._who(a)["real"]]
        if len(n) <= times:
            got += meanwhile() or []
        return [*got, m._who(a)["real"]]
    got = run(m.Plugin()._read_of_one(a, read))
    return got and [Path(x).stem for x in got[0]], len(n)


@test
def another_game_and_back_with_the_same_file_size_and_times():
    a = 3100018950
    with two_alike(a, "mismas") as (vdf, alfa, bravo):
        ino = vdf.stat().st_ino

        def there_and_back(looked=True):
            swap_unseen(vdf, bravo)
            got = [m._who(a)["real"]] if looked else []
            swap_unseen(vdf, alfa)
            return got

        def hidden():  # what's there meanwhile can't be read
            vdf.chmod(0)
            try:
                eq(m._who(a), None)
            finally:
                vdf.chmod(0o644)
        eq(read_with(a, there_and_back), (["alfa1"] * 2, 2), "Bravo was read halfway: again, whole")
        eq(read_with(a, there_and_back, 99), (None, m.READ_TRIES), "every time: nothing's told")
        eq(read_with(a, hidden), (["alfa1"] * 2, 2), "nor is it known what it was")
        eq(read_with(a, lambda: there_and_back(False)), (["alfa1"] * 2, 1), "nobody read it: all that's told is Alfa's")
        eq(read_with(a, lambda: None), (["alfa1"] * 2, 1), "and nothing changed")
        eq(vdf.stat().st_ino, ino)


@test
def what_was_there_already_isnt_a_change():
    """The first read of all, one after Steam wrote it with nobody looking, and an account's file that can't be read, or is cut, for good: read once each."""
    a, i = 3100018960, m.installs
    with two_alike(a, "ya") as (vdf, alfa, bravo):
        i._parsed, i._seen = (None, [], i.Rows()), (None, object())
        eq(read_with(a, lambda: None), (["alfa1"] * 2, 1), "cold")
        swap_unseen(vdf, bravo)
        look(a)
        swap_unseen(vdf, alfa)
        was = m._held(a)
        eq([m._who(a)["real"] and m._held(a) == was for _ in range(20)], [True] * 20, "written before it was looked at")
        for name in ("hidden", "cut"):
            second = put(STEAM / "userdata/2/config/shortcuts.vdf", alfa[:-5])
            second.chmod(0 if name == "hidden" else 0o644)
            try:
                was = m._held(a)
                eq([(i.shortcuts(STEAM).sure, m._held(a) == was) for _ in range(20)], [(False, True)] * 20, name)
            finally:
                second.chmod(0o644)
                shutil.rmtree(second.parents[1])
        assert m._held(a) != was


@test
def many_reading_at_once():
    """With the file going from one to the other: two marks that are the same have nothing else read in between, by whoever. And with it still, everybody has the same one."""
    a, i = 3100018970, m.installs
    with two_alike(a, "a la vez") as (vdf, alfa, bravo):
        def still(_):
            was = i.written(STEAM)
            return [was, *(i.written(STEAM) for _ in range(20) if i.shortcuts(STEAM))]
        for _ in range(10):
            i._parsed, i._seen = (None, [], i.Rows()), (None, object())
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                all_of_them = [x for xs in pool.map(still, range(8)) for x in xs]
            eq([x == all_of_them[0] for x in all_of_them], [True] * len(all_of_them), "cold, all at once")
        both = threading.Barrier(2, timeout=0.3)

        class Read(tuple):  # the first time it's read, by two at once: each compares it before the other one has noted it, if nothing stops it
            def __ne__(self, other):
                with contextlib.suppress(threading.BrokenBarrierError):
                    both.wait()
                return tuple.__ne__(self, other)

        i._seen, marks = (None, object()), []
        i.object = lambda: marks.append(object()) or marks[-1]  # (each mark that's made)
        try:
            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda _: i._noted(Read(("one", "read"))), range(2)))
        finally:
            del i.object
        eq([len(marks), i._seen[1] is marks[0]], [1, True], "one mark for what both read")
        done, mixed = threading.Event(), []

        def reads(_):
            for n in range(20000):
                if n >= 150 and mixed:  # (till it has changed while somebody read it)
                    break
                was = i.written(STEAM)
                got = [(i.shortcuts(STEAM).get(a) or {}).get("exe") for _ in range(4)]
                if len(set(got)) > 1:
                    mixed.append(was == i.written(STEAM))

        def writes():
            with open(vdf, "r+b", buffering=0) as h:
                while not done.is_set():
                    for x in (bravo, alfa):
                        os.pwrite(h.fileno(), x, 0)
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            w = pool.submit(writes)
            try:
                list(pool.map(reads, range(4)))
            finally:
                done.set()
            w.result()
        assert mixed, "it did change while it was read"
        eq(any(mixed), False)


@test
def a_shortcut_changed_without_its_date_changing():
    """What was read before is still in memory and the file's date, size and inode are the same. Each action is the
    first thing asked after the change, or comes after a look. The cache is never emptied by the test."""
    p, vdf, a = m.Plugin(), STEAM / "userdata/1/config/shortcuts.vdf", 3100018000
    for one, two, code in (("GAME_ID=123 %command%", "GAME_ID=456 %command%", None), ("-p 1", "-p 2", "identity")):
        for blind in (False, True):
            for account in ("1", "2"):
                a += 1
                with blind_stamps(blind):
                    exe = put(HOME / f"Juegos/sinfecha{a}/Launcher.exe", PE)
                    shortcuts([(a, "Atajo", exe, one)])
                    alfa = vdf.read_bytes()
                    shortcuts([(a, "Atajo", exe, two)])
                    bravo = vdf.read_bytes()
                    put(vdf, alfa)
                    his = put(STEAM / f"userdata/{account}/config/shortcuts.vdf", alfa)
                    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
                    look(a)
                    assert run(p.capture_preset(a, "calidad"))["ok"]
                    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
                    caps = m._load_captures(a)
                    put(f, RICH)
                    calls = {"restore_last": lambda: p.restore_last(a), "restore_backup": lambda: p.restore_backup(a, stamp),
                             "apply": lambda: p.apply_graphics(a, "calidad"), "capture": lambda: p.capture_preset(a, "bateria"),
                             "queued": lambda: p._apply_queued(a, "calidad"), "at close": lambda: session(p, a, lambda: None)}
                    for name, call in calls.items():
                        for looks in (False, True):
                            what = (one, blind, account, name, looks)
                            m._set_last(a, gfx_pending="calidad")
                            assert m._who(a) and not m._not_its_turn(a), what  # in memory, and Alfa's
                            swap_unseen(his, bravo)
                            if looks:
                                eq(look(a)[0]["can_apply_graphics"], False, what)
                            got = run(call()) or {}
                            eq((got.get("ok", False), f.read_text()), (False, RICH), (what, got))
                            if code and account == "1" and name in ("restore_last", "restore_backup", "apply", "capture"):
                                eq(got.get("code"), code, what)
                            swap_unseen(his, alfa)
                            d, resumed = calm_look(a)
                            if name == "queued" or not code and (account == "1" or looks):
                                eq(resumed, ["calidad"], (what, "goes on"))
                            eq(([c["stamp"] for c in d["backups"]], m._load_captures(a), m._get_last(a)["gfx_pending"],
                                f.read_text()), ([stamp], caps, "calidad", RICH), what)
                    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI
                    if account == "2":
                        shutil.rmtree(his.parents[1])


@test
def a_shortcuts_file_that_stops_being_readable():
    """With what it said still in memory, and nothing about the file that shows the change until it's read."""
    p, vdf, a = m.Plugin(), STEAM / "userdata/1/config/shortcuts.vdf", 3100018100
    shortcuts([(a, "Atajo", put(HOME / "Juegos/ilegible/Launcher.exe", PE), "--game-id alfa")])
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    m._set_last(a, gfx_pending="calidad")
    put(f, RICH)
    real = Path.read_bytes

    def fails(self):
        if self == vdf:
            raise OSError(5, "Input/output error")
        return real(self)
    for looks in (False, True):
        for call in (lambda: p.restore_last(a), lambda: p.restore_backup(a, stamp), lambda: p.apply_graphics(a, "calidad"),
                     lambda: p.capture_preset(a, "bateria"), lambda: p._apply_queued(a, "calidad"), lambda: session(p, a, lambda: None)):
            assert m._who(a)
            Path.read_bytes = fails
            try:
                if looks:
                    eq((look(a)[0]["backups"], look(a)[0]["can_apply_graphics"]), ([], False))
                eq(((run(call()) or {}).get("ok", False), f.read_text()), (False, RICH))
            finally:
                Path.read_bytes = real
            d, _ = calm_look(a)
            eq((m._get_last(a)["gfx_pending"], [c["stamp"] for c in d["backups"]]), ("calidad", [stamp]))
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


@test
def a_shortcut_changed_in_the_middle_of_an_action():
    """After the first check, while its files are copied or while it's seen whether the game is open."""
    p, vdf, a = m.Plugin(), STEAM / "userdata/1/config/shortcuts.vdf", 3100018200
    exe = put(HOME / "Juegos/enmedio/Launcher.exe", PE)
    shortcuts([(a, "Atajo", exe, "--game-id bravo")])
    bravo = vdf.read_bytes()
    shortcuts([(a, "Atajo", exe, "--game-id alfas")])
    alfa = vdf.read_bytes()
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    put(f, RICH)
    backup, running = m.filesafe.backup, m._game_running

    def late(real):
        def fn(*args, **kw):
            out = real(*args, **kw)
            if vdf.read_bytes() == alfa:
                swap_unseen(vdf, bravo)
            return out
        return fn
    for call in (lambda: p.restore_backup(a, stamp), lambda: p.apply_graphics(a, "calidad")):
        m.filesafe.backup = late(backup)
        try:
            eq((run(call()).get("code"), f.read_text()), ("outside", RICH))
        finally:
            m.filesafe.backup = backup
        swap_unseen(vdf, alfa)
        look(a)
        eq([x.name for x in (m.BACKUP_DIR / str(a)).iterdir() if x.is_dir()], [stamp], "no copy left behind")
    assert run(p.learn_start(a))["ok"]
    for call in (lambda: p.capture_preset(a, "bateria"), lambda: p.learn_finish(a)):
        m._game_running = late(running)
        try:
            eq(run(call()).get("code"), "outside")
        finally:
            m._game_running = running
        eq(m._load_captures(a), {})
        swap_unseen(vdf, alfa)
        look(a)
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


def alfa_bravo(a, name):
    """(settings file, vdf with Alfa, vdf with Bravo), both files as long, Alfa's in place and looked at."""
    vdf, exe = STEAM / "userdata/1/config/shortcuts.vdf", put(HOME / f"Juegos/{name}/Launcher.exe", PE)
    shortcuts([(a, "Atajo", exe, "--game-id bravo")])
    bravo = vdf.read_bytes()
    shortcuts([(a, "Atajo", exe, "--game-id alfas")])
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    look(a)
    return f, vdf.read_bytes(), bravo


@contextlib.contextmanager
def once_during(holder, name, act):
    """The next call of holder.name does act() before it returns."""
    real, left = getattr(holder, name), [act]

    def fn(*args, **kw):
        out = real(*args, **kw)
        if left:
            left.pop()()
        return out
    setattr(holder, name, fn)
    try:
        yield
    finally:
        setattr(holder, name, real)
    assert not left, f"{name} wasn't called"


def with_look(p, a, change, coro):
    """Run coro() with change() and a look at the game from the panel available to once_during: act()."""
    async def go():
        loop = asyncio.get_running_loop()

        def act():
            change()
            asyncio.run_coroutine_threadsafe(p.get_game(a), loop).result(20)
        r = await coro(act)
        await asyncio.sleep(0.2)
        return r
    return run(go())


@test
def learning_the_presets_of_a_shortcut_that_changes():
    """Its original waits to be put back, and the file is another game's by then: at the game's exit, writing a preset,
    or at the end of a run, also when the panel was opened meanwhile."""
    p, a, vdf = m.Plugin(), 3100018400, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "aprende")
    m._learn_backup(a, f)
    put(f, RICH)
    swap_unseen(vdf, bravo)
    p._learn_owner = {"appid": a, "until": None}
    run(p._on_exit(a))
    eq(f.read_text(), RICH, "at exit")
    try:
        m._learn_write(a, f, {"format": "ini"}, "Video/ShadowQuality", "Low", False)
        raise AssertionError("written")
    except OSError:
        eq(f.read_text(), RICH)
    look(a)
    assert not (m.LEARN_DIR / f"{a}.orig.json").exists(), "it went away with Alfa"
    swap_unseen(vdf, alfa)
    look(a)
    assert m._learn_restore(a) and f.read_text() == INI
    # a run: the second step finds another game
    plan = {"spec": m._load_discovered(a), "pk": "Video/ShadowQuality", "path": str(f), "quoted": False}
    for looks in (False, True):
        async def learn(act):
            p._learn = {"appid": a, "active": True, "steps": [{"word": w} for w in ("Low", "High")], "step": 0, "result": None,
                        "started": asyncio.Event(), "closed": asyncio.Event(), "cancel": False, "owner": m._standing(a)}
            emit = m.decky.emit

            async def opens(kind, what, *rest):
                if rest[-1:] == ("run",):
                    p._learn["started"].set(), p._learn["closed"].set()
                    put(f, RICH)
                    swap_unseen(vdf, bravo)
                    if looks:
                        await p.get_game(a)
            m.decky.emit = opens
            try:
                await p._learn_run(a, plan)
            finally:
                m.decky.emit = emit
        with_look(p, a, lambda: None, learn)
        eq((f.read_text(), p._learn["result"], p._learn["restored"], p._learn["learned"], m._load_preset_snapshots(a)),
           (RICH, "error", False, 0, {}), looks)
        swap_unseen(vdf, alfa)
        look(a)
        assert m._learn_restore(a) and f.read_text() == INI, looks


@test
def a_queued_optimize_stays_with_its_game():
    """The shortcut changes while it waits for its turn, or while its copy is taken; or Steam is just writing its file."""
    p, a, vdf = m.Plugin(), 3100018500, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "cola")
    swap_unseen(vdf, bravo)  # Bravo has settings of its own to write to
    look(a)
    put(f, RICH)
    assert look(a)[1]
    swap_unseen(vdf, alfa)
    look(a)
    m._set_last(a, gfx_pending="calidad")

    async def waits_its_turn():
        lock = p.__dict__.setdefault("_file_locks", {}).setdefault(a, asyncio.Lock())
        await lock.acquire()
        t = asyncio.create_task(p._apply_queued(a, "calidad"))
        await asyncio.sleep(0.1)
        swap_unseen(vdf, bravo)
        lock.release()
        await t
    run(waits_its_turn())
    eq((f.read_text(), (m._get_last(a) or {}).get("gfx_pending"), m._stamps(a)), (RICH, None, []), "Bravo's")
    swap_unseen(vdf, alfa)
    eq((calm_look(a)[1], m._get_last(a)["gfx_pending"]), (["calidad"], "calidad"), "Alfa's, and it goes on")
    mine = RICH + "Alfa=1\n"  # (as Bravo left it, it's Bravo's)
    put(f, mine)
    calm_look(a)
    for looks in (False, True):
        with once_during(m.filesafe, "backup", lambda: swap_unseen(vdf, bravo)):
            run(p._apply_queued(a, "calidad"))
        eq((f.read_text(), m._op_get(a)), (mine, {}), "while copying")
        if looks:
            look(a)
        swap_unseen(vdf, alfa)
        eq((calm_look(a)[1], m._get_last(a)["gfx_pending"], m._op_get(a)), (["calidad"], "calidad", {}), ("goes on", looks))
    with once_during(m.filesafe, "backup", lambda: put(vdf, alfa[:-3])):  # it stays cut
        run(p._apply_queued(a, "calidad"))
    last = m._get_last(a)
    eq((f.read_text(), last["gfx_pending"], last["gfx_waits"], m._op_get(a)), (mine, "calidad", True, {}), "cut")
    put(vdf, alfa)
    m._set_last(a, gfx_waits=None)
    real = m._target_ok
    calls = []

    def for_a_moment(*args):
        calls.append(1)
        return real(*args) if len(calls) != at else False
    for at in (1, 2):  # refused once, for something that's gone when it's looked at again
        calls.clear()
        put(f, mine)
        m._set_last(a, gfx_pending="calidad")
        m._target_ok = for_a_moment
        try:
            run(p._apply_queued(a, "calidad"))
        finally:
            m._target_ok = real
        assert f.read_text() != mine and not m._get_last(a).get("gfx_pending"), at


@test
def the_panel_opened_in_the_middle_of_an_action():
    """The shortcut changes while an action waits, and a look hands its data over before the action goes on: what was
    started for Alfa isn't kept as Bravo's."""
    p, a, vdf = m.Plugin(), 3100018600, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "panel")
    change = lambda: swap_unseen(vdf, bravo)  # noqa: E731

    async def capture(act):
        with once_during(m, "_game_running", act):
            return await p.capture_preset(a, "calidad")

    async def finish(act):
        with once_during(m, "_game_running", act):
            return await p.learn_finish(a)

    async def start(act):
        with once_during(m.discovery, "snapshot", act):
            return await p.learn_start(a)
    async def finish_late(act):
        with once_during(m.discovery, "learn", act):
            return await p.learn_finish(a)
    for name, coro in (("capture", capture), ("learn_finish", finish), ("learn_finish", finish_late), ("learn_start", start)):
        if name == "learn_finish":
            assert run(p.learn_start(a))["ok"]
        eq(with_look(p, a, change, coro).get("code"), "outside", name)
        eq((m._load_captures(a), (m.LEARN_DIR / f"{a}.json").exists()), ({}, False), name)
        swap_unseen(vdf, alfa)
        look(a)
        (m.LEARN_DIR / f"{a}.json").unlink(missing_ok=True)
    # at close: before anything is kept, and while what changed is looked for
    for step in ("between", "_learn_context", "learn"):
        for looks in (False, True):
            shutil.rmtree(m.APPLIED_DIR, True)
            m.SESSIONS.unlink(missing_ok=True)
            (m.DISCOVERED_DIR / f"{a}.json").unlink(missing_ok=True)
            f.unlink(missing_ok=True)

            async def play(act):
                holder = m.discovery if step == "learn" else p
                act = act if looks else change
                if step == "between":
                    return await session(p, a, lambda: (put(f, RICH), change()))
                with once_during(holder, step, act):
                    await session(p, a, lambda: put(f, RICH))
            with_look(p, a, change, play)
            eq((m._load_discovered(a), f.read_text()), (None, RICH), (step, looks))
            if step != "learn":  # (there, the session was already Alfa's and recorded)
                eq(m._sessions_all().get(str(a)), None, (step, looks))
            swap_unseen(vdf, alfa)
            look(a)


@test
def the_checks_at_close_of_a_shortcut_that_changes():
    """With settings applied: it changes, and the panel hands its data over, while the close compares or reads the file.
    No record, seen value or learned value of Alfa's session is kept as Bravo's."""
    p, a, vdf = m.Plugin(), 3100018650, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "comprueba")
    assert run(p.apply_graphics(a, "equilibrado"))["ok"]
    applied = m._get_applied(a)
    applied["at"] -= 7200
    m._save_applied(a, applied)
    for name in ("_compare_applied", "_read_values"):
        async def close(act):
            await p._on_start(a)
            for k in ("m0", "boot0", "t0"):
                p._sessions[a][k] -= 3600
            put(f, RICH + f"By={name}\n")
            if name == "_read_values":  # the last look at the file, once the rest of the close is done
                real = p._close_notice

                async def notice(*args):
                    await real(*args)
                    inner.append(once_during(m, name, act))
                    inner[0].__enter__()
                inner, p._close_notice = [], notice
                try:
                    await p._on_exit(a)
                finally:
                    p._close_notice = real
                    inner[0].__exit__(None, None, None)
            else:
                with once_during(m, name, act):
                    await p._on_exit(a)
        with_look(p, a, lambda: swap_unseen(vdf, bravo), close)
        eq((m._get_applied(a), m._load_seen(a), {k for k in (m._get_last(a) or {}) if k != "obs_epoch"} - {"panel", "obs"}),
           (None, {}, set()), name)
        swap_unseen(vdf, alfa)
        look(a)
        assert m._get_applied(a), name
    c = {"plugged": False, "where": {"device": "generic", "screen": "own", "size": None}, "version": "p"}
    rec = {"opt": "equilibrado", "target": 60, "fps": 40, "limit": 15, "w": 14, "ctx0": c, "ctx1": c}
    was = m._load_tune().get(str(a))

    async def gone():
        return True
    run(p._learn_from(a, rec, gone))
    eq(m._load_tune().get(str(a)), was)
    run(p._learn_from(a, rec))
    assert m._load_tune().get(str(a)) != was


@test
def steam_writes_its_file_while_a_game_closes():
    """For a moment it isn't whole, and it's the same game afterwards: the session, its trial and its queue go on. If it
    stays cut, the session isn't kept, but its trial ends and its queue waits."""
    a, vdf = 3100018670, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, _ = alfa_bravo(a, "momento")
    p = m.Plugin()
    run(p.apply_graphics(a, "equilibrado"))
    ended = []
    engine = type("T", (), {"session": lambda self, appid: {"n": 1}, "close": lambda self, appid, out: ended.append(out["why"]),
                            "launch": lambda self, *args: None, "get": lambda self, appid: None, "want": lambda self, *args: None})()
    p._tr = lambda: engine
    for stays in (False, True):
        ended.clear()
        put(f, RICH)
        m.SESSIONS.unlink(missing_ok=True)
        m._set_last(a, gfx_pending="calidad", gfx_waits=None)
        sleep, waited = asyncio.sleep, []

        async def nap(secs, *args):
            if secs == 1:
                waited.append(1)
                if not stays:
                    put(vdf, alfa)
            await sleep(0)
        m.SHORTCUTS_WAIT = 2
        asyncio.sleep = nap
        try:
            with once_during(p, "_learn_context", lambda: put(vdf, alfa[:-3])):
                run(session(p, a, lambda: None))
        finally:
            asyncio.sleep, m.SHORTCUTS_WAIT = sleep, 0
        last = m._get_last(a)
        eq((bool(waited), len(m._sessions_all().get(str(a)) or []), len(ended), last["gfx_pending"], bool(last.get("gfx_waits"))),
           (True, 0 if stays else 1, 1, "calidad", stays), stays)
        put(vdf, alfa)
    eq(calm_look(a)[1], ["calidad"])


@test
def a_shortcut_that_changes_late_in_the_close_holds_nobody_up():
    """Something is queued, or Optimize is pressed during the close: neither waits for the other. A file that stays cut
    is waited for once."""
    p, a, vdf = m.Plugin(), 3100018680, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "tarde")
    run(p.apply_graphics(a, "equilibrado"))
    applied = m._get_applied(a)
    m._save_applied(a, {**applied, "at": applied["at"] - 7200})
    m._set_last(a, gfx_pending="calidad")
    was, m.CLOSED_WAIT_S = m.CLOSED_WAIT_S, 5

    async def close(pressed):
        await p._on_start(a)
        p._watch_active = {a}
        with once_during(m, "_compare_applied", lambda: (time.sleep(0.3), swap_unseen(vdf, bravo))):
            t0 = time.monotonic()
            t = asyncio.create_task(p.apply_graphics(a, "calidad")) if pressed else None
            await asyncio.sleep(0.1)
            await p._on_exit(a)
            took = time.monotonic() - t0
        p._watch_active = set()
        if t:
            eq(((await t)["ok"], f.read_text()), (False, before))
            await asyncio.sleep(0.2)
            eq(m._standing(a), m._tenant(m._who(a)), "its data went away")
        return took
    try:
        for pressed in (False, True):
            before = f.read_text()
            took = run(close(pressed))
            assert took < 3, (pressed, took)
            swap_unseen(vdf, alfa)
            calm_look(a)
    finally:
        m.CLOSED_WAIT_S = was
    naps, sleep = [], asyncio.sleep

    async def nap(secs, *args):
        naps.append((secs, asyncio.current_task().get_coro().__name__))
        await sleep(0)
    m.SHORTCUTS_WAIT, asyncio.sleep = 5, nap
    try:
        with once_during(m, "_compare_applied", lambda: put(vdf, alfa[:-3])):
            run(session(p, a, lambda: None))
    finally:
        m.SHORTCUTS_WAIT, asyncio.sleep = 0, sleep
    eq(naps.count((1, "session")), 5, "the close waits once")
    its = naps.count((1, "_launch_notice"))  # (no real time goes by here, so its moment comes as the game's still open. It's a task of its own: the close doesn't wait for it)
    assert its in (0, 5), f"nor does the launch's notice wait more than once: {its}"
    eq(sum(s == 1 for s, _ in naps), 5 + its, "and nobody else does")


@test
def a_search_that_ends_when_it_is_another_game():
    p, a, vdf = m.Plugin(), 3100018690, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "busca")
    (m.DISCOVERED_DIR / f"{a}.json").unlink()

    async def detect(act):
        with once_during(m, "_discover", act):
            await p.get_game(a)
    with_look(p, a, lambda: (swap_unseen(vdf, bravo), f.unlink()), detect)
    eq((m._load_discovered(a), m._install_note(a).get("file")), (None, None))
    # nothing noted about whose it is (its record was lost while it was open): the session is still its own
    swap_unseen(vdf, alfa)
    look(a)
    run(session(p, a, m.INSTALLS.unlink))
    eq(len(m._sessions_all()[str(a)]), 1)


@test
def a_shortcut_steam_has_not_written_yet():
    """Just added: Steam knows it, its file doesn't. It's looked at like before, and noting where its folders are isn't a
    change of game."""
    a, p = 3100018695, m.Plugin()
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    assert look(a)[1]
    round_trip(a, f)
    (m.DISCOVERED_DIR / f"{a}.json").unlink()
    m.INSTALLS.unlink(missing_ok=True)
    run(session(p, a, lambda: put(f, RICH)))
    assert m._load_discovered(a) and len(m._sessions_all()[str(a)]) == 1


@test
def an_interrupted_write_of_a_shortcut_that_changes_while_it_waits():
    p, a, vdf = m.Plugin(), 3100018700, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "cortado")
    copy = m.BACKUP_DIR / str(a) / run(p.apply_graphics(a, "equilibrado"))["backup"]
    written = f.read_bytes()
    put(m._journal(a), json.dumps({"files": [str(f)], "copy": str(copy), "own_copy": True, "state": "replacing",
                                   "written": {str(f): m.filesafe._digest(written)}}))
    with once_during(m, "_game_running", lambda: swap_unseen(vdf, bravo)):
        eq(run(p.apply_graphics(a, "calidad")).get("code"), "outside")
    eq((f.read_bytes(), copy.exists(), m._journal(a).exists()), (written, True, True), "it waits for its game")
    swap_unseen(vdf, alfa)
    look(a)
    m._recover(a)
    eq((f.read_text(), m._journal(a).exists()), (INI, False))


@test
def what_was_read_while_it_was_being_written():
    """The file changes between two of its reads: that read isn't relied on, and the next one is."""
    a, vdf = 3100018800, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "escribiendo")
    swap_unseen(vdf, alfa)  # (another stamp: it has to be worked out again)
    with once_during(m.installs, "_vdf", lambda: swap_unseen(vdf, bravo)):
        assert not m.installs.shortcuts(STEAM).sure
    assert m.installs.shortcuts(STEAM).sure and m._other_program(a)
    # a game's folder that changed with its date put back is looked at again too
    d = put(HOME / "Juegos/fecha/uno.x86_64", ELF).parent
    was, st = m._scan(d)["platform"], d.stat()
    (d / "uno.x86_64").unlink()
    put(d / "dos.exe", PE)
    os.utime(d, ns=(st.st_atime_ns, st.st_mtime_ns))
    eq((was, m._scan(d)["platform"]), ("native", "windows"))


@test
def the_shortcuts_are_worked_out_once():
    """The panel reads the file each time, but only parses it when it changes. The stamp tells the drive and the change
    time too."""
    a, vdf = 3100018300, STEAM / "userdata/1/config/shortcuts.vdf"
    shortcuts([(a, "Atajo", put(HOME / "Juegos/unavez/Launcher.exe", PE), "-p 1")])
    look(a)
    times, real = [], m.installs._vdf
    m.installs._vdf = lambda data: times.append(1) or real(data)
    try:
        look(a), look(a)
        eq(len(times), 0)
        swap_unseen(vdf, vdf.read_bytes().replace(b"-p 1", b"-p 2"))
        look(a), look(a)
        eq(len(times), 1)
    finally:
        m.installs._vdf = real
    same = dict(st_dev=1, st_ino=2, st_size=3, st_mtime_ns=4, st_ctime_ns=5)
    stamps = [m.installs._stamp(type("F", (), {"stat": lambda self, v=v: type("S", (), v)(), "__str__": lambda self: "f"})())
              for v in (same, {**same, "st_dev": 9}, {**same, "st_ctime_ns": 9})]
    eq(len(set(stamps)), 3)


@test
def a_steam_games_folder_while_the_shortcuts_are_not_whole():
    """A native folder another install could answer to: not written while that can't be told, and not forgotten."""
    a, _ = steam("Quizas Doble", {"qd.x86_64": ELF})
    f = put(HOME / ".config/Quizas Doble/settings.ini")
    shortcuts([(N1, "Nada", put(HOME / "Juegos/nada3/nada3.exe", PE))])
    assert look(a)[1]
    vdf = STEAM / "userdata/1/config/shortcuts.vdf"
    whole = vdf.read_bytes()
    put(vdf, whole[:-3])
    eq((run(m.Plugin().apply_graphics(a, "equilibrado"))["ok"], f.read_text()), (False, INI))
    look(a)
    assert m._load_discovered(a)
    put(vdf, whole)
    round_trip(a, f)


EVERYDAY = ("-screen-width 1280 -screen-height 800 -screen-fullscreen 1", "-vsync 0", "SteamDeck=0 %command%",
            "WINE_FULLSCREEN_FSR=1 mesa_glthread=true vblank_mode=0 %command%", "strangle 60 %command%", "taskset 0xff %command%",
            "nice -n 5 %command%", "ENABLE_GAMESCOPE_WSI=1 PROTON_LOG_DIR=/tmp DXVK_STATE_CACHE_PATH=/x %command%",
            "LD_PRELOAD=\"\" %command%", "%command% >/dev/null 2>&1", "-nosound", "-resolution 1280 800", "%command% -res 1280 800", "/windowed", "%command% /dx11", "-w 1280 -h 720 -windowed",
            "%command% > /tmp/log 2>&1", "gamescope -W 1280 -S fit --fsr-sharpness=5 -- %command%", "mangohud", "gamemoderun mangohud", "+fps_max 60",
            "PROTON_USE_WINED3D=1 WINEDLLOVERRIDES=\"dxgi=n,b\" %command%", "~/lsfg %command%", "~/fgmod/fgmod %command%",
            "switcherooctl launch %command%", "%command% -windowed -w 1280 -h 720", "env PROTON_LOG=1 mangohud %command%",
            "gamescope -w 1920 -h 1080 -f -- mangohud %command%", "DXVK_ASYNC=1 mangohud gamemoderun %command% -novid -high")


@test
def nothing_unknown_passes_for_nothing():
    """The rule, not a list of cases: put something SweetSpot can't know anywhere among everyday options, in any shape,
    and another one in its place is always noticed."""
    import shlex
    shapes = ("{}", "-{}", "--{}", "/{}", "+{}", "-x {}", "--x={}", "X={}", "/g/{}.sh", "'{} {}'", "-- {}", "; {}", "&& {}", "| {}", "# {}",
              "> {}", ">{}", "2>&1;{}", ">/dev/null;{}", "$({})", "`{}`", "-w {}", "-res 1 {}", "--title {}", "-f {}", "%{}%", "{}.cfg", "-conf {}.cfg",
              "PROTON_{}_ID=1", "env {}", "mangohud {}", "strangle {}", "-n {}", "--dlsym {}", "launch {}", "WINEPREFIX=/{}", "é{}")
    n = 0
    for o in ("", *EVERYDAY):
        try:
            words = [shlex.quote(w) if w not in (">", "2>&1") and "%" not in w else w for w in shlex.split(o)]
        except ValueError:
            continue
        for at in range(len(words) + 1):
            for shape in shapes:
                one, two = (" ".join([*words[:at], shape.replace("{}", x), *words[at:]]) for x in ("alfa", "bravo"))
                assert m.installs.picks(one) != m.installs.picks(two), (one, two)
                n += 1
        # and in the target's own arguments
        assert m.installs.picks(o, "alfa") != m.installs.picks(o, "bravo"), o
    assert n > 3000, n


@test
def everyday_options_change_nothing():
    a, p = 3100015100, m.Plugin()
    exe = put(HOME / "Juegos/diario/diario.exe", PE)
    f = put(user(a) / "AppData/Local/Diario/settings.ini")
    shortcuts([(a, "Diario", exe)])
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    for o in EVERYDAY:
        shortcuts([(a, "Diario", exe, o)])
        put(f, RICH)  # rewritten by the game since
        eq([c["stamp"] for c in look(a)[0]["backups"]][-1:], [stamp], o)
        r = run(p.restore_backup(a, stamp))
        eq((r["ok"], f.read_text()), (True, INI), (o, r))


@test
def the_panel_opened_after_changing_a_shortcut_in_play():
    """Alfa is open, the shortcut is changed, the panel looks, and then Alfa closes and saves its settings."""
    a, p = 3100015200, m.Plugin()
    first = put(HOME / "Juegos/enjuego/alfa.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    shortcuts([(a, "Atajo", first)])
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]

    async def go():
        await p._on_start(a)
        for k in ("m0", "boot0", "t0"):
            p._sessions[a][k] -= 3600
        for _ in range(50):
            await p.add_fps(a, 60.0, 55.0, 30)
        shortcuts([(a, "Atajo", put(HOME / "Juegos/enjuego2/bravo.exe", PE))])
        await p.get_game(a)
        await p.list_games()
        put(f, RICH)
        await p._on_exit(a)
    run(go())
    eq((m._sessions_all().get(str(a)), look(a)[1], run(p.apply_graphics(a, "calidad"))["ok"], f.read_text()), (None, None, False, RICH))
    shortcuts([(a, "Atajo", first)])
    look(a)
    eq(m._sessions_all().get(str(a)), None)
    assert run(p.restore_backup(a, stamp))["ok"]


@test
def the_label_and_the_list_are_of_one_game():
    """The shortcut is made to open Bravo while SweetSpot looks at Alfa for the game's page or for the list: Alfa's state is never told as Bravo's."""
    p, real = m.Plugin(), m._game_eval
    for n, how in enumerate(("game_status", "list_games")):
        for times in (0, 1, 99):  # (99: it won't stay the same one)
            a, other = 3100015250 + 10 * n + min(times, 2), 3100015280 + 10 * n + min(times, 2)
            put(user(a) / "AppData/Local/Atajo/settings.ini")
            alfa, bravo, fixed = (put(HOME / f"Juegos/{how}{times}/{x}.exe", PE) for x in ("alfa", "bravo", "fijo"))

            def opens(exe, a=a, other=other, fixed=fixed):
                shortcuts([(a, "Atajo", exe), (other, "Otro", fixed)], write=anew)

            def told(x):
                r = run(p.game_status(x)) if how == "game_status" else next((g for g in run(p.list_games()) if g["appid"] == x), None)
                return r and [r["gfx_optimized"], r["eval"] and [r["eval"]["goal"], r["eval"]["perf"]["target"]]]
            opens(alfa)
            look(a)
            assert run(p.apply_graphics(a, "equilibrado"))["ok"]
            run(p.set_game_goal(a, "equilibrado"))
            run(p.set_fps_target(a, 41))
            opens(bravo)
            look(a)
            run(p.set_game_goal(a, "calidad"))
            run(p.set_fps_target(a, 33))
            opens(alfa)
            look(a)
            look(other)
            run(p.set_game_goal(other, "bateria"))
            run(p.set_fps_target(other, 44))
            eq(told(a), ["equilibrado", ["equilibrado", 41]], (how, times))
            left = [times]

            def slow(x, *k, **kk):
                out = real(x, *k, **kk)
                if x == a and left[0]:
                    left[0] -= 1
                    opens(bravo if left[0] % 2 == 0 else alfa)
                return out
            m._game_eval = slow
            try:
                got = told(a)
            finally:
                m._game_eval = real
            if times == 1:
                eq([got[1], told(a)], [["calidad", 33], got], (how, "Bravo's own"))
            elif times:
                eq(got, [None, None], (how, "it's there, and nothing's said of it"))
                assert left[0] >= 99 - m.READ_TRIES - 1, "nor is it looked at for ever"
            else:
                eq(got, ["equilibrado", ["equilibrado", 41]], (how, "nothing changed"))
            eq(told(other)[1], ["bateria", 44], (how, "the other shortcut's is its own all along"))
            if times:
                continue
            seen = []

            def there_and_back(x, *k, **kk):
                if x != a:
                    return real(x, *k, **kk)
                seen.append(x)
                if len(seen) > 1:
                    return real(x, *k, **kk)
                opens(bravo)
                try:
                    return {**(real(x, *k, **kk) or {}), "goal": "of Bravo"}
                finally:
                    opens(alfa)
            m._game_eval = there_and_back
            try:
                eq([told(a), len(seen)], [["equilibrado", ["equilibrado", 41]], 2], (how, "Alfa's again by the end: what was read halfway isn't told"))
            finally:
                m._game_eval = real
            if how != "list_games":
                continue
            thread, moved = asyncio.to_thread, []

            async def and_then(f, *k, **kk):
                out = await thread(f, *k, **kk)
                if not moved and isinstance(out, tuple) and a in (out[0] or {}):  # (its row's just been read)
                    moved.append(a)
                    opens(bravo)
                    p._settle_install(a)  # another call saw to it: its data are Bravo's already
                return out
            asyncio.to_thread = and_then
            try:
                eq([told(a)[1], moved], [["calidad", 33], [a]], "changed, and settled by another call, just after it was read")
            finally:
                asyncio.to_thread = thread
            opens(alfa)
            eq(told(a), ["equilibrado", ["equilibrado", 41]])

            async def busy():  # Alfa's files are being written as the shortcut changes: the list doesn't wait, nor tells one's as the other's
                async with p.__dict__.setdefault("_file_locks", {}).setdefault(a, asyncio.Lock()):
                    opens(bravo)
                    return await asyncio.wait_for(p.list_games(), 20)
            rows = {g["appid"]: g for g in run(busy())}
            eq([rows[a].get("unsettled"), rows[a]["eval"], rows[a]["panel"], rows[a]["goal"], rows[other]["eval"]["perf"]["target"]], [True, None, None, None, 44])
            p.__dict__["_file_locks"].pop(a)  # (it was of that loop)
            eq(told(a)[1], ["calidad", 33], "and once they are")


@test
def data_from_before_is_tied_to_its_program_at_start():
    """An earlier version noted no owner, and the panel isn't opened before the shortcut changes."""
    a, p = 3100015300, m.Plugin()
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    exe = put(HOME / "Juegos/antes/alfa.exe", PE)
    shortcuts([(a, "Atajo", exe)])
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    man = m.BACKUP_DIR / str(a) / stamp / "manifest.json"
    put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k not in ("owner", "where")}))
    m.INSTALLS.unlink()
    p._settle_installs()  # at start
    run(p.list_games())
    shortcuts([(a, "Atajo", put(HOME / "Juegos/antes2/bravo.exe", PE))])
    put(f, RICH)
    eq((run(p.restore_backup(a, stamp))["ok"], look(a)[0]["backups"], f.read_text()), (False, [], RICH))


@test
def a_card_that_is_out_the_first_time():
    a, p = 3100015400, m.Plugin()
    card, mount = HOME / "tarjeta-real", HOME / "tarjeta"
    put(card / "Juegos/fuera/fuera.exe", PE)
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    mount.symlink_to(card)
    shortcuts([(a, "Atajo", mount / "Juegos/fuera/fuera.exe")])
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    man = m.BACKUP_DIR / str(a) / stamp / "manifest.json"
    put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k != "owner"}))
    m.INSTALLS.unlink()
    for is_in in (False, True, False, True):
        mount.symlink_to(card) if is_in and not mount.is_symlink() else None
        mount.unlink() if not is_in else None
        eq(len(look(a)[0]["backups"]), int(is_in))
        assert (m.BACKUP_DIR / str(a) / stamp).exists()
    assert run(p.restore_backup(a, stamp))["ok"] and f.read_text() == INI


@test
def a_third_program_after_a_change_cut_short():
    a, p = 3100015500, m.Plugin()
    exe = {n: put(HOME / f"Juegos/tres{n}/{n}.exe", PE) for n in "abc"}
    put(user(a) / "AppData/Local/Atajo/settings.ini")
    point = lambda n: shortcuts([(a, "Atajo", exe[n])])  # noqa: E731
    for n, fps in (("a", 41), ("b", 52)):
        point(n)
        look(a)
        run(p.set_fps_target(a, fps))
    point("a")
    look(a)
    point("b")
    real, m.custody.bring_back = m.custody.bring_back, _blocked
    try:
        run(p.game_status(a))
        put(m.SESSIONS, json.dumps({str(a): ["gap"]}))
        m._set_last(a, fps_target=99)  # something written meanwhile
    finally:
        m.custody.bring_back = real
    point("c")
    run(p.set_fps_target(a, 33))
    for n, fps in (("c", 33), ("b", 52), ("a", 41)):
        point(n)
        look(a)
        eq((m._get_last(a) or {}).get("fps_target"), fps, n)
    # a damaged file in a box doesn't hold the shortcut back
    point("b")
    put(m.SESSIONS, json.dumps({str(a): [1]}))
    look(a)
    point("a")
    look(a)
    for f in (m.OTHER_PROGRAMS / str(a)).glob("*/shared/sessions.json"):
        put(f, "")
    point("b")
    look(a)
    eq((m._get_last(a)["fps_target"], m._install_note(a).get("moving")), (52, None))
    # written while what the first one had was only half put away
    put(m.SESSIONS, json.dumps({str(a): [2]}))
    real_write, m.custody.write = m.custody.write, lambda path, data: (
        _blocked() if "shared" in str(path) else real_write(path, data))
    point("c")
    try:
        run(p.game_status(a))
        m._set_last(a, fps_target=99)
    finally:
        m.custody.write = real_write
    point("b")
    look(a)
    eq((m._get_last(a)["fps_target"], m._sessions_all().get(str(a))), (52, [2]))


@test
def accounts_that_disagree_while_nothing_is_known():
    """The disagreement was there before SweetSpot saw the shortcut: nothing is detected or written."""
    a, p = 3100005900, m.Plugin()
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    shortcuts([(a, "Atajo", put(HOME / "Juegos/uno9/uno9.exe", PE))])
    shortcuts([(a, "Atajo", put(HOME / "Juegos/dos9/dos9.exe", PE))], account="2")
    try:
        d, found = look(a)
        eq((found, d["can_apply_graphics"], run(p.apply_graphics(a, "equilibrado"))["ok"], f.read_text()), (None, False, False, INI))
        run(session(p, a, lambda: put(f, RICH)))
        eq(look(a)[1], None)
        shortcuts([(a, "Atajo", "")], account="3")
        assert m._who(a)["conflict"], "a third one without a program settles nothing"
    finally:
        shutil.rmtree(STEAM / "userdata/2"), shutil.rmtree(STEAM / "userdata/3", True)
    eq(look(a)[1], "{user}/AppData/Local/Atajo/settings.ini", "once they agree")
    # the same program and game in both, with other options that say nothing: no disagreement
    exe = HOME / "Juegos/uno9/uno9.exe"
    shortcuts([(a, "Atajo", exe, "-novid")])
    shortcuts([(a, "Atajo", exe, "MANGOHUD=1 %command% -dx11")], account="2")
    try:
        round_trip(a, f)
    finally:
        shutil.rmtree(STEAM / "userdata/2")


@test
def a_program_whose_link_leads_nowhere():
    """Not known which game it is for now: nothing is written or offered, and nothing changes hands."""
    a, p = 3100005910, m.Plugin()
    exe = put(HOME / "Juegos/nada9/Alfa.exe", PE)
    cur = exe.parent / "current.exe"
    cur.symlink_to(exe)
    shortcuts([(a, "Atajo", cur)])
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    look(a)
    r = run(p.apply_graphics(a, "equilibrado"))
    put(f, RICH)
    cur.unlink()
    cur.symlink_to(exe.parent / "missing.exe")
    eq((run(p.restore_backup(a, r["backup"]))["ok"], look(a)[0]["backups"], f.read_text()), (False, [], RICH))
    assert (m.BACKUP_DIR / str(a) / r["backup"]).exists(), "still in its place"
    cur.unlink()
    cur.symlink_to(exe)
    eq([c["stamp"] for c in look(a)[0]["backups"]], [r["backup"]])
    assert run(p.restore_backup(a, r["backup"]))["ok"]


@test
def what_a_launcher_is_told_to_open():
    pick = m.installs.picks
    same = [("--game-id alfa", "--game-id=alfa", "-gameid alfa", "MANGOHUD=1 %command% --game-id 'alfa' -novid", "-dx11 --game_id alfa"),
            ('--exec="launch Fen"', "--exec 'launch Fen'", '--exec "launch Fen" -novid'),
            ("", "-novid", "PROTON_LOG=1 mangohud %command%", "gamemoderun %command% -w 1280 -h 720", "-w 1280", "DXVK_HUD=1 -dx11",
             "%command% +fps_max 60", "gamescope -w 1280 -- %command%")]
    keys = [{pick(o) for o in group} for group in same]
    eq({k[1] for g in keys for k in g}, {""}, "nothing left unsure")
    eq([len(k) for k in keys], [1, 1, 1], [sorted((pick(o), o) for o in g) for g in same])
    eq(len(set.union(*keys)), 3)
    # nothing of the options is kept: only a digest of what says which game
    a, secret = 3100005920, "S3CR3T-token"
    f = put(user(a) / "AppData/Local/Atajo/settings.ini")
    exe = put(HOME / "Juegos/privado/privado.exe", PE)
    for o in (f"tienda://run/7?auth={secret}", f"--password {secret} --game-id 9"):
        shortcuts([(a, "Atajo", exe, o)])
        look(a)
        run(m.Plugin().apply_graphics(a, "equilibrado"))
        put(f, INI)
    for base in (m.INSTALLS.parent, m.BACKUP_DIR.parent):
        for x in base.rglob("*"):
            assert not x.is_file() or secret.encode() not in x.read_bytes(), x


@test
def the_same_program_by_another_path_or_a_lost_note():
    a, p = 3100005680, m.Plugin()
    point, ini = two_programs(a, "ruta", "senda")
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    (HOME / "Acceso").symlink_to(HOME / "Juegos/ruta")
    shortcuts([(a, "Atajo", HOME / "Acceso/ruta.x86_64")])
    eq([c["stamp"] for c in look(a)[0]["backups"]], [stamp])
    put(m.INSTALLS, '{"cut')  # damaged: the copies say whose they are
    point("senda")
    eq(run(p.restore_backup(a, stamp))["ok"], False, "nor while it isn't known")
    damaged_for_a_while(a)
    eq((run(p.restore_backup(a, stamp))["ok"], look(a)[0]["backups"], ini["senda"].read_text()), (False, [], INI + "Owner=senda\n"))


@test
def restore_after_the_folder_stops_saying_whose_it_is():
    """Renamed, another shortcut to the folder, or an update with one more program: the file hasn't moved."""
    p = m.Plugin()
    for i, change in enumerate(("rename", "second", "update")):
        a = 3100005690 + i
        exe = put(HOME / f"Juegos/mihojuego{i}/game.x86_64", ELF)
        f = put(exe.parent / "settings.ini")
        shortcuts([(a, f"mihojuego{i}", exe)])
        look(a)
        assert run(p.apply_graphics(a, "equilibrado"))["ok"]
        rows = [(a, "Otro nombre" if change == "rename" else f"mihojuego{i}", exe)]
        extra = put(exe.parent / "tools/editor.x86_64", ELF) if change != "rename" else None
        shortcuts(rows + ([(3100005699, "Editor", extra)] if change == "second" else []))
        eq(m._find_app(a)["install_dir"], None, change)
        r = run(p.restore_last(a))
        eq((r["ok"], f.read_text()), (True, INI), (change, r))


@test
def a_damaged_shared_file_does_not_block_a_change():
    a, p = 3100005710, m.Plugin()
    point, ini = two_programs(a, "tizon", "umbria")
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    put(m.CRASHES, "{broken")
    point("umbria")
    try:
        eq(look(a)[0]["backups"], [])
        round_trip(a, ini["umbria"], [ini["tizon"]])
        aside = list(m.CRASHES.parent.glob("crashes.json.damaged-*"))
        eq([x.read_text() for x in aside], ["{broken"], "kept whole aside")
        for x in aside:
            x.unlink()
        # one that can't be read for now: nothing is moved, and pointing back finds everything
        put(m.CRASHES, "{}")
        m.CRASHES.chmod(0)
        point("tizon")
        eq(run(p.restore_backup(a, stamp))["ok"], False)
        point("umbria")
        assert look(a)[0]["backups"]
    finally:
        m.CRASHES.chmod(0o644)
        m.CRASHES.unlink()


@test
def a_stale_learn_original_is_never_written_elsewhere():
    a, _ = steam("Aprendiz", {"ap.x86_64": ELF})
    f = put(HOME / ".config/Aprendiz/settings.ini", RICH)
    look(a)
    elsewhere = put(OWN / "gone/settings.ini", INI)
    put(m.LEARN_DIR / f"{a}.orig.json", json.dumps({"path": str(elsewhere), "hex": INI.encode().hex(), "mtime": 1,
                                                    "at": time.time()}))
    for call in (lambda: m._learn_stale_mark(a, f), lambda: m._learn_backup(a, f)):
        try:
            call()
            raise AssertionError("went on")
        except OSError:
            pass
    eq((f.read_text(), elsewhere.read_text()), (RICH, INI))


@test
def inodes_used_again_are_not_the_same_folder():
    was = {"dev": 1, "chain": [10, 11], "held": {"a": 1, "b": 2, "c": 3}, "changed": {"chain": [5, 6], "held": {"a": 7, "b": 8, "c": 9}}}
    same, like = m.installs.same_marks, m.installs._like_marks
    for now, ok in (({**was, "held": {"a": 1, "b": 2, "c": 9}}, True), ({**was, "held": {"a": 7, "b": 8, "c": 9}}, False),
                    ({**was, "chain": [10, 12]}, False), ({**was, "dev": 2}, False), ({}, False)):
        eq((same(was, now), like(was, now)), (ok, ok), now)
    # half of them, or all, with no change of theirs, is another folder in the first one's place
    new = {"chain": [15, 16], "held": {"a": 17, "b": 18, "c": 19}}
    two = {**was, "held": {"a": 1, "b": 2}}
    for held in ({"a": 1, "b": 9}, {"a": 1, "b": 2}):
        eq((same(two, {**two, "held": held, "changed": new}), like(two, {**two, "held": held, "changed": new})), (False, True), held)
    eq(same(two, {**two, "held": {"a": 1, "b": 9}, "changed": {**new, "held": {"a": 7, "b": 18}}}), True, "one of two is written anew, and the other is as it was")
    eq((same(was, {**was, "changed": new}), like(was, {**was, "changed": new})), (False, True))
    for some in ({**new, "chain": [15, 6]}, {**new, "held": {"a": 17, "b": 8, "c": 19}}):
        eq(same(was, {**was, "changed": some}), True, "the game goes on writing in some of them")
    eq(same(was, {**was, "held": {"a": 1, "b": 2, "c": 9}, "changed": {**new, "held": {"a": 17, "b": 18, "c": 9}}}), False, "of another entry with its name")
    old = {k: v for k, v in was.items() if k != "changed"}
    eq([(same(x, y), like(x, y)) for x, y in ((old, was), (was, old), (old, old))], [(False, True)] * 3, "noted before that was")
    eq((same({}, was), same(None, was), same({**was, "held": {}}, {**was, "held": {}})), (False, False, False))


@test
def a_profile_does_not_take_what_another_program_left():
    a = 3100005700
    adapter()
    e, f = external(a)
    shortcuts([(a, "Quimera", e)])
    eq(profile_of(a)[0], "Quimera (Tienda)")
    assert run(m.Plugin().apply_graphics(a, "calidad"))["ok"]
    text = f.read_text()
    shortcuts([(a, "Quimera", put(user(a).parents[1] / "Otra/Quimera.exe", PE))])
    eq((profile_of(a), run(m.Plugin().apply_graphics(a, "bateria"))["ok"], f.read_text()), ((None, False), False, text))
    put(f, KV)  # written again since
    eq(profile_of(a)[0], "Quimera (Tienda)")


@test
def an_identical_program_elsewhere_is_not_a_move():
    """Two games made with one engine ship the same file, name, size and date included: the first one uninstalled
    isn't the second one."""
    a, p = 3100005800, m.Plugin()
    point, ini = two_programs(a, "norte", "sur", exe="motor.x86_64", title=None)
    exes = [HOME / f"Juegos/{n}/motor.x86_64" for n in ("norte", "sur")]
    for e in exes:
        os.utime(e, ns=(5 * 10**18 // 4, 5 * 10**18 // 4))
    look(a)
    stamp = run(p.apply_graphics(a, "equilibrado"))["backup"]
    exes[0].unlink()
    point_text = ini["sur"].read_text()
    shortcuts([(a, "sur", exes[1])])
    eq((run(p.restore_backup(a, stamp))["ok"], look(a)[0]["backups"], ini["sur"].read_text()), (False, [], point_text))


def damaged_for_a_while(appid):
    """installs.json makes no sense: nothing's gone by it at first, it might be read as it's being written; and a while later it's set aside whole"""
    was = m.INSTALLS.read_text()
    d = run(m.Plugin().get_game(appid))
    eq((d.get("backups") or [], d.get("unsteady"), m.INSTALLS.read_text()), ([], True, was))
    for f, (which, at) in list(m._BAD.items()):
        m._BAD[f] = which, at - m.BAD_S
    look(appid)
    aside = list(m.INSTALLS.parent.glob("installs.json.damaged-*"))
    eq([x.read_text() for x in aside], [was])
    aside[0].unlink()


@test
def installs_json_can_be_anything():
    for data in ("[]", "{", '{"3100004900": 5}', '"x"'):
        put(m.INSTALLS, data)
        point, ini = two_programs(3100004900, "jaspe", "kiwi")
        if data != '{"3100004900": 5}':
            damaged_for_a_while(3100004900)
        round_trip(3100004900, ini["jaspe"]) if look(3100004900)[1] else eq(True, False, data)


@test
def a_folder_that_holds_other_games_is_not_the_shortcuts():
    """A store's or an emulator's folder, whatever it's called and however it's shared."""
    for i, (d, exe, inside) in enumerate((
            ("Mis juegos", "Tienda-Setup.exe", "Otro/settings.ini"),
            ("Disco", "Tienda-Setup.exe", "steamapps/common/Ajeno/settings.ini"),
            ("Tienda", "Tienda.exe", "Ajeno/settings.ini"))):
        other = put(HOME / d / inside, RICH)
        put(other.parent / "Ajeno.exe", PE) if d == "Tienda" else None
        shortcuts([(3100006000 + i, "Un juego", put(HOME / d / exe, PE))])
        eq((m._find_app(3100006000 + i)["install_dir"], look(3100006000 + i)[1]), (None, None), d)
        r = run(m.Plugin().apply_graphics(3100006000 + i, "equilibrado"))
        eq((r["ok"], other.read_text()), (False, RICH), d)


@test
def a_link_that_now_leads_into_another_shortcuts_folder():
    """The shortcuts file hasn't changed: the folder holds a second shortcut's program all the same."""
    d = HOME / "Juegos/compartida"
    put(d / "settings.ini")
    away, cur = put(HOME / "Juegos/aparte/aparte.x86_64", ELF), HOME / "Juegos/enlace.x86_64"
    cur.symlink_to(away)
    shortcuts([(N1, "compartida", put(d / "compartida.x86_64", ELF)), (N2, "Otro", cur)])
    assert look(N1)[1]
    cur.unlink()
    cur.symlink_to(d / "compartida.x86_64")
    eq(m._find_app(N1)["install_dir"], None)


@test
def two_shortcuts_to_one_program_share_nothing():
    emu = put(HOME / "Emulador/emulador.x86_64", ELF)
    put(emu.parent / "settings.ini")
    shortcuts([(N1, "Rom uno", emu), (N2, "Rom dos", emu)])
    eq([look(a)[1] for a in (N1, N2)], [None, None])


@test
def a_steam_library_behind_a_link_is_still_steams():
    adapter()
    _, d = steam("Quimera Movida", {})
    d.rmdir()
    far = OWN / "moved/Quimera Movida"
    put(far / "Quimera.exe", PE)
    d.symlink_to(far)
    put(user(N1) / "Documents/Quimera/prefs.txt", KV)
    shortcuts([(N1, "Quimera", d / "Quimera.exe")])
    eq(m._read_profile_file(N1), None)
    sd = put(OWN / "sd/steamapps/common/Lejos/Quimera.exe", PE)  # a library on another drive
    shortcuts([(N1, "Quimera", sd)])
    eq((m._read_profile_file(N1), m._find_app(N1)["install_dir"]), (None, None))


@test
def the_games_program_is_found_wherever_its_prefix_has_it():
    """C:/<Game>, or next to a test edition; the profile's own shortcut may be called after the store."""
    adapter(pid=N3)
    store = put(HOME / "Descargas/Tienda-Setup.exe", PE)
    drive = user(N3).parents[1]
    put(user(N3) / "Documents/Quimera/prefs.txt", KV)
    shortcuts([(N3, "Tienda", store)])
    away = put(OWN / "linked/Quimera.exe", PE)
    drive.mkdir(parents=True, exist_ok=True)
    (drive / "Enlazado").symlink_to(away.parent)
    put(drive / "steamapps/common/Quimera/Quimera.exe", PE)
    eq(m._read_profile_file(N3), None, "a link, and a Steam library in the prefix")
    put(drive / "Quimera/Quimera.exe", PE)
    put(drive / "Quimera PTR/Quimera.exe", PE)
    eq((m._read_profile_file(N3) or {}).get("name"), "Quimera (Tienda)")


@test
def many_shortcuts_stay_fast():
    a, _ = steam("Entre Muchos", {"em.x86_64": ELF})
    put(HOME / ".config/Entre Muchos/settings.ini")
    rows = [(3100010000 + i, f"Juego {i}", put(HOME / f"Lote/J{i}/j{i}.x86_64", ELF)) for i in range(400)]
    shortcuts(rows)
    look(a)
    t0 = time.monotonic()
    look(a)
    took = time.monotonic() - t0
    assert took < 2, f"{took:.1f} s with 400 shortcuts"  # (24 s when every shortcut looked at every other one)


# ------------------------------------------------------------------ the settings index (Ludusavi), with made-up games

@contextlib.contextmanager
def index(**games):
    """{name of a variable: (app id, [[type, path]...])} as the only index."""
    was = m.ludusavi._index, m.ludusavi._load
    m.ludusavi._index = {"steam": {str(a): e for a, e in games.values()}, "names": {}, "v": "t"}
    m.ludusavi._load = lambda: m.ludusavi._index
    try:
        yield
    finally:
        m.ludusavi._index, m.ludusavi._load = was


@test
def the_places_the_index_names_for_a_native_game():
    """In visible folders of the home folder, directly in it or in ~/.config, and Steam's own folder of the game."""
    a, _ = steam("Zona Cero", {"zc.x86_64": ELF})
    for raw, rel in (("<home>/Zona/options.ini", "Zona/options.ini"), ("<xdgConfig>/zeta.ini", ".config/zeta.ini"),
                     ("<home>/.zeta.cfg", ".zeta.cfg"), ("<home>/Documents/Zona/options.ini", "Documents/Zona/options.ini"),
                     (f"<root>/userdata/<storeUserId>/{a}/local/video.cfg",
                      f".local/share/Steam/userdata/7/{a}/local/video.cfg")):
        with index(g=(a, [["f", raw]])):
            real = put(HOME / rel)
            run(m.Plugin().forget_detection(a))
            eq(look(a)[1], "{home}/" + rel, raw)
            round_trip(a, real)
            real.unlink()
    with index(g=(a, [["f", "<root>/userdata/<storeUserId>/424242/local/video.cfg"]])):
        put(STEAM / "userdata/7/424242/local/video.cfg")
        run(m.Plugin().forget_detection(a))
        eq(look(a)[1], None, "another game's folder in Steam's userdata")


@test
def a_build_with_both_kinds_of_program_keeps_its_indexed_place():
    """.NET games ship Game.exe next to the Linux program that runs it; a folder that doesn't say its platform
    still has what the index names, with or without a prefix left behind."""
    a, _ = steam("Celestial", {"Celestial.exe": PE, "Celestial.bin.x86_64": ELF, "FNA.dll": b"MZ"})
    put(HOME / ".local/share/Celestial/settings.ini")
    eq(look(a)[1], "{home}/.local/share/Celestial/settings.ini", "recognised as native")
    b, _ = steam("Mixto", {"tienda.exe": PE, "servidor.x86_64": ELF})
    real = put(HOME / ".mixto/prefs.ini")
    with index(g=(b, [["f", "<home>/.mixto/prefs.ini"]])):
        for prefix in (False, True):
            user(b).mkdir(parents=True) if prefix else None
            run(m.Plugin().forget_detection(b))
            eq(look(b)[1], "{home}/.mixto/prefs.ini", prefix)
            round_trip(b, real)


@test
def a_windows_game_never_gets_the_indexs_native_place():
    a, _ = steam("Solo Ventanas", {"sv.exe": PE}, prefix=True)
    put(HOME / ".solov/prefs.ini", RICH)
    b, _ = steam("Ni Abierto", {"na.exe": PE, "prefs.ini": INI})
    put(HOME / ".config/solov/prefs.ini", RICH), put(HOME / ".local/share/solov/prefs.ini", RICH)
    with index(g=(a, [["f", "<home>/.solov/prefs.ini"], ["f", "<xdgConfig>/solov/prefs.ini"],
                      ["f", "<xdgData>/solov/prefs.ini"]]), h=(b, [["f", "<base>/prefs.ini"]])):
        eq((look(a)[1], look(b)[1]), (None, None))


@test
def the_index_never_reaches_through_links_or_into_a_shared_place():
    a, _ = steam("Enlazado Indice", {"ei.x86_64": ELF})
    outside = put(OWN / "idx/prefs.ini", RICH)
    (HOME / ".enlazado").symlink_to(outside.parent)
    (HOME / ".config/suelto.ini").symlink_to(outside)
    put(HOME / ".enlazado2/x"), (HOME / ".enlazado2/prefs.ini").symlink_to(outside)
    for raw in ("<home>/.enlazado/prefs.ini", "<xdgConfig>/suelto.ini", "<home>/.enlazado2/prefs.ini"):
        with index(g=(a, [["f", raw]])):
            eq(look(a)[1], None, raw)
    c, _ = steam("Disputado", {"d.x86_64": ELF}, installdir="Disputado1")
    steam("Disputado", {"d.x86_64": ELF}, installdir="Disputado2")
    put(HOME / ".disp/prefs.ini", RICH), put(HOME / ".config/disp/prefs.ini", RICH)
    for raw in ("<home>/.disp/prefs.ini", "<xdgConfig>/disp/prefs.ini"):
      with index(g=(c, [["f", raw]])):
          eq(look(c)[1], None, "two installs answer to the name")


@test
def the_index_names_a_folder_not_the_saves_in_it():
    a, _ = steam("Indice Uno", {"iu.exe": PE}, prefix=True)
    base = user(a) / "Documents/Indice Uno"
    save = put(base / "saves/slot1/settings.ini", RICH)
    with index(g=(a, [["f", "<winDocuments>/Indice Uno"]])):
        eq(look(a)[1], None)
        real = put(base / "settings.ini")
        eq(look(a)[1], "{user}/Documents/Indice Uno/settings.ini")
        round_trip(a, real, [save])
    b, _ = steam("Indice Dos", {"id.exe": PE}, prefix=True)
    real = put(user(b) / "Documents/Indice Dos/saves/settings.ini")
    with index(g=(b, [["f", "<winDocuments>/Indice Dos/saves/settings.ini"]])):  # that exact file
        eq(look(b)[1], "{user}/Documents/Indice Dos/saves/settings.ini")
        round_trip(b, real)


# ------------------------------------------------------------------ the other ways in and out

@test
def a_save_an_earlier_version_took_is_set_aside():
    a, _ = steam("Vieja Partida", {"vp.exe": PE}, prefix=True)
    save = put(user(a) / "AppData/Local/Vieja Partida/saves/settings.ini", RICH)
    put(m.DISCOVERED_DIR / f"{a}.json", json.dumps({
        "file": "{user}/AppData/Local/Vieja Partida/saves/settings.ini", "format": "ini", "method": "auto", "rev": 2,
        "keys": ["Video/ShadowQuality", "Video/TextureQuality", "Video/ReflectionQuality"], "engine": None}))
    r = run(m.Plugin().apply_graphics(a, "equilibrado"))
    eq((r["ok"], r.get("code"), save.read_text()), (False, "template", RICH), "before the panel looks")
    eq(look(a)[1], None)


@test
def a_copy_or_a_save_named_in_another_language_is_never_written():
    """One an earlier version, or a search with other rules, had taken: refused when writing, and then let go."""
    p = m.Plugin()
    for i, rel in enumerate(("Copias/ajustes.ini", "Copia/ajustes.ini", "Partidas guardadas/ajustes_video.ini", "configuración_partida1.ini", "ajustes_partida1_video.ini",
                             "Ranura 21/ajustes.ini", "Slot 100/ajustes.ini", "configuración_partida21.ini", "config_slot33.ini")):
        a, _ = steam(f"Protegido {i}", {"p.exe": PE}, prefix=True)
        base = user(a) / f"AppData/Local/Protegido {i}"
        bad = put(base / rel, RICH)
        put(m.DISCOVERED_DIR / f"{a}.json", json.dumps({"file": f"{{user}}/AppData/Local/Protegido {i}/{rel}", "format": "ini", "method": "auto", "source": "búsqueda",
            "keys": ["Video/ShadowQuality", "Video/TextureQuality", "Video/ReflectionQuality"], "engine": None}))
        r = run(p.apply_graphics(a, "equilibrado"))
        eq((r["ok"], r.get("code"), bad.read_text(), m._stamps(a)), (False, "template", RICH, []), rel)
        real = put(base / "ajustes.ini", INI, mtime=1_600_000_000)
        eq(look(a)[1], f"{{user}}/AppData/Local/Protegido {i}/ajustes.ini", (rel, "the real one, though older"))
        round_trip(a, real, [bad])


@test
def learn_prefers_what_isnt_a_saved_game():
    a, _ = steam("Aprende Partida", {"ap.exe": PE}, prefix=True)
    base = user(a) / "AppData/Local/Aprende Partida"
    save, real = put(base / "SaveGames/settings.ini", RICH), put(base / "video.cfg", INI)
    p = m.Plugin()
    for only_save in (False, True):  # with nothing else changed, a file named as settings is the player's word
        run(p.learn_start(a))
        put(save, RICH + f"A={only_save}\n")
        put(real, INI.replace("High", "Low")) if not only_save else None
        r = run(p.learn_finish(a))
        eq(r.get("file", "").rpartition("/")[2], "settings.ini" if only_save else "video.cfg", r)


@test
def an_engines_name_is_not_the_games():
    """The only native program at the top is its engine or an emulator: that program's folder holds other games."""
    for n in ("love", "dosbox", "scummvm"):
        a, _ = steam(f"Titulo {n}", {n: ELF})
        for d in (".config", ".local/share"):
            other = put(HOME / d / n / "otro/settings.ini", RICH)
            eq(look(a)[1], None, n)
            eq(run(m.Plugin().apply_graphics(a, "equilibrado"))["ok"], False)
            other.unlink()


@test
def a_launchers_folder_is_not_a_game():
    exe = put(HOME / "Games/Heroe/Heroe.AppImage", ELF)
    for rel, prog in (("Torre Alta/bin/config/settings.ini", "Torre Alta/bin/x64/torre.exe"), ("games/Rom/settings.ini", None)):
        other = put(exe.parent / rel, RICH)
        put(exe.parent / prog, PE) if prog else None
        shortcuts([(N1, "Heroe Launcher", exe)])
        eq(look(N1)[1], None, rel)
        eq(other.read_text(), RICH)
        shutil.rmtree(exe.parent / rel.split("/")[0])
    put(exe.parent / "settings.ini")
    put(exe.parent / "lib/crash_handler.exe", PE)
    eq(look(N1)[1], "{install}/settings.ini", "with nothing else in it")


@test
def played_without_a_prefix_is_native_whatever_it_looks_like():
    a, _ = steam("Jarro", {"Jarro.sh": b"#!/bin/sh\n", "Jarro.exe": PE})
    real = put(HOME / ".jarro/prefs.ini")
    with index(g=(a, [["f", "<home>/.jarro/prefs.ini"]])):
        eq(look(a)[1], None)
        run(session(m.Plugin(), a, lambda: None))
        eq(look(a)[1], "{home}/.jarro/prefs.ini")
        round_trip(a, real)


@test
def a_saved_detection_it_can_no_longer_write_is_not_offered():
    """A shortcut that opens a script: no folder of its own, so a place in the home folder rests on its name alone."""
    script = put(HOME / "Guiones/guionx.sh", b"#!/bin/sh\n")
    f = put(HOME / ".guionx/prefs.ini")
    shortcuts([(N1, "Guionx", script)])
    put(m.DISCOVERED_DIR / f"{N1}.json", json.dumps({"file": "{home}/.guionx/prefs.ini", "format": "ini", "method": "auto",
        "keys": ["Video/ShadowQuality", "Video/TextureQuality", "Video/ReflectionQuality"], "engine": None, "rev": 2}))
    with index(g=(N1, [["f", "<home>/.guionx/prefs.ini"]])):
        d, found = look(N1)
        eq((found, d["can_apply_graphics"], f.read_text()), (None, False, INI))


@test
def a_bundled_tools_name_is_not_the_games():
    a, _ = steam("Con Visor", {"cv.x86_64": ELF, "tools/visor": ELF})
    tool = put(HOME / ".config/visor/settings.ini", RICH)
    eq(look(a)[1], None)
    eq(tool.read_text(), RICH)
    c, _ = steam("Con Visor Arriba", {"cva.x86_64": ELF, "visor": ELF})  # next to the game's own program
    eq(look(c)[1], None)
    # the same helper shipped by two games makes neither lose its folder
    for n in ("Nube Uno", "Nube Dos"):
        b, _ = steam(n, {"nw": ELF, "chrome-sandbox": ELF})
        put(HOME / f".config/{n}/settings.ini")
        eq(look(b)[1], f"{{home}}/.config/{n}/settings.ini")


@test
def a_shortcut_to_a_steam_games_program_does_not_take_its_folder():
    a, d = steam("Propio", {"propio.x86_64": ELF})
    put(HOME / ".config/Propio/settings.ini")
    shortcuts([(N1, "Propio", d / "propio.x86_64")])
    eq((look(a)[1], look(N1)[1]), ("{home}/.config/Propio/settings.ini", None))
    shortcuts([(N1, "Mi copia", put(HOME / "Copia/propio/propio-linux.x86_64", ELF))])  # a second copy: a rival
    eq(look(a)[1], None)


@test
def playing_settles_the_platform_for_good():
    a, _ = steam("Solo Guion", {"run.sh": b"#!/bin/sh\n"})
    p = m.Plugin()
    eq(run(p.learn_start(a))["ok"], False)
    run(session(p, a, lambda: None))  # nothing recognised
    eq(run(p.learn_start(a))["ok"], True)
    put(HOME / ".config/Solo Guion/settings.ini")
    eq(look(a)[1], "{home}/.config/Solo Guion/settings.ini")
    run(p.forget_detection(a))
    assert look(a)[1], "after forgetting it"
    user(a).mkdir(parents=True)  # now through Proton: the native file isn't what it uses
    eq(look(a)[1], None)


@test
def a_folder_replaced_by_a_link_to_another_game():
    """The install folder, the prefix, a folder inside, or the game's folder in the home folder: neither Restore, an
    interrupted write's recovery, nor Optimize reaches the other game."""
    p = m.Plugin()
    for i, where in enumerate(("install", "prefix", "inside", "home")):
        n1, n2 = f"Umbra {i}", f"Orion {i}"
        native = where != "prefix"
        a, da = steam(n1, {"umbra.x86_64" if native else "umbra.exe": ELF if native else PE}, prefix=not native)
        b, db = steam(n2, {"orion.x86_64" if native else "orion.exe": ELF if native else PE}, prefix=not native)
        root = {"install": (da, db), "prefix": (user(a).parents[2], user(b).parents[2]), "inside": (da / "cfg", db / "cfg"),
                "home": (HOME / f".config/{n1}", HOME / f".config/{n2}")}[where]
        rel = {"prefix": "drive_c/users/steamuser/AppData/Local/G/settings.ini"}.get(where, "settings.ini")
        mine, other = put(root[0] / rel), put(root[1] / rel, RICH)
        look(a)
        r = run(p.apply_graphics(a, "equilibrado"))
        assert r["ok"], (where, r)
        applied = mine.read_bytes()
        away = root[0].with_name(root[0].name + "-away")
        root[0].rename(away)
        root[0].symlink_to(root[1])
        for call in (lambda: p.restore_last(a), lambda: p.restore_backup(a, r["backup"]), lambda: p.apply_graphics(a, "calidad")):
            eq((run(call())["ok"], other.read_text()), (False, RICH), where)
        # an interrupted write: even if the other game's file holds exactly what was written
        copy = m.BACKUP_DIR / str(a) / r["backup"]
        put(other, applied)
        put(m._journal(a), json.dumps({"files": [str(mine)], "copy": str(copy), "own_copy": True, "state": "replacing",
                                       "written": {str(mine): m.filesafe._digest(applied)}}))
        m._recover(a)
        eq(other.read_bytes(), applied, where + ": recovery")
        put(other, RICH)
        root[0].unlink()
        away.rename(root[0])
        r = run(p.restore_last(a))
        assert r["ok"], (where, r)
        eq((mine.read_text(), other.read_text()), (INI, RICH), where + ": the copy still works")


@test
def a_folder_that_leads_elsewhere_since_the_copy():
    """Behind a link to a folder no install is known for, or to another one inside the game's own: not where the copy
    was taken, and nothing says it is the same."""
    p = m.Plugin()
    for i, inside in enumerate((False, True)):
        a, d = steam(f"Deriva {i}", {"d.x86_64": ELF})
        f = put(d / "cfg/settings.ini")
        look(a)
        assert run(p.apply_graphics(a, "equilibrado"))["ok"]
        folder = d / "cfg" if inside else d
        other = put((d / "mods" if inside else OWN / "nobodys/Orion") / ("settings.ini" if inside else "cfg/settings.ini"), RICH)
        shutil.move(folder, OWN / f"deriva{i}")
        folder.symlink_to(other.parent if inside else other.parent.parent)
        eq((run(p.restore_last(a)).get("code"), other.read_text()), ("outside", RICH), inside)
        put(m.LEARN_DIR / f"{a}.orig.json", json.dumps({"path": str(f), "hex": b"x=1".hex(), "mtime": 1, "where":
            json.loads(next((m.BACKUP_DIR / str(a)).glob("*/manifest.json")).read_text())["where"][str(f)]}))
        eq((m._learn_restore(a), other.read_text()), (False, RICH), "what learning the presets puts back")


@test
def a_save_written_while_playing_is_not_detected():
    a, _ = steam("Juega Y Guarda", {"jg.exe": PE}, prefix=True)
    run(session(m.Plugin(), a, lambda: put(user(a) / "AppData/Local/JG/saves/settings.ini", RICH)))
    eq(m._load_discovered(a), None)


@test
def a_namesake_folder_is_not_the_same_game():
    """The game's folder, or its prefix, now leads to one of the same name that no install is known for: neither
    Restore (new copies, and ones from before copies recorded their folder) nor Optimize touches it. The copy stays."""
    p = m.Plugin()
    n = 0
    for where in ("install", "prefix"):
        for legacy in (False, True):
            for same_program in (False, True):
                n += 1
                name, native = f"Umbra Doble {n}", where == "install"
                a, d = steam(name, {"umbra.x86_64" if native else "umbra.exe": ELF if native else PE}, prefix=not native)
                root = d if native else user(a).parents[2].parent
                rel = "settings.ini" if native else "pfx/drive_c/users/steamuser/AppData/Local/U/settings.ini"
                mine = put(root / rel)
                look(a)
                r = run(p.apply_graphics(a, "equilibrado"))
                assert r["ok"], (where, r)
                if legacy:
                    man = m.BACKUP_DIR / str(a) / r["backup"] / "manifest.json"
                    put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k != "where"}))
                far = OWN / f"namesake{n}" / root.name
                other = put(far / rel, RICH)
                if native:
                    put(far / ("umbra.x86_64" if same_program else "Orion.exe"), ELF if same_program else PE)
                away = root.with_name(root.name + "-old")
                root.rename(away)
                root.symlink_to(far)
                look(a)
                for call in (lambda: p.restore_last(a), lambda: p.restore_backup(a, r["backup"])):
                    got = run(call())
                    eq((got["ok"], got.get("code"), other.read_text()), (False, "outside", RICH), (where, legacy, same_program))
                assert m._load_discovered(a), "what was known isn't forgotten"
                eq((run(p.apply_graphics(a, "calidad"))["ok"], look(a)[0]["can_apply_graphics"], other.read_text()),
                   (False, False, RICH), (where, legacy, same_program))
                root.unlink()
                away.rename(root)
                assert run(p.restore_backup(a, r["backup"]))["ok"] and mine.read_text() == INI, "the copy still works"


@test
def a_move_that_can_be_shown():
    """A link left in place of the game's folder or its prefix. The same folder, by its inodes, even if the game
    rewrote the file; or on another drive (a copy, then deleted) once Steam has opened the game there, while the file is the
    one SweetSpot knows. Until then what it holds isn't enough by itself: it may be another game's with the very same settings."""
    p = m.Plugin()
    for i, (where, copied, legacy) in enumerate((w, c, l) for w in ("install", "prefix") for c in (False, True)
                                                for l in (False, True)):
        native = where == "install"
        a, d = steam(f"Viajero {i}", {"v.x86_64" if native else "v.exe": ELF if native else PE}, prefix=not native)
        root = d if native else user(a).parents[2].parent
        f = put(d / "settings.ini" if native else user(a) / "AppData/Local/V/settings.ini")
        look(a)
        r = run(p.apply_graphics(a, "equilibrado"))
        assert r["ok"], r
        if legacy:
            man = m.BACKUP_DIR / str(a) / r["backup"] / "manifest.json"
            put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k != "where"}))
        far = OWN / f"moved{i}/any-name"
        if copied:
            shutil.copytree(root, far, symlinks=True)
            shutil.rmtree(root)
        else:
            far.parent.mkdir()
            root.rename(far)
        root.symlink_to(far)
        if not copied:
            put(f, f.read_text() + "Played=1\n")
        if copied:
            written, copies = f.read_bytes(), m._stamps(a)
            r = run(p.restore_last(a))
            eq((r["ok"], r["code"], r["error"], f.read_bytes(), m._stamps(a)), (False, "outside", m.tr("err.restore.moved") if not legacy else r["error"], written, copies), (where, legacy))
            assert not look(a)[0]["can_apply_graphics"] and not run(p.apply_graphics(a, "calidad"))["ok"] and f.read_bytes() == written, (where, "nor is it written")
            run(session(p, a, lambda: None))
        r = run(p.restore_last(a))
        eq(r["ok"], not legacy, (where, copied, legacy, r))  # (an old copy recorded nothing to show it by)
        if not legacy:
            eq(f.read_text(), INI)
            assert look(a)[0]["can_apply_graphics"], (where, copied)
            round_trip(a, f)


@test
def copies_from_before_for_folders_already_behind_a_link():
    """A library or a prefix that was linked before the copy was taken keeps its earlier copies."""
    for i, where in enumerate(("install", "prefix")):
        native = where == "install"
        a, d = steam(f"Desde Antes {i}", {"da.x86_64" if native else "da.exe": ELF if native else PE}, prefix=not native)
        root = d if native else user(a).parents[2].parent
        far = OWN / f"before{i}/x"
        far.parent.mkdir()
        shutil.move(root, far)
        root.symlink_to(far)
        time.sleep(1.1)  # (a copy's time is in its name, to the second)
        f = put(d / "settings.ini" if native else user(a) / "AppData/Local/DA/settings.ini")
        look(a)
        man = m.BACKUP_DIR / str(a) / run(m.Plugin().apply_graphics(a, "equilibrado"))["backup"] / "manifest.json"
        put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k != "where"}))
        r = run(m.Plugin().restore_last(a))
        eq((r["ok"], f.read_text()), (True, INI), (where, r))


@test
def playing_shows_where_a_game_is_now():
    """Its folder leads somewhere nothing says is the same: Optimize waits until Steam has opened the game there. The
    copies from before still need their own proof."""
    p = m.Plugin()
    a, d = steam("Reinstalado", {"re.exe": PE}, prefix=True)
    f = put(user(a) / "AppData/Local/R/settings.ini")
    look(a)
    assert run(p.apply_graphics(a, "equilibrado"))["ok"]
    root = user(a).parents[2].parent
    shutil.rmtree(root)
    far = OWN / "reinstalled/pfx-new"
    put(far / f.relative_to(root), RICH)
    root.symlink_to(far)
    eq(run(p.apply_graphics(a, "equilibrado"))["ok"], False)
    run(session(p, a, lambda: None))
    eq(run(p.restore_last(a)).get("code"), "outside")
    r = run(p.apply_graphics(a, "calidad"))
    assert r["ok"], r


def linked(root, far):
    """Move a folder and leave a link to it in its place."""
    far.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(root, far)
    root.symlink_to(far)


@test
def a_prefix_that_is_not_trusted_does_not_make_a_game_native():
    p = m.Plugin()
    a, d = steam("Ventana", {"ventana.exe": PE}, prefix=True)
    put(user(a) / "AppData/Local/V/settings.ini")
    home = put(HOME / ".config/Ventana/settings.ini", RICH)
    look(a)
    root = user(a).parents[2].parent
    shutil.rmtree(root)
    put(OWN / "vent/x/pfx/drive_c/users/steamuser/AppData/Local/V/settings.ini", RICH)
    root.symlink_to(OWN / "vent/x")
    for _ in range(2):
        run(p.forget_detection(a))
        run(session(p, a, lambda: None, secs=5))
        eq((m._install_note(a).get("native"), look(a)[1], look(a)[0]["can_apply_graphics"]), (None, None, False))
        run(p.apply_graphics(a, "equilibrado"))
        eq(home.read_text(), RICH)


@test
def programs_of_other_shortcuts_do_not_block_linked_games():
    """In the home folder, at a card's root, or a tool inside the game's own folder; only another game's own folder."""
    p = m.Plugin()
    for i, where in enumerate(("install", "prefix")):
        native = where == "install"
        a, d = steam(f"Con Vecinos {i}", {"cv.x86_64" if native else "cv.exe": ELF if native else PE}, prefix=not native)
        root = d if native else user(a).parents[2].parent
        card = HOME / f"tarjeta{i}"
        linked(root, card / "x")
        f = put(d / "settings.ini" if native else user(a) / "AppData/Local/CV/settings.ini")
        shortcuts([(3100007000, "Emu", put(HOME / "Emu.AppImage", ELF)), (3100007001, "Otra", put(card / "Otra.AppImage", ELF)),
                   (3100007002, "Mod", put(d / "tools/mod.x86_64", ELF)), (3100007004, "Cargador", put(d / "carga.x86_64", ELF))])
        assert look(a)[1], where
        round_trip(a, f)
    # another shortcut's own folder is another's
    b, d = steam("Vecino Malo", {"vm.x86_64": ELF})
    put(d / "settings.ini")
    other = put(HOME / "Juegos/vecino/settings.ini", RICH)
    shortcuts([(3100007003, "vecino", put(other.parent / "vecino.x86_64", ELF))])
    shutil.rmtree(d)
    d.symlink_to(other.parent)
    eq((look(b)[1], run(p.apply_graphics(b, "equilibrado"))["ok"], other.read_text()), (None, False, RICH))


@test
def an_earlier_copy_on_a_card_whose_link_is_made_at_each_mount():
    """SteamOS makes the card's old path again, as a link, at every start: newer than any copy, and the system's."""
    a, d = steam("En Tarjeta Vieja", {"etv.x86_64": ELF})
    f = put(d / "settings.ini")
    linked(d, OWN / "mount/etv")
    look(a)
    man = m.BACKUP_DIR / str(a) / run(m.Plugin().apply_graphics(a, "equilibrado"))["backup"] / "manifest.json"
    put(man, json.dumps({k: v for k, v in json.loads(man.read_text()).items() if k != "where"}))
    time.sleep(1.1)
    d.unlink()
    d.symlink_to(OWN / "mount/etv")
    eq(run(m.Plugin().restore_last(a)).get("code"), "outside", "a link of the player's")
    real = m.installs.system_link
    st = lambda uid: type("S", (), {"st_uid": uid})  # noqa: E731
    eq([real(Path(x), st(u)) for x, u in (("/run/media/old", 0), ("/run/media/old", 1000), ("/home/deck/x", 0))],
       [True, False, False])
    m.installs.system_link = lambda path, stat: path == d
    try:
        assert run(m.Plugin().restore_last(a))["ok"] and f.read_text() == INI
    finally:
        m.installs.system_link = real


@test
def steam_moves_a_game_to_another_library():
    """No link: Steam's own manifest says where it is now."""
    for i, native in enumerate((True, False)):
        a, d = steam(f"Mudado Por Steam {i}", {"bin/m.x86_64" if native else "m.exe": ELF if native else PE}, prefix=not native)
        put(d / "settings.ini" if native else user(a) / "AppData/Local/M/settings.ini")
        look(a)
        lib = OWN / f"lib{i}"
        (lib / "steamapps/common").mkdir(parents=True), (lib / "steamapps/compatdata").mkdir()
        shutil.copytree(d, lib / "steamapps/common" / d.name)
        shutil.rmtree(d)
        if not native:
            shutil.copytree(user(a).parents[2].parent, lib / f"steamapps/compatdata/{a}")
            shutil.rmtree(user(a).parents[2].parent)
        shutil.move(STEAM / f"steamapps/appmanifest_{a}.acf", lib / f"steamapps/appmanifest_{a}.acf")
        put(STEAM / "steamapps/libraryfolders.vdf", f'"libraryfolders" {{ "1" {{ "path" "{lib}" }} }}')
        try:
            assert look(a)[0]["can_apply_graphics"]
            loc = m._find_app(a)
            f = Path(loc["install_dir"]) / "settings.ini" if native else \
                Path(loc["prefix"]) / "drive_c/users/steamuser/AppData/Local/M/settings.ini"
            round_trip(a, f)
        finally:
            (STEAM / "steamapps/libraryfolders.vdf").unlink()


@test
def a_full_drive_does_not_stop_the_panel():
    a, _ = steam("Disco Lleno", {"dl.x86_64": ELF, "settings.ini": INI})
    b = 3100007100
    shortcuts([(b, "lleno", put(HOME / "Juegos/lleno/lleno.x86_64", ELF))])
    real = m._write_atomic

    def full(path, text):
        if path == m.INSTALLS:
            raise OSError(28, "No space left on device")
        real(path, text)
    m._write_atomic = full
    try:
        assert look(a)[1] == "{install}/settings.ini" and look(b)
    finally:
        m._write_atomic = real


@test
def an_interrupted_write_waits_for_its_card():
    a, d = steam("Sin Montar", {"sm.x86_64": ELF})
    f = put(d / "settings.ini")
    look(a)
    r = run(m.Plugin().apply_graphics(a, "equilibrado"))
    written = f.read_bytes()
    copy = m.BACKUP_DIR / str(a) / r["backup"]
    put(m._journal(a), json.dumps({"files": [str(f)], "copy": str(copy), "own_copy": True, "state": "replacing",
                                   "written": {str(f): m.filesafe._digest(written)}}))
    man = STEAM / f"steamapps/appmanifest_{a}.acf"
    kept, away = man.read_bytes(), d.with_name("unmounted")
    man.unlink(), d.rename(away)
    m._recover(a)
    eq(len(list(copy.parent.glob("journal.waiting-*"))), 1)
    put(man, kept), away.rename(d)
    m._recover(a)
    eq(f.read_text(), INI, "undone once it's back")


@test
def restoring_after_another_install_took_the_name():
    """The Steam edition is uninstalled; a shortcut's edition now uses the same folder in the home folder."""
    p = m.Plugin()
    a, d = steam("Gemela Doble", {"gd.x86_64": ELF})
    f = put(HOME / ".config/Gemela Doble/settings.ini")
    look(a)
    r = run(p.apply_graphics(a, "equilibrado"))
    shutil.rmtree(d), (STEAM / f"steamapps/appmanifest_{a}.acf").unlink()
    shortcuts([(3100007200, "Gemela Doble", put(HOME / "Juegos/Gemela Doble/gemeladoble.x86_64", ELF))])
    put(f, RICH)
    eq((run(p.restore_backup(a, r["backup"])).get("code"), f.read_text()), ("outside", RICH))


@test
def a_whole_library_behind_a_link():
    a, d = steam("En Tarjeta", {"et.x86_64": ELF, "settings.ini": INI})
    common = STEAM / "steamapps/common"
    far = OWN / "card/common"
    far.parent.mkdir()
    shutil.move(common, far)
    common.symlink_to(far)
    try:
        assert look(a)[1]
        round_trip(a, d / "settings.ini")
    finally:
        common.unlink()
        shutil.move(far, common)


@test
def learning_the_games_presets_checks_whose_file_it_is():
    text = INI.replace("[Video]\n", "[Video]\nQualityPreset=High\n")
    a, _ = steam("Preajuste", {"pj.x86_64": ELF}, installdir="Preajuste1")
    f = put(HOME / ".config/Preajuste/settings.ini", text)
    look(a)
    ok = m._learn_plan(a)
    assert ok.get("reason") != "no_file", ok
    steam("Preajuste", {"pj.x86_64": ELF}, installdir="Preajuste2")
    eq(m._learn_plan(a), {"ok": False, "reason": "no_file"})
    f.unlink()
    f.symlink_to(put(OWN / "lw/settings.ini", text))
    put(m.LEARN_DIR / f"{a}.orig.json", json.dumps({"hex": text.encode().hex(), "path": str(f)}))
    try:
        m._learn_write(a, f, {"format": "ini"}, "Video/QualityPreset", "Low", False)
        raise AssertionError("written through a link")
    except OSError:
        pass


@test
def a_program_with_crash_in_its_name_is_a_program():
    a, d = steam("Crashtierra", {"Crashtierra.x86_64": ELF, "CrashHandler.exe": PE, "settings.ini": INI})
    eq(look(a)[1], "{install}/settings.ini")


# ------------------------------------------------------------------ after F2: short sessions, and trials by game

class followed:
    """A queue followed in a made-up time: step(n) lets n of the watch's looks go by."""

    def __enter__(self):
        self.was = {k: getattr(m, k, None) for k in ("QUEUE_POLL_S", "QUEUE_QUIET_S")}
        m.QUEUE_POLL_S, m.QUEUE_QUIET_S = 0.01, 0.05
        return self

    def __exit__(self, *_):
        for k, v in self.was.items():
            setattr(m, k, v)
        RUNNING.clear()

    @staticmethod
    async def step(n=20):
        await asyncio.sleep(0.02 * n)


@test
def a_queue_made_in_a_session_the_watcher_never_saw():
    """Open for 1-3 s: closed before the watcher's next look, so no close would write it. It's written once the game is
    confirmed closed, once; never while it runs."""
    native, _ = steam("Visto Y No Visto", {"v.x86_64": ELF, "settings.ini": INI})
    a = 3100018900
    shortcuts([(a, "Atajo", put(HOME / "Juegos/fugaz/Launcher.exe", PE), "--game-id alfa")])
    f = {native: STEAM / "steamapps/common/Visto Y No Visto/settings.ini", a: put(user(a) / "AppData/Local/Atajo/settings.ini")}
    for g in (native, a):
        look(g)

        async def go(p):
            RUNNING.add(g)
            assert await p.queue_graphics(g, "equilibrado")
            await t.step()
            eq((f[g].read_text(), m._get_last(g)["gfx_pending"]), (INI, "equilibrado"), "not while it runs")
            assert await p.queue_graphics(g, "calidad")  # asked again: the last one counts, and it's followed once
            eq(len(p._following), 1)
            RUNNING.clear()
            await t.step(1)
            RUNNING.add(g)  # opened again at once: it waits
            await t.step()
            eq(f[g].read_text(), INI)
            RUNNING.clear()
            await t.step(30)
        with followed() as t:
            run(go(m.Plugin()))
        eq((f[g].read_text() != INI, m._get_last(g).get("gfx_pending"), m._get_last(g)["preset"], len(m._stamps(g))), (True, None, "calidad", 1), "once, the last one")
        assert run(m.Plugin().restore_last(g))["ok"] and f[g].read_text() == INI


@test
def a_queue_the_watcher_has_is_the_watchers():
    """It saw the game: its close writes it, and only it. Cancelled: nobody does."""
    a, d = steam("Sesion Normal", {"n.x86_64": ELF, "settings.ini": INI})
    look(a)
    f = d / "settings.ini"

    async def go(p, act):
        RUNNING.add(a)
        await p.queue_graphics(a, "calidad")
        await act(p)
        RUNNING.clear()
        await t.step(30)
        eq((f.read_text(), p._following), (INI, {}), "left to it")
    with followed() as t:
        async def opens(p):
            await p._on_start(a)
            await t.step(3)
        p = m.Plugin()
        run(go(p, opens))
        eq(m._get_last(a)["gfx_pending"], "calidad")

        async def closes():
            await p._on_exit(a)
            await asyncio.gather(p._apply_queued(a, "calidad"), p._apply_queued(a, "calidad"))  # asked by others meanwhile
            await t.step(10)
        run(closes())
        eq((f.read_text() != INI, len(m._stamps(a)), m._get_last(a).get("gfx_pending")), (True, 1, None), "written once")
        assert run(m.Plugin().restore_last(a))["ok"]
        run(go(m.Plugin(), lambda p: p.queue_graphics(a, None)))
        eq(m._get_last(a).get("gfx_pending"), None)


@test
def what_is_queued_while_another_write_waits():
    """The game is opened again while its close is being written: what's asked for then isn't lost, and what is written is
    what's queued at that moment, not what was."""
    for i, (second, wrote) in enumerate((("equilibrado", "equilibrado"), ("calidad", "calidad"), (None, None))):
        a, d = steam(f"Reabierto {i}", {"r.x86_64": ELF, "settings.ini": INI})
        look(a)
        p, was = m.Plugin(), m.CLOSED_WAIT_S
        m.CLOSED_WAIT_S = 1

        async def go():
            RUNNING.add(a)
            m._set_last(a, gfx_pending="equilibrado")
            first = asyncio.create_task(p._apply_queued(a, "equilibrado"))
            await asyncio.sleep(0.2)
            m._set_last(a, gfx_pending=second)
            if i == 0:
                await asyncio.sleep(1.4)  # the first one is about to give up waiting
                RUNNING.clear()
                await p._apply_queued(a, second)
            else:
                RUNNING.clear()
                await asyncio.sleep(0.1)
                if second:
                    await p._apply_queued(a, second)
            await first
        try:
            run(go())
        finally:
            m.CLOSED_WAIT_S = was
            RUNNING.clear()
        last = m._get_last(a) or {}
        eq((last.get("preset"), last.get("gfx_pending"), len(m._stamps(a)), (d / "settings.ini").read_text() != INI, p._queue_busy),
           (wrote, None, 1 if wrote else 0, bool(wrote), {}), second)


@test
def a_goal_queued_when_the_game_has_just_gone():
    """The earlier one is about to be written: the panel still showed the game open. The new one is what's written, though
    nobody asks for it again; cancelled then, nothing is."""
    for i, second in enumerate(("calidad", None)):
        a, d = steam(f"Recien Cerrado {i}", {"r.x86_64": ELF, "settings.ini": INI})
        look(a)
        p, was = m.Plugin(), m.CLOSED_QUIET_S
        m.CLOSED_QUIET_S = 1

        async def go():
            m._set_last(a, gfx_pending="equilibrado")
            p._last_seen = {a: time.monotonic()}
            first = asyncio.create_task(p._apply_queued(a, "equilibrado"))
            await asyncio.sleep(0.2)
            assert await p.queue_graphics(a, second)
            await first
        try:
            run(go())
        finally:
            m.CLOSED_QUIET_S = was
        last = m._get_last(a)
        eq((last.get("preset"), last.get("gfx_pending"), len(m._stamps(a))), (second, None, 1 if second else 0), second)


@test
def the_plugin_unloaded_in_the_middle_of_a_queued_write():
    """It's written, and noted as such, in one step: the next start doesn't write it again over the player's copy."""
    a, d = steam("Descarga", {"d.x86_64": ELF, "settings.ini": INI})
    look(a)
    real = m._commit

    async def go(p):
        loop, started = asyncio.get_running_loop(), asyncio.Event()

        def slow(*args, **kw):
            loop.call_soon_threadsafe(started.set)
            time.sleep(0.3)
            return real(*args, **kw)
        m._commit = slow
        RUNNING.add(a)
        await p.queue_graphics(a, "calidad")
        RUNNING.clear()
        await asyncio.wait_for(started.wait(), 10)
        await p._unload()
        for x in asyncio.all_tasks() - {asyncio.current_task()}:  # and the process goes, whatever was waiting
            x.cancel()
        await asyncio.sleep(0.6)
    with followed():
        try:
            run(go(m.Plugin()))
        finally:
            m._commit = real
    eq((m._get_last(a).get("gfx_pending"), m._get_last(a)["preset"], len(m._stamps(a))), (None, "calidad", 1))
    assert run(m.Plugin().restore_last(a))["ok"] and (d / "settings.ini").read_text() == INI


@test
def the_watchers_old_list_does_not_count_as_seeing_a_game():
    """With two games closing in one pass, the first may be opened again for a moment meanwhile: it isn't in the watcher's
    latest look. And an unloaded plugin writes nothing: the next start does."""
    a, d = steam("Dos A La Vez", {"d.x86_64": ELF, "settings.ini": INI})
    look(a)

    async def go(p, end):
        p._watch_active, p._running_now = {a}, set()  # from the pass before, and now
        RUNNING.add(a)
        await p.queue_graphics(a, "calidad")
        await t.step(2)
        await end(p)
        RUNNING.clear()
        p._watch_active = set()
        await t.step(30)

    async def nothing(p):
        pass
    with followed() as t:
        run(go(m.Plugin(), lambda p: p._unload()))
        eq(((d / "settings.ini").read_text(), m._get_last(a)["gfx_pending"]), (INI, "calidad"), "unloaded")
        run(go(m.Plugin(), nothing))
    assert (d / "settings.ini").read_text() != INI and len(m._stamps(a)) == 1


@test
def a_queue_whose_close_cannot_be_confirmed_stays():
    """The game isn't seen running when it's queued (its processes can't be read, or it had just gone)."""
    a, d = steam("Invisible", {"i.x86_64": ELF, "settings.ini": INI})
    look(a)

    async def go(p):
        assert await p.queue_graphics(a, "calidad")
        await t.step(30)
        await p.get_game(a)
        await t.step(10)
    with followed() as t:
        run(go(m.Plugin()))
    eq(((d / "settings.ini").read_text(), m._get_last(a)["gfx_pending"], m._stamps(a)), (INI, "calidad", []), "kept, not written")
    run(session(m.Plugin(), a, lambda: None))

    async def close():
        await m.Plugin()._apply_queued(a, m._get_last(a)["gfx_pending"])
    run(close()) if m._get_last(a).get("gfx_pending") else None
    assert (d / "settings.ini").read_text() != INI, "written at its next close"


@test
def closed_as_it_was_being_queued():
    """The panel had it open, and by the time it's queued it's gone: the backend says whether anybody's going to see that close. If nobody is, the panel asks for it to be written: it takes the
    place of what's queued, once it's confirmed closed, and nothing's left for later nor written twice. Opened again meanwhile, it goes on queued."""
    a, d = steam("Se Fue", {"s.x86_64": ELF, "settings.ini": INI})
    look(a)

    async def go(p):
        RUNNING.add(a)
        eq(await p.queue_graphics(a, "calidad", None, None, True), True, "open: its close is followed")
        await p.queue_graphics(a, None)
        await t.step()
        RUNNING.clear()
        for k in ("_sessions", "_running_now", "_watch_active"):
            setattr(p, k, {a: {}} if k == "_sessions" else {a})
            eq(await p.queue_graphics(a, "calidad", None, None, True), True, f"its close is still the watcher's: {k}")
            setattr(p, k, {} if k == "_sessions" else set())
        eq(await p.queue_graphics(a, "calidad"), True, "not asked")
        eq(await p.queue_graphics(a, "calidad", None, None, True), "closed")
        await t.step(30)
        eq(((d / "settings.ini").read_text(), m._get_last(a)["gfx_pending"]), (INI, "calidad"), "nobody writes it")
        RUNNING.add(a)
        r = await p.apply_graphics(a, "calidad")
        eq((r["ok"], r["code"], (d / "settings.ini").read_text(), m._get_last(a)["gfx_pending"], m._stamps(a)), (False, "running", INI, "calidad", []), "opened again")
        RUNNING.clear()
        p._last_seen = {}
        eq((await p.apply_graphics(a, "calidad"))["ok"], True)
        await t.step(30)
    was, m.CLOSED_WAIT_S = m.CLOSED_WAIT_S, 0
    try:
        with followed() as t:
            run(go(m.Plugin()))
    finally:
        m.CLOSED_WAIT_S = was
    eq(((d / "settings.ini").read_text() != INI, m._get_last(a).get("gfx_pending"), len(m._stamps(a))), (True, None, 1))


@test
def opened_again_before_its_close_is_confirmed():
    """Optimize as the game's closing (the panel asks for it to be written at once if Steam has it closed): opened again before it's been gone for CLOSED_QUIET_S, nothing's written nor
    copied, and it's said that it's open. Left for its close then, that one writes it, once."""
    a, d = steam("Otra Vez", {"o.x86_64": ELF, "settings.ini": INI})
    look(a)
    was, m.CLOSED_WAIT_S, m.CLOSED_QUIET_S = (m.CLOSED_WAIT_S, m.CLOSED_QUIET_S), 3, 2
    p = m.Plugin()

    async def go():
        RUNNING.add(a)
        press = asyncio.ensure_future(p.apply_graphics(a, "calidad"))
        await asyncio.sleep(0.3)
        RUNNING.clear()  # gone for a moment, less than what's waited for
        await asyncio.sleep(1.2)
        RUNNING.add(a)
        r = await press
        eq((r["ok"], r.get("code"), (d / "settings.ini").read_text(), m._stamps(a), (m._get_last(a) or {}).get("preset")), (False, "running", INI, [], None))
        with followed() as t:
            RUNNING.add(a)
            m.CLOSED_QUIET_S = 0
            assert await p.queue_graphics(a, "calidad")
            await t.step()
            eq((d / "settings.ini").read_text(), INI, "still open")
            RUNNING.clear()
            await t.step(30)
    try:
        run(go())
    finally:
        m.CLOSED_WAIT_S, m.CLOSED_QUIET_S = was
        RUNNING.clear()
    eq(((d / "settings.ini").read_text() != INI, m._get_last(a).get("gfx_pending"), m._get_last(a)["preset"], len(m._stamps(a))), (True, None, "calidad", 1))


@test
def a_shortcut_that_changes_after_a_session_nobody_saw():
    a = 3100018910
    f, alfa, bravo = alfa_bravo(a, "fugaz2")
    vdf = STEAM / "userdata/1/config/shortcuts.vdf"

    async def go(p, looks):
        RUNNING.add(a)
        await p.queue_graphics(a, "calidad")
        swap_unseen(vdf, bravo)
        if looks:
            await p.get_game(a)
        RUNNING.clear()
        await t.step(30)
    for looks in (False, True):
        with followed() as t:
            run(go(m.Plugin(), looks))
        eq((f.read_text(), m._stamps(a)), (INI, []), looks)
        swap_unseen(vdf, alfa)
        eq((calm_look(a)[1], m._get_last(a)["gfx_pending"]), (["calidad"], "calidad"), (looks, "it goes on with its game"))
        m._set_last(a, gfx_pending=None, gfx_waits=None)


class Rails:
    """SweetSpot's root helper, made up: reads(n) is the state of the nth reading (the last one stays)."""

    def __init__(self, *reads):
        self.reads, self.orders = [dict(zip(("pl1", "min", "max"), r)) for r in reads], []

    def __call__(self, cmd):
        now = self.reads[0]
        if cmd == "get":
            if len(self.reads) > 1:
                self.reads.pop(0)
            return {"ok": now["pl1"] is not None, **now}
        w = int(cmd.split()[1])
        self.orders.append(w)
        if not now["min"] <= w <= now["max"]:
            return {"ok": False, "error": "out of range"}
        for r in self.reads:
            r["pl1"] = w
        return {"ok": True, **self.reads[0]}


def base_file():
    d = json.loads(m.POWER_BASE.read_text())
    return {k: v for k, v in d.items() if k != "boot"} if isinstance(d, dict) else d


@contextlib.contextmanager
def rails(*reads, base=None):
    was, m._helper = m._helper, Rails(*reads)
    p = m.Plugin()
    p._power_backend, p._native_ok = lambda: "helper", lambda: True
    m.POWER_BASE.unlink(missing_ok=True)
    if base is not None:
        put(m.POWER_BASE, json.dumps(base))
        p._load_base()
    try:
        yield p, m._helper
    finally:
        m._helper = was
        m.POWER_BASE.unlink(missing_ok=True)


@test
def the_helper_is_only_asked_by_the_last_whole_reading():
    """What is there, the least and the most it takes, all from the reading right before writing: for the second limit both it
    and the one that has to go back. Refused, nothing is left saved."""
    b = {"tid": "t", "req": 1, "watts": 15, "expect": [17]}
    back = {"tid": "t", "req": 2, "watts": 17, "expect": [15], "restore": True}
    no = lambda x: {"tid": "t", "req": x["req"], "voided": True}  # noqa: E731
    for what, reads in (("the most goes down after the first reading (review of 0d7a7c6)", [(17, 8, 30), (17, 8, 14), (17, 8, 14)]), ("it no longer takes the original", [(17, 8, 30), (17, 8, 16)]),
                        ("from the start", [(17, 8, 16)]), ("the least goes up", [(17, 8, 30), (17, 16, 30)]), ("someone changes it in between", [(17, 8, 30), (20, 8, 30)]),
                        ("changed before", [(20, 8, 30)]), ("no reading", [(None, None, None)]), ("no second reading", [(17, 8, 30), (None, None, None)]),
                        ("no most", [(17, 8, None)]), ("no least the second time", [(17, 8, 30), (17, None, 30)])):
        with rails(*reads) as (p, h):
            eq((p._trial_helper_write(1, b), h.orders, p._tdp_base, m.POWER_BASE.exists()), (no(b), [], None, False), what)
    with rails((17, 8, 30)) as (p, h):
        eq((p._trial_helper_write(1, b)["watts"], h.orders, p._tdp_base, base_file()), (15, [15], 17, {"base": 17, "set": 15}))
        eq((p._trial_helper_write(1, back)["watts"], h.orders), (17, [15, 17]))
        p._native_restore()
        eq((h.orders[-1], p._tdp_base, m.POWER_BASE.exists()), (17, None, False))
    with rails((15, 16, 30)) as (p, h):  # only the second limit no longer fits: the original still goes back
        eq((p._trial_helper_write(1, back)["watts"], h.orders), (17, [17]))
        eq((p._tdp_base, m.POWER_BASE.exists()), (None, False), "what was there was the trial's: never kept as the player's")
    with rails((15, 8, 16)) as (p, h):
        eq((p._trial_helper_write(1, back), h.orders), (no(back), []))
    real = m._write_atomic
    with rails((17, 8, 30)) as (p, h):
        def full(path, text):
            if path == m.POWER_BASE:
                raise OSError(28, "No space left on device")
            real(path, text)
        m._write_atomic = full
        try:
            eq((p._trial_helper_write(1, b), h.orders, p._tdp_base), (no(b), [], None), "what can't be saved isn't changed")
        finally:
            m._write_atomic = real


@test
def the_limit_from_before_is_never_sent_when_it_does_not_fit():
    """At the close, at the unload and after a restart: it's held until the system takes it, nothing in its place, and gives
    way to what someone sets meanwhile."""
    with rails((15, 8, 14), base={"base": 17}) as (p, h):
        for _ in range(3):
            p._power_reconcile(), p._native_restore()
        eq((h.orders, p._tdp_base, base_file()), ([], 17, {"base": 17, "held": True, "set": 15, "range": [8, 14]}))
        q = m.Plugin()  # a restart
        q._power_backend, q._native_ok = p._power_backend, p._native_ok
        q._load_base()
        h.reads = [{"pl1": 15, "min": 8, "max": 16}]
        q._native_restore()
        eq(h.orders, [], "one watt short")
        h.reads = [{"pl1": 15, "min": 8, "max": 17}]
        q._native_restore()
        eq((h.orders, q._tdp_base, m.POWER_BASE.exists()), ([17], None, False), "exactly what it takes")
    for unread in ((None, None, None), (15, None, 30), (15, 8, None)):
        with rails(unread, base={"base": 17}) as (p, h):
            p._native_restore()
            eq((h.orders, p._tdp_base, p._base_held), ([], 17, True), unread)
    with rails((15, 8, 14), base={"base": 17}) as (p, h):
        p._native_restore()
        h.reads = [{"pl1": 12, "min": 8, "max": 30}]  # the player's own now
        p._native_restore()
        eq((h.orders, p._tdp_base, m.POWER_BASE.exists()), ([], None, False), "theirs stays")
    with rails((15, 8, 14), base={"base": 17}) as (p, h):  # and a trial that starts from theirs keeps theirs, not the old one
        p._native_restore()
        h.reads = [{"pl1": 20, "min": 8, "max": 30}]
        p._trial_helper_write(1, {"tid": "t", "req": 1, "watts": 18, "expect": [20]})
        eq((p._tdp_base, p._base_held, json.loads(m.POWER_BASE.read_text())["base"]), (20, False, 20))
    for bad in ("x", [17], {"base": "17"}, {"base": -5}, {"base": None}, {"base": True}, {}):
        with rails((15, 8, 30), base=bad) as (p, h):
            p._native_restore()
            eq((h.orders, p._tdp_base, json.loads(m.POWER_BASE.read_text())), ([], None, bad), "not a limit: not used, and its file stays")


@test
def who_changed_the_limit_while_one_was_held():
    """SweetSpot, the player or the console itself (blind review): only the player's change takes its place."""
    boot = m.filesafe._owner()["boot"]

    def again(p):
        q = m.Plugin()
        q._power_backend, q._native_ok = p._power_backend, p._native_ok
        q._load_base()
        return q
    # a restart in the middle of the game, and a reading that fails when it closes
    for change, want, orders in ((None, None, [17]), (20, None, [])):
        with rails((17, 8, 30)) as (p, h):
            p._native_write(12, 1999990)
            q = again(p)
            h.orders.clear()
            h.reads = [{"pl1": None, "min": None, "max": None}]
            q._native_restore()
            eq((h.orders, base_file()["set"], q._base_held), ([], 12, True))
            h.reads = [{"pl1": change or 12, "min": 8, "max": 30}]
            q._native_restore()
            eq((h.orders, q._tdp_base), (orders, want), change)
    with rails((17, 8, 30)) as (p, h):  # held, and another game with its own limit opens and closes
        p._native_write(12, 1999990)
        h.reads = [{"pl1": 12, "min": 8, "max": 16}]
        q = again(p)
        q._native_restore()
        q._native_write(10, 1999991)
        eq((q._tdp_base, base_file()["set"]), (17, 10), "the first game's limit is never kept as the player's")
        h.reads = [{"pl1": 10, "min": 8, "max": 30}]
        q._native_restore()
        eq((h.orders[-1], q._tdp_base), (17, None))
    for ends in (30, 8):  # what it took wasn't known when it was held: at one of its ends, it's still the player's
        with rails((12, 8, 30), base={"base": 17, "held": True, "set": 12, "boot": boot}) as (p, h):
            h.reads = [{"pl1": ends, "min": 8, "max": 30}]
            p._native_restore()
            eq((h.orders, p._tdp_base), ([], None), ends)
    # a file from before, that doesn't say what was set: the first reading does, then the player's change counts
    with rails((12, 8, 30), base={"base": 40, "held": True, "set": None}) as (p, h):
        p._native_restore()
        eq((h.orders, base_file()["set"], p._tdp_base), ([], 12, 40))
        h.reads = [{"pl1": 20, "min": 8, "max": 30}]
        p._native_restore()
        eq((h.orders, p._tdp_base), ([], None))
    # the console moves it itself: unplugged it takes less, before or after it's held; and starting it may set its own
    for first in ((15, 8, 20), (14, 8, 14)):
        with rails((25, 8, 30)) as (p, h):
            p._native_write(15, 1999990)
            h.orders.clear()
            for now in (first, (14, 8, 14), (14, 8, 14)):
                h.reads = [dict(zip(("pl1", "min", "max"), now))]
                p._native_restore()
                eq((h.orders, p._tdp_base), ([], 25), (first, now))
            p = again(p)
            h.reads = [{"pl1": 14, "min": 8, "max": 30}]
            p._native_restore()
            eq((h.orders, p._tdp_base), ([25], None), first)
    with rails((13, 8, 20), base={"base": 25, "held": True, "set": 15, "range": [8, 20], "boot": "another"}) as (p, h):
        p._native_restore()
        eq((h.orders, p._tdp_base, base_file()["set"]), ([], 25, 13), "another start of the console")
        h.reads = [{"pl1": 13, "min": 8, "max": 30}]
        p._native_restore()
        eq(h.orders, [25])
    # the helper rounds, and its answer says so; and when it refuses, nothing is left to put back
    with rails((25, 8, 30)) as (p, h):
        real = h.__class__.__call__
        m._helper = lambda c: {**real(h, c), **({"pl1": 11} if c.startswith("set") else {})}
        p._native_write(12, 1999990)
        eq((p._power_set, base_file()["set"]), (11, 11))
    for after, base in (((17, 8, 30), None), ((15, 8, 30), 17)):  # (partly written: it goes back)
        with rails((17, 8, 30)) as (p, h):
            real = h.__class__.__call__

            def refuses(c):
                if c.startswith("set"):
                    h.reads = [dict(zip(("pl1", "min", "max"), after))]
                    return {"ok": False}
                return real(h, c)
            m._helper = refuses
            eq((p._trial_helper_write(1, {"tid": "t", "req": 1, "watts": 15, "expect": [17]}).get("failed"), p._tdp_base, m.POWER_BASE.exists()), (True, base, base is not None))
    assert boot is None or isinstance(boot, str)


@test
def the_last_range_seen_tells_the_player_from_the_console():
    """What the console takes changes first and the player picks its end afterwards (review of 6463634): theirs, also after a
    reload. Both changing at once, or SweetSpot's value no longer fitting: the console's. Nothing is written while nothing
    changes."""
    def go(steps, reload, base=25, own=15):
        with rails((base, 8, 30)) as (p, h):
            p._native_write(own, 1999990)
            h.orders.clear()
            writes, real = [], m._write_atomic
            m._write_atomic = lambda path, text: (writes.append(1) if path == m.POWER_BASE else None, real(path, text))[1]
            try:
                for now in steps:
                    if reload:
                        q = m.Plugin()
                        q._power_backend, q._native_ok = p._power_backend, p._native_ok
                        q._load_base()
                        p = q
                    h.reads = [dict(zip(("pl1", "min", "max"), now))]
                    p._native_restore()
            finally:
                m._write_atomic = real
            return h.orders, p._tdp_base, m.POWER_BASE.exists(), len(writes)
    for reload in (False, True):
        top = [(15, 8, 20), (15, 8, 18), (15, 8, 18)]
        eq(go([*top, (18, 8, 18), (18, 8, 30)], reload)[:3], ([], None, False), (reload, "the most, picked by the player"))
        eq(go([*top, (18, 8, 30)], reload)[:3], ([], None, False), (reload, "picked just before it takes more"))
        low = [(15, 8, 20), (15, 10, 20), (15, 10, 20)]
        eq(go([*low, (10, 10, 20), (10, 8, 30)], reload)[:3], ([], None, False), (reload, "the least"))
        for end in ((18, 8, 18), (16, 16, 20)):  # both at once: the console's (one the player sets then can't be told)
            eq(go([(15, 8, 20), (15, 8, 20), end], reload)[:3], ([], 25, True), (reload, end, "at once"))
            eq(go([(15, 8, 20), end, (end[0], 8, 30)], reload)[:3], ([25], None, False), (reload, end, "and it goes back"))
        for late, end in (((15, 8, 14), (14, 8, 14)), ((15, 16, 20), (16, 16, 20))):  # what it takes first, the limit a moment later
            eq(go([(15, 8, 20), late, late, end, (end[0], 8, 30)], reload)[:3], ([25], None, False), (reload, end, "it no longer fitted"))
        eq(go([(15, 8, 20), (None, None, None), (15, 8, None), (15, 8, 18), (18, 8, 18), (18, 8, 30)], reload)[:3], ([], None, False), (reload, "with readings missing"))
        eq(go([(15, 8, 20), (15, 8, None), (None, None, None), (18, 8, 18), (18, 8, 30)], reload)[:3], ([25], None, False), (reload, "the last whole one still counts"))
        eq(go([(15, 8, 20)] * 50, reload)[3], 1, (reload, "noted once"))
        eq(go([(15, 8, 20)] * 20 + [(15, 8, 18)] * 20, reload)[3], 2, (reload, "and once more when it changes"))


@test
def a_held_limit_goes_back_once_no_game_runs():
    with rails((15, 8, 14), base={"base": 17}) as (p, h):
        p._native_restore()
        real, m._running_appids = m._running_appids, lambda marks=None, starts=None: set(RUNNING)

        async def go(running):
            RUNNING.clear()
            RUNNING.update(running)
            w = asyncio.create_task(p._watch())
            await asyncio.sleep(0.3)
            w.cancel()
        try:
            run(go(set()))
            eq(h.orders, [], "it still doesn't fit")
            h.reads = [{"pl1": 15, "min": 8, "max": 30}]
            p._sessions = {1999990: {}}
            run(go(set()))
            eq(h.orders, [], "not under a session")
            p._sessions = {}
            run(go(set()))
            eq((h.orders, p._tdp_base), ([17], None))
        finally:
            m._running_appids = real
            RUNNING.clear()


def _limits_now(p):
    port, now = m._TrialPort(p), {"current": 15, "min": 7, "max": 25}
    lo, hi = m.device.detect()["tdp_range"]
    p._power_read = lambda: dict(now)
    som, helper = m._som_get, m._helper
    m._som_get = lambda prop="TdpLimit": now[{"TdpLimit": "current", "TdpLimitMin": "min", "TdpLimitMax": "max"}[prop]]
    m._helper = lambda c: {"ok": now["min"] is not None, "min": now["min"], "max": now["max"], "pl1": now["current"]}
    for backend in ("steamos-manager", "helper"):
        p._power_backend = lambda b=backend: b
        for sys_lo, sys_hi, want in ((7, 25, (max(lo, 7), 25)), (1, 45, (lo, 45)), (None, None, (None, None)), (7, None, (None, None)), (lo + 2, hi - 2, (lo + 2, hi - 2))):
            if (sys_lo, sys_hi) == (7, None) and backend == "helper":
                continue
            now.update(min=sys_lo, max=sys_hi)
            p._limits_read = (-1e9, None)
            eq(port.limits()[:2], want, (backend, sys_lo, sys_hi))
            offer = p._trial_offer(1999990)
            if want[0] is None:
                eq((offer["ok"], offer["why"]), (False, "no_read_back"), "not offered")
    p._power_backend = lambda: "helper"  # read once for all that one operation asks
    p._limits_read, reads = (-1e9, None), []
    p._power_range = lambda: reads.append(1) or (7, 25)
    for _ in range(5):
        port.limits(), m._TrialPort(p).limits()
    eq(len(reads), 1)
    p._power_range = lambda: (7, 18)  # it has just gone down: what lets a write out never uses the one from before
    eq((port.limits()[1], port.limits(True)[1]), (25, 18))
    e, out = m.trial.Engine(OWN / "range.json", port, warmup_s=240), []
    rec = {"id": "t", "appid": 1999990, "state": "restore_pending", "mode": "auto", "owner": "helper", "restore": {"refused": 0, "request": {"value": 20, "req": 2}},
           "power": {"original": {"value": 20, "owner": "helper"}, "request": {"value": 15, "req": 1}, "confirmed_at": 1}}
    port.send, port.owner, port.read = lambda a, msg: out.append(msg), lambda a: "helper", lambda a: 15
    e._save(rec)
    p._limits_read = (time.monotonic(), (7, 25))
    e._send(e.get(1999990), {"watts": 20, "req": 2})
    eq(out, [], "sent on an old reading")
    e._save(rec)
    p._limits_read = (time.monotonic(), (7, 25))
    eq(e.check(1999990, {"tid": "t", "req": 2, "watts": 20}), False, "let through on an old reading")
    m._som_get, m._helper = som, helper
    now.update(min=7, max=25)
    asked, real = [], m._helper
    m._helper = lambda c: asked.append(c) or {"ok": True}
    try:
        for w in (26, 50, 6):
            eq(p._trial_helper_write(1, {"tid": "t", "req": 1, "watts": w, "expect": [15]}), {"tid": "t", "req": 1, "voided": True}, w)
        now.update(max=None)
        eq(p._trial_helper_write(1, {"tid": "t", "req": 1, "watts": 15, "expect": [15]}).get("voided"), True, "not known now")
        eq(asked, [], "never sent, nor brought into range")
    finally:
        m._helper = real
        m.POWER_BASE.unlink(missing_ok=True)


@test
def the_limits_a_trial_may_write_are_the_consoles_now():
    """What its system takes at that moment, not the model's range (which is only what profiles ask for): a player may have
    set more. When it doesn't say, nothing is allowed; and the helper isn't asked for more."""
    som, helper = m._som_get, m._helper
    try:
        _limits_now(m.Plugin())
    finally:
        m._som_get, m._helper = som, helper
        m.POWER_BASE.unlink(missing_ok=True)


@test
def whose_trial_it_is():
    """What the trial's engine is told about an id: which game, never how it's known, and nothing while it isn't sure."""
    a, vdf = 3100018920, STEAM / "userdata/1/config/shortcuts.vdf"
    f, alfa, bravo = alfa_bravo(a, "ensayo")
    whose = m._TrialPort(m.Plugin()).whose
    g, _ = steam("De Steam", {"s.x86_64": ELF})
    eq(whose(g), f"steam:{g}")
    one = whose(a)
    assert one and len(one) == 24 and set(one) <= set("0123456789abcdef"), one
    exe = HOME / "Juegos/ensayo/Launcher.exe"  # renamed in its place: the same game, whose data stays, and the same name
    exe.rename(exe.with_name("Lanzador.exe"))
    shortcuts([(a, "Atajo", exe.with_name("Lanzador.exe"), "--game-id alfas")])
    look(a)
    eq(whose(a), one, "renamed")
    exe.with_name("Lanzador.exe").rename(exe)
    put(vdf, alfa), look(a)
    eq(whose(a), one)
    swap_unseen(vdf, bravo)
    eq(whose(a), None, "its data hasn't changed hands yet")
    look(a)
    two = whose(a)
    assert two and two != one
    put(vdf, alfa[:-3])
    eq(whose(a), None, "can't be read whole")
    put(vdf, alfa)
    look(a)
    eq(whose(a), one, "the same one again")
    shortcuts([(a, "Atajo", HOME / "Juegos/ensayo/Launcher.exe", "--game-id alfas -rara 1")])
    m._set_last(a, fps_target=40)
    eq(whose(a), None, "an option nobody knows")
    # and the real engine through it: the limit of one never acts with the other
    p = m.Plugin()
    e, sent = p._tr(), []
    e.port.send = lambda appid, msg: sent.append(msg)
    e.port.read = lambda appid: 15
    e.port.owner = lambda appid: "helper"
    swap_unseen(vdf, vdf.read_bytes()), put(vdf, alfa), look(a)
    rec = {"id": "t1", "appid": a, "who": one, "state": "restore_on_launch", "mode": "auto", "owner": "helper", "launches": 1, "restore": {"refused": 0},
           "power": {"original": {"value": 20, "owner": "helper"}, "request": {"value": 15, "req": 5}, "confirmed_at": 1}}
    e._save(rec)
    put(vdf, bravo)
    for looks in (False, True):
        look(a) if looks else None
        e.start("start:x", {a}), e.launch(a, {}, "l"), e.tick(a, 60, True), e.retry(a)
        eq((sent, e.get(a)), ([], None), looks)
    put(vdf, alfa)
    look(a)
    e.launch(a, {}, "l2"), e.tick(a, 60, True)
    eq([(x["watts"], x.get("restore")) for x in sent], [(20, True)])
    m.TRIALS.unlink(missing_ok=True)


# ------------------------------------------------------------------ regressions: the bundled profiles

@test
def bundled_profiles_as_regressions():
    was, m.PROFILES_DIR = m.PROFILES_DIR, SHIPPED
    try:
        d4 = json.loads((SHIPPED / "2446852746.json").read_text())
        keys = {f["key"]: f["value"] for p in d4["presets"].values() for f in p.get("files") or []}
        text = "".join(f"{k} {v}\n" for k, v in keys.items())
        own, other = 2446852746, 3100005001
        for a in (own, other, 2344520):
            put(user(a) / "Documents/Diablo IV/LocalPrefs.txt", text)
        for a in (own, other):
            put(user(a).parents[1] / "Program Files (x86)/Diablo IV/Diablo IV.exe", PE)
        setup = put(HOME / "Downloads/Battle.net-Setup.exe", PE)
        shortcuts([(own, "Diablo IV (Battle.net)", setup), (other, "Diablo IV", setup)])
        for a in (own, other):
            eq(profile_of(a), ("Diablo IV (Battle.net)", True), a)
            round_trip(a, user(a) / "Documents/Diablo IV/LocalPrefs.txt",
                       [user(b) / "Documents/Diablo IV/LocalPrefs.txt" for b in (own, other, 2344520) if b != a])
        eq(json.loads((SHIPPED / "2344520.json").read_text())["adapter_verified"], False, "Steam's edition")
        eq(profile_of(2344520), ("Diablo IV", False), "still not verified")
        r = run(m.Plugin().get_game(2483190))
        eq((r["can_apply_graphics"], r["profile"]["name"]), (False, "Forza Horizon 6"), "no file: open it first")
        r = run(m.Plugin().apply_graphics(2483190, "equilibrado"))
        eq((r["ok"], r.get("code")), (False, "file_missing"))
    finally:
        m.PROFILES_DIR = was


@test
def every_shortcut_profile_says_what_it_needs():
    """A bundled profile with a shortcut's id and no evidence declared would never be used."""
    for f in SHIPPED.glob("*.json"):
        if int(f.stem) >= m.STEAM_SHORTCUT_MIN:
            d = json.loads(f.read_text())
            assert d.get("shortcut", {}).get("executable") and d["shortcut"].get("title"), f.name


# ------------------------------------------------------------------ whose process it is

@test
def a_shortcuts_process_is_known_by_its_64_bit_id():
    env = lambda **k: [f"{a}={b}".encode() for a, b in k.items()]  # noqa: E731
    gid = (N1 << 32) | 0x02000000
    eq(m._env_appids(env(SteamGameId=gid)), {N1})
    eq(m._env_appids(env(SteamAppId=1234, SteamGameId=1234)), {1234})
    eq(m._env_appids(env(SteamAppId=0, SteamGameId=gid, STEAM_COMPAT_DATA_PATH=f"/x/compatdata/{N1}")), {N1})
    eq([m._env_is(env(SteamAppId=0, SteamGameId=gid), a) for a in (N1, N2)], [True, False], "still open")
    eq([m._env_is(env(WINEPREFIX=f"/x/compatdata/{N1}/pfx"), a) for a in (N1, N2)], [True, False])
    eq(m._env_appids(env(STEAM_COMPAT_DATA_PATH="/x/compatdata/0", SteamGameId="abc", SteamAppId="")), set())


if __name__ == "__main__":
    ok = 0
    for fn in TESTS:
        try:
            shutil.rmtree(m.PROFILES_DIR)
            m.PROFILES_DIR.mkdir()
            (STEAM / "userdata/1/config/shortcuts.vdf").unlink(missing_ok=True)
            for n in (N1, N2, N3):  # each test's shortcuts start with nothing known and an empty prefix
                shutil.rmtree(STEAM / f"steamapps/compatdata/{n}", True)
                for d in (m.DISCOVERED_DIR, m.APPLIED_DIR, m.BACKUP_DIR):
                    for f in d.glob(f"{n}*"):
                        shutil.rmtree(f) if f.is_dir() else f.unlink()
            m.INSTALLS.unlink(missing_ok=True)
            shutil.rmtree(m.OTHER_PROGRAMS, True)
            for f in (m.SESSIONS, m.PDC_PENDING):
                f.unlink(missing_ok=True)
            fn()
            ok += 1
        except Exception:
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    shutil.rmtree(OWN, True)
    shutil.rmtree(t.TMP, True)
    print(f"\n{ok}/{len(TESTS)} passed")
    sys.exit(ok != len(TESTS))
