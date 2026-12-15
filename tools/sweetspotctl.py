#!/usr/bin/env python3
"""sweetspotctl — SweetSpot desde el escritorio (mismo backend y mismos datos que el plugin).

  sweetspotctl games                      juegos instalados (Steam y no-Steam con prefijo) y estado
  sweetspotctl show <appid>               perfil, Proton, ajustes detectados y presets
  sweetspotctl apply <appid> <preset>     aplica bateria|equilibrado|rendimiento|calidad (juego cerrado)
  sweetspotctl capture <appid> <preset>   guarda los ajustes actuales del juego como preset
  sweetspotctl restore <appid>            restaura los ajustes originales
  sweetspotctl verify <appid>             ¿el juego respetó el último perfil aplicado?
  sweetspotctl proton <appid> [tool]      muestra/cambia el Proton del juego (vía Steam)
  sweetspotctl launch <appid>             lanza el juego con Steam
"""
import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import types
from pathlib import Path

HOME = Path.home()
PLUGIN_SRC = Path(__file__).resolve().parent.parent  # el proyecto (mismo código que el plugin)
INSTALLED = HOME / "homebrew/plugins/sweetspot"

shim = types.ModuleType("decky")
shim.DECKY_PLUGIN_DIR = str(PLUGIN_SRC)  # perfiles y código del proyecto (lo más reciente)
shim.DECKY_PLUGIN_SETTINGS_DIR = str(HOME / "homebrew/settings/sweetspot")
shim.DECKY_PLUGIN_RUNTIME_DIR = str(HOME / "homebrew/data/sweetspot")
shim.DECKY_USER_HOME = str(HOME)
logging.basicConfig(level=logging.WARNING, format="%(message)s")
shim.logger = logging.getLogger("sweetspotctl")


async def _emit(*a):
    print("  [aviso]", *a[1:])


shim.emit = _emit
sys.modules["decky"] = shim
sys.path.insert(0, str(PLUGIN_SRC))
sys.path.insert(0, str(PLUGIN_SRC / "py_modules"))
import main as m  # noqa: E402

CEF = r"""
const expr = process.argv.at(-1);
const tabs = await (await fetch("http://127.0.0.1:8080/json")).json();
const tab = tabs.find(t => t.title === "SharedJSContext");
if (!tab) { console.error("Steam no está abierto"); process.exit(1); }
const ws = new WebSocket(tab.webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({id:1, method:"Runtime.evaluate", params:{expression:expr, awaitPromise:true, returnByValue:true}}));
ws.onmessage = (m) => { const r = JSON.parse(m.data); if (r.id===1) { console.log(JSON.stringify(r.result?.result?.value ?? null)); ws.close(); } };
"""


def steam_js(expr: str):
    node = HOME / ".local/bin/node"
    r = subprocess.run([str(node), "--input-type=module", "-e", CEF, "--", expr], capture_output=True, text=True,
                       timeout=30)
    if r.returncode:
        raise SystemExit(r.stderr.strip())
    return json.loads(r.stdout.strip() or "null")


def details(appid: int):
    return steam_js(f"""new Promise(r=>{{let u;u=SteamClient.Apps.RegisterForAppDetails({appid},d=>{{setTimeout(()=>u.unregister(),0);
      r({{name:d.strDisplayName, compat:d.strCompatToolName, launch:d.strLaunchOptions}})}})}})""")


def all_games():
    out = {}
    S = HOME / ".local/share/Steam/steamapps"
    for mf in S.glob("appmanifest_*.acf"):
        t = mf.read_text(errors="ignore")
        ma, mn = re.search(r'"appid"\s+"(\d+)"', t), re.search(r'"name"\s+"([^"]+)"', t)
        if not (ma and mn):
            continue  # manifiesto dañado
        a, n = int(ma.group(1)), mn.group(1)
        if not re.search(r"Proton|Steam Linux Runtime|Steamworks|Redistributable", n):
            out[a] = n
    for d in (S / "compatdata").iterdir():
        if d.name.isdigit() and int(d.name) >= 2**31 and int(d.name) not in out:
            out[int(d.name)] = "(no-Steam)"
    return out


async def run(cmd, args):
    p = m.Plugin()
    for d in (m.USER_PROFILES_DIR, m.CAPTURES_DIR, m.DISCOVERED_DIR, m.BACKUP_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if cmd == "games":
        for a, n in sorted(all_games().items(), key=lambda x: x[1]):
            prof = m._load_profile(a)
            if not (prof and prof.get("capture")):
                try:
                    m._auto_detect(a)
                    prof = m._load_profile(a)
                except Exception:
                    pass
            cap = (prof or {}).get("capture")
            st = (cap.get("engine") or cap["format"]) + f" · {len(cap['keys'])} ajustes" if cap else "sin detectar"
            print(f"{a:>12}  {n[:40]:40}  perfil:{'sí' if prof and prof.get('_source') != 'auto' else 'no':3} {st}")
    elif cmd == "show":
        a = int(args[0])
        g = await p.get_game(a)
        prof = g["profile"] or {}
        try:
            dt = details(a)
        except SystemExit as e:
            dt = {"compat": f"? ({e})"}
        print(f"Juego {a}  {dt.get('name', '')}")
        print(f"  ProtonDB: {(g['protondb'] or {}).get('tier', 'sin datos')}")
        pr = prof.get("proton") or {}
        print(f"  Proton actual: {dt.get('compat') or 'por defecto'}  | recomendado: {pr.get('recommended', '-')}")
        print(f"  Ajustes: {g['capture_info']}")
        print(f"  ¿Se puede aplicar?: {g['can_apply_graphics']}  | en marcha: {g['running']}  | copias: {len(g['backups'])}")
        for k in m.PRESETS:
            x = (prof.get("presets") or {}).get(k)
            if x:
                tag = "⭐ guardado" if x.get("captured_at") else (f"auto {x['engine_auto']}" if x.get("engine_auto") else "")
                print(f"  - {k:11} {len(x.get('files') or [])} cambios {tag}  {x.get('summary', '')[:90]}")
    elif cmd == "apply":
        print(await p.apply_graphics(int(args[0]), args[1]))
    elif cmd == "capture":
        print(await p.capture_preset(int(args[0]), args[1]))
    elif cmd == "restore":
        print(await p.restore_backup(int(args[0]), ""))
    elif cmd == "verify":
        f = m.APPLIED_DIR / f"{args[0]}.json"
        if not f.exists():
            raise SystemExit("No hay perfil aplicado pendiente de verificar.")
        r = m._check_values(int(args[0]), json.loads(f.read_text())["changes"])
        print(f"{r['total'] - len(r['reverted'])}/{r['total']} valores respetados")
        for x in r["reverted"]:
            print(f"  ✗ {x['key']}: aplicado {x['applied']} → ahora {x['now']}")
    elif cmd == "proton":
        a = int(args[0])
        if len(args) > 1:
            steam_js(f"SteamClient.Apps.SpecifyCompatTool({a}, {json.dumps(args[1])})")
        print(details(a))
    elif cmd == "launch":
        subprocess.Popen(["steam", "steam://rungameid/" + str((int(args[0]) << 32) | 0x02000000 if int(args[0]) >= 2**31 else int(args[0]))], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        print("lanzado")
    else:
        print(__doc__)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:]))
