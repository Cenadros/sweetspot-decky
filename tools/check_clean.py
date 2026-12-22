"""Diagnóstico de la auditoría inicial. Ejecutar desde la raíz sin privilegios."""

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

if __name__ != "__main__":
    raise ImportError("Este diagnóstico se ejecuta como script")
if sys.argv[1:] not in (["rog_ally_x"], ["steam_deck_lcd"]):
    raise SystemExit("Uso: python3 tools/check_clean.py rog_ally_x|steam_deck_lcd")
if os.geteuid() == 0:
    raise SystemExit("Ejecuta el diagnóstico sin privilegios de root.")

sys.path.insert(0, str(Path.cwd() / "tests"))
import test_device as t

os.environ["SWEETSPOT_SYSROOT"] = str(t.ROOTS[sys.argv[1]])
m = t.import_main()
for directory in (
    m.STEAM,
    m.HOME,
    m.DISCOVERED_DIR,
    m.BACKUP_DIR,
    m.RESEARCH_LOCAL.parent,
):
    if not directory.resolve().is_relative_to(t.TMP.resolve()):
        raise RuntimeError("Entorno de pruebas sin aislar")
m._game_running = lambda a: False
m._http_json = lambda *a, **kw: None
m.research.claude_bin = lambda home: "/mock/claude"
p = m.Plugin()
txt = "[Video]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nEffectsQuality=High\nVSync=true\nMusicVolume=73\n"
ue = "[/Script/Engine.GameUserSettings]\nbUseVSync=True\n[ScalabilityGroups]\nsg.ShadowQuality=3\nsg.TextureQuality=3\nsg.EffectsQuality=3\nsg.ReflectionQuality=3\n"
cases = [
    ("Empty", None, ""),
    ("INI", "settings.ini", txt),
    (
        "JSON",
        "settings.json",
        json.dumps(
            {
                "ShadowQuality": "High",
                "TextureQuality": "High",
                "ReflectionQuality": "High",
                "EffectsQuality": "High",
                "MusicVolume": 73,
            }
        ),
    ),
    ("Numbers", "settings.ini", txt.replace("High", "3").replace("VSync=true", "")),
    ("Unreal", "Saved/Config/Windows/GameUserSettings.ini", ue),
    ("Small", "settings.ini", "[Video]\nShadowQuality=High\nTextureQuality=High\n"),
    ("Binary", "settings.bin", b"\0\1" * 200),
    ("Native", "settings.ini", txt),
    ("Shortcut", "settings.ini", txt),
]


async def run():
    print(m.device.detect()["id"])
    for i, (name, fn, data) in enumerate(cases):
        a = 3100000099 if name == "Shortcut" else 1999900 + i
        root = m.STEAM / "steamapps"
        folder = root / "common" / name
        folder.mkdir(parents=True)
        if name != "Shortcut":
            (root / f"appmanifest_{a}.acf").write_text(
                f'"name" "{name}"\n"installdir" "{name}"'
            )
        if name == "Native":  # a Linux program: what tells its platform (docs/design/u4)
            (folder / "native.x86_64").write_bytes(b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x03\x00" + bytes(64))
        if fn:
            base = (
                folder
                if name == "Native"
                else root
                / f"compatdata/{a}/pfx/drive_c/users/steamuser/AppData/Local"
                / name
            )
            f = base / fn
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data if isinstance(data, bytes) else data.encode())
            before = f.read_bytes()
        d = await p.get_game(a)
        pr = (d["profile"] or {}).get("presets", {}).get("equilibrado", {})
        print(
            name,
            "detect",
            d["can_capture"],
            "apply",
            d["can_apply_graphics"],
            "keys",
            len(pr.get("files", [])),
            "W",
            pr.get("tdp_w"),
            "cap",
            d["fps_cap"]["available"],
            "research",
            d["research"]["available"],
            end=" ",
        )
        if d["can_apply_graphics"]:
            r = await p.apply_graphics(a, "equilibrado")
            print("written", r, fn and before != f.read_bytes(), end=" ")
            if r["ok"]:
                print(
                    "restored",
                    (await p.restore_last(a))["ok"],
                    before == f.read_bytes(),
                    end=" ",
                )
        print("manual", d["gfx_manual"])
        if name == "Native":
            loc = m._find_app(a)
            print(
                "Native direct search",
                len(m.discovery.discover(Path(loc["prefix"]), loc["install_dir"])),
            )
        if name == "INI":
            m.RESEARCH_LOCAL.parent.mkdir(exist_ok=True, parents=True)
            m.RESEARCH_LOCAL.touch()
            print("with local marker", (await p.get_game(a))["research"]["available"])
            m.RESEARCH_LOCAL.unlink()
        if name == "Empty":
            m._set_last(
                a,
                panel={"state": "optimized", "goal": "equilibrado"},
                fps_cap=m._game_fps(a, "equilibrado"),
            )
            print("learn context", p._learn_context(a))
    for a in [2344520, 2446852746, 3100000098, 2483190]:
        if a != 2483190:
            path = m._expand("{user}/Documents/Diablo IV/LocalPrefs.txt", a)
            if not path.resolve().is_relative_to(t.TMP.resolve()):
                raise RuntimeError("Ruta fuera del entorno temporal")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                'ShadowQuality "2"\nTextureQuality "2"\nReflectionQuality "2"\n'
            )
        d = await p.get_game(a)
        print(
            a,
            (d["profile"] or {}).get("name"),
            d["can_apply_graphics"],
            len(d["diffs"].get("equilibrado", [])),
            (await p.apply_graphics(a, "equilibrado")).get("error"),
        )


try:
    asyncio.run(run())
finally:
    shutil.rmtree(t.TMP)
