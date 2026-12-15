#!/usr/bin/env python3
"""sweetspotctl — SweetSpot from the desktop (same backend and same data as the plugin).

  sweetspotctl games                      installed games (Steam, and non-Steam with a prefix) and status
  sweetspotctl show <appid>               profile, Proton, detected settings and presets
  sweetspotctl apply <appid> <preset>     apply bateria|equilibrado|rendimiento|calidad (game closed)
  sweetspotctl capture <appid> <preset>   save the game's current settings as a preset
  sweetspotctl restore <appid>            restore the original settings
  sweetspotctl verify <appid>             did the game keep the last applied profile?
  sweetspotctl proton <appid> [tool]      show/change the game's Proton (via Steam)
  sweetspotctl launch <appid>             launch the game through Steam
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
PLUGIN_SRC = Path(__file__).resolve().parent.parent  # the project checkout (same code as the plugin)
INSTALLED = HOME / "homebrew/plugins/sweetspot"

shim = types.ModuleType("decky")
shim.DECKY_PLUGIN_DIR = str(PLUGIN_SRC)  # the project's profiles and code (the most recent)
shim.DECKY_PLUGIN_SETTINGS_DIR = str(HOME / "homebrew/settings/sweetspot")
shim.DECKY_PLUGIN_RUNTIME_DIR = str(HOME / "homebrew/data/sweetspot")
shim.DECKY_USER_HOME = str(HOME)
logging.basicConfig(level=logging.WARNING, format="%(message)s")
shim.logger = logging.getLogger("sweetspotctl")


async def _emit(*a):
    print("  [notice]", *a[1:])


shim.emit = _emit
sys.modules["decky"] = shim
sys.path.insert(0, str(PLUGIN_SRC))
sys.path.insert(0, str(PLUGIN_SRC / "py_modules"))
import main as m  # noqa: E402

CEF = r"""
const expr = process.argv.at(-1);
const tabs = await (await fetch("http://127.0.0.1:8080/json")).json();
const tab = tabs.find(t => t.title === "SharedJSContext");
if (!tab) { console.error("Steam is not running"); process.exit(1); }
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
            continue  # corrupt manifest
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
            st = (cap.get("engine") or cap["format"]) + f" · {len(cap['keys'])} settings" if cap else "not detected"
            print(f"{a:>12}  {n[:40]:40}  profile:{'yes' if prof and prof.get('_source') != 'auto' else 'no':3} {st}")
    elif cmd == "show":
        a = int(args[0])
        g = await p.get_game(a)
        prof = g["profile"] or {}
        try:
            dt = details(a)
        except SystemExit as e:
            dt = {"compat": f"? ({e})"}
        print(f"Game {a}  {dt.get('name', '')}")
        print(f"  ProtonDB: {(g['protondb'] or {}).get('tier', 'no data')}")
        pr = prof.get("proton") or {}
        print(f"  Current Proton: {dt.get('compat') or 'default'}  | recommended: {pr.get('recommended', '-')}")
        print(f"  Settings: {g['capture_info']}")
        print(f"  Can apply?: {g['can_apply_graphics']}  | running: {g['running']}  | backups: {len(g['backups'])}")
        for k in m.PRESETS:
            x = (prof.get("presets") or {}).get(k)
            if x:
                tag = "⭐ saved" if x.get("captured_at") else (f"auto {x['engine_auto']}" if x.get("engine_auto") else "")
                print(f"  - {k:11} {len(x.get('files') or [])} changes {tag}  {x.get('summary', '')[:90]}")
    elif cmd == "apply":
        print(await p.apply_graphics(int(args[0]), args[1]))
    elif cmd == "capture":
        print(await p.capture_preset(int(args[0]), args[1]))
    elif cmd == "restore":
        print(await p.restore_backup(int(args[0]), ""))
    elif cmd == "verify":
        f = m.APPLIED_DIR / f"{args[0]}.json"
        if not f.exists():
            raise SystemExit("No applied profile pending verification.")
        r = m._check_values(int(args[0]), json.loads(f.read_text())["changes"])
        print(f"{r['total'] - len(r['reverted'])}/{r['total']} values kept")
        for x in r["reverted"]:
            print(f"  ✗ {x['key']}: applied {x['applied']} → now {x['now']}")
    elif cmd == "proton":
        a = int(args[0])
        if len(args) > 1:
            steam_js(f"SteamClient.Apps.SpecifyCompatTool({a}, {json.dumps(args[1])})")
        print(details(a))
    elif cmd == "launch":
        subprocess.Popen(["steam", "steam://rungameid/" + str((int(args[0]) << 32) | 0x02000000 if int(args[0]) >= 2**31 else int(args[0]))], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        print("launched")
    else:
        print(__doc__)


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:]))
