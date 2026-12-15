"""SweetSpot — backend.

Recomienda y aplica, por juego, la configuración óptima para la ROG Ally X:
Proton, opciones de arranque, ajustes gráficos (editando los archivos de
configuración del juego, con copia de seguridad) y límites de FPS/TDP.
"""
import asyncio
import json
import os
import re
import shutil
import ssl
import time
import urllib.request
from pathlib import Path

import sys

import decky

# ----- Privilegios. Decky arranca el plugin como root (flag «root») solo para poder cambiar el TDP sin Panel
# de Control. Lo primero: lanzar el ayudante de TDP (único código que sigue como root, solo escribe los límites
# de potencia) y volver al usuario normal para todo lo demás: archivos de juegos, Steam, Claude, gamescope.
_TDP_HELPER = None
PPT_DIR = Path("/sys/class/firmware-attributes/asus-armoury/attributes")


def _migrate_old_name():
    """El plugin se llamaba «Ally Advisor» (carpetas ally-advisor): copia sus datos la primera vez."""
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
    if (PPT_DIR / "ppt_pl1_spl/current_value").exists() and helper.exists():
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
from advisor import autoprofile, discovery, engines, ludusavi, research  # noqa: E402

PLUGIN_DIR = Path(decky.DECKY_PLUGIN_DIR)
PROFILES_DIR = PLUGIN_DIR / "profiles"
USER_PROFILES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "profiles"
BACKUP_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "backups"
CAPTURES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "captures"
DISCOVERED_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "discovered"
LEARN_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "learn"
APPLIED_DIR = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "applied"
OVERRIDES_DIR = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "overrides"
PDC_PENDING = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "pdc_pending.json"  # TDP a guardar en Panel de Control
POWER_LOG = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "power_log.json"  # consumo real de batería por juego y perfil
BAT = Path("/sys/class/power_supply/BAT0")
# «Investigar este juego» usa el Claude Code de esta consola: solo se activa si existe este archivo
# (lo crea el dueño a mano). La versión publicada no lo trae, así que no usa la cuenta de nadie.
RESEARCH_LOCAL = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "ia_local"
CRASHES = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "crashes.json"  # historial de partidas: duración, Proton, cierres
SHORT_S = 60      # menos que esto: «se cerró enseguida»
STABLE_S = 600    # 10 min sin fallos: esa versión de Proton funciona
SESSIONS = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "sessions.json"  # FPS y vatios por partida y perfil
MIN_SESSION_S = 300
WARMUP_S = 240  # portada, menús y carga: no representan el juego


def _apu_watts():
    """Consumo del APU (sensor PPT de amdgpu), funciona también enchufado."""
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (h / "name").read_text().strip() == "amdgpu" and (h / "power1_average").exists():
                return int((h / "power1_average").read_text()) / 1e6
        except (OSError, ValueError):
            pass
    return None


def _apu_temp():
    """Temperatura del procesador (k10temp Tctl), en °C."""
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            if (h / "name").read_text().strip() == "k10temp":
                return int((h / "temp1_input").read_text()) / 1000
        except (OSError, ValueError):
            pass
    return None


def _buildid(appid: int):
    """Versión instalada (buildid de Steam): sirve para saber si una actualización cambió el rendimiento."""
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


# ----- Límite de FPS con gamescope (el de Steam no actúa en esta consola: Steam no gestiona su pantalla)
GAMESCOPECTL = shutil.which("gamescopectl") or ("/usr/bin/gamescopectl" if Path("/usr/bin/gamescopectl").exists() else None)
CAP_MARK = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "fps_cap_on"  # pusimos un límite y hay que quitarlo


def _gamescope_cap(fps: int) -> bool:
    """Fija (o quita con 0) el límite de FPS de gamescope. Afecta a lo que esté en pantalla."""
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
    decky.logger.info(f"Límite de FPS de gamescope: {fps or 'sin límite'} ({'ok' if ok else 'error'})")
    return ok


# ----- FPS propios: gamescope por número de juego (py_modules/advisor/fpsprobe.py, proceso aparte).
# No dependen de Panel de Control; Panel queda como respaldo en el frontend.
FPSPROBE = PLUGIN_DIR / "py_modules/advisor/fpsprobe.py"


def _probe_fps(appid: int, seconds: float) -> dict:
    import subprocess
    py = shutil.which("python3", path="/usr/bin:/bin") or "/usr/bin/python3"
    try:
        r = subprocess.run([py, "-I", str(FPSPROBE), str(int(appid)), str(float(seconds))],
                           capture_output=True, timeout=seconds + 8,
                           env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"})
        return json.loads(r.stdout.decode() or "{}")
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


# ----- TDP propio (solo sin Panel de Control). Panel, si está, es el dueño de la energía: nunca escribimos.
NATIVE_TDP = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "native_tdp.json"  # {appid: vatios}


def _panel_active() -> bool:
    home = Path(decky.DECKY_USER_HOME) / "homebrew"
    if not (home / "plugins/Panel de Control/plugin.json").exists():
        return False
    try:
        dis = json.loads((home / "settings/loader.json").read_text()).get("disabled_plugins") or []
    except (OSError, ValueError):
        dis = []
    return "Panel de Control" not in dis


def _helper(cmd: str) -> dict:
    h = _TDP_HELPER
    if h is None or h.poll() is not None:
        return {"ok": False, "error": "sin ayudante de TDP"}
    try:
        h.stdin.write((cmd + "\n").encode())
        h.stdin.flush()
        return json.loads(h.stdout.readline().decode() or "{}")
    except (OSError, ValueError) as e:
        return {"ok": False, "error": str(e)}


def _native_get() -> dict:
    try:
        return json.loads(NATIVE_TDP.read_text())
    except (OSError, ValueError):
        return {}


LIVE_FPS_WIN = 6        # muestras (≈ 3 min, una cada 30 s) para decidir que el juego va por debajo del objetivo
LIVE_TEMP_C = 94        # el procesador empieza a frenarse hacia 95-100 °C
LIVE_TEMP_N = 4         # comprobaciones seguidas (≈ 2 min) por encima
LIVE_BAT_PCT = 20


def _fmt_h(h: float) -> str:
    m = max(0, round(h * 60))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def _live_warnings(ses: dict, now: float, fps, temp, bat: dict) -> list:
    """Decide qué avisar con lo que se lleva de partida. Marca en la sesión lo ya avisado."""
    warned = ses.setdefault("warned", [])
    out = []
    el = now - ses["t0"]
    if el < 180:  # la carga inicial y los menús no cuentan
        return out
    T = ses.get("target")
    if fps:
        ring = ses.setdefault("live_fps", [])
        ring.append(float(fps))
        del ring[:-LIVE_FPS_WIN]
        low = [x for x in ring if x < T * 0.9] if T else []
        if T and "fps" not in warned and len(ring) >= LIVE_FPS_WIN and len(low) >= LIVE_FPS_WIN - 2:
            avg = sum(ring) / len(ring)  # mayoría de muestras por debajo: no una bajada suelta
            if avg < T * 0.9:
                warned.append("fps")
                out.append({"kind": "fps", "title": f"Va a {round(avg)} FPS (objetivo {T})",
                            "body": "Lleva unos minutos por debajo. Pulsa y te propongo qué cambiar: menos gráficos, más W u otro objetivo."})
    if temp is not None:
        ses["hot_n"] = ses.get("hot_n", 0) + 1 if temp >= LIVE_TEMP_C else 0
        if ses["hot_n"] >= LIVE_TEMP_N and "temp" not in warned:
            warned.append("temp")
            out.append({"kind": "temp", "title": f"Procesador a {round(temp)} °C",
                        "body": "Lleva un rato muy caliente y puede empezar a frenarse. Bajar el TDP unos W o los gráficos lo alivia; revisa que las rejillas no estén tapadas."})
    if bat.get("status") == "Discharging" and bat.get("power_w") and bat.get("now_wh"):
        left = bat["now_wh"] / bat["power_w"]
        gh = ses.get("goal_h")
        played = el / 3600
        if gh and "goal" not in warned and played > 0.25 and played + left < gh - 0.25:
            warned.append("goal")
            out.append({"kind": "goal", "title": f"No llegarás a las {gh:g} h",
                        "body": f"A este ritmo quedan {_fmt_h(left)} (llevas {_fmt_h(played)}). Pulsa para ver una opción que gaste menos."})
        elif (bat.get("pct") or 100) <= LIVE_BAT_PCT and "bat" not in warned:
            warned.append("bat")
            out.append({"kind": "bat", "title": f"Batería al {round(bat['pct'])} %",
                        "body": f"A este ritmo quedan unos {_fmt_h(left)}."})
    return out


LAB_FILE = Path(decky.DECKY_PLUGIN_SETTINGS_DIR) / "lab.json"  # resultados del laboratorio por juego y perfil


def _battery() -> dict:
    """Batería real: capacidad actual (no la de fábrica), carga y consumo instantáneo."""
    def rd(name, div=1e6):
        try:
            return int((BAT / name).read_text().strip()) / div
        except Exception:
            return None
    full, now, design = rd("energy_full"), rd("energy_now"), rd("energy_full_design")
    power = rd("power_now")
    if power is None:  # algunos equipos solo dan corriente y voltaje
        cur, volt = rd("current_now"), rd("voltage_now")
        power = cur * volt if cur is not None and volt is not None else None
    try:
        status = (BAT / "status").read_text().strip()
    except Exception:
        status = "Unknown"
    return {"full_wh": full, "now_wh": now, "design_wh": design, "power_w": power,
            "pct": rd("capacity", 1), "status": status}
DEFAULT_TDP = {"bateria": 12, "equilibrado": 18, "rendimiento": 25, "calidad": 22}
HOME = Path(decky.DECKY_USER_HOME)
STEAM = HOME / ".local/share/Steam"

PRESETS = ["bateria", "equilibrado", "rendimiento", "calidad"]
PROTONDB_SUMMARY = "https://www.protondb.com/api/v1/reports/summaries/{appid}.json"
HTTP_TIMEOUT = 8


# ---------------------------------------------------------------- utilidades

def _http_json(url: str):
    # Decky trae su propio Python sin certificados: usar los del sistema.
    ca = next((c for c in ("/etc/ssl/certs/ca-certificates.crt", "/etc/ca-certificates/extracted/tls-ca-bundle.pem")
               if os.path.exists(c)), None)
    ctx = ssl.create_default_context(cafile=ca)
    req = urllib.request.Request(url, headers={"User-Agent": "sweetspot-decky"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT, context=ctx) as r:
        return json.loads(r.read().decode("utf-8"))


def _library_paths() -> list[Path]:
    """Bibliotecas de Steam (libraryfolders.vdf)."""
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


def _find_app(appid: int) -> dict:
    """Localiza carpeta de instalación y prefijo de Proton de un juego de Steam."""
    for lib in _library_paths():
        manifest = lib / f"steamapps/appmanifest_{appid}.acf"
        if manifest.exists():
            txt = manifest.read_text(errors="ignore")
            m = re.search(r'"installdir"\s+"([^"]+)"', txt)
            install = lib / "steamapps/common" / m.group(1) if m else None
            return {
                "install_dir": str(install) if install else None,
                "prefix": str(lib / f"steamapps/compatdata/{appid}/pfx"),
            }
    # Juegos no-Steam (accesos directos): el prefijo vive en la biblioteca principal
    return {"install_dir": None, "prefix": str(STEAM / f"steamapps/compatdata/{appid}/pfx")}


def _app_name(appid: int) -> str:
    """Nombre del juego: appmanifest (Steam) o shortcuts.vdf (accesos directos no-Steam)."""
    for lib in _library_paths():
        f = lib / f"steamapps/appmanifest_{appid}.acf"
        if f.exists():
            m = re.search(r'"name"\s+"([^"]+)"', f.read_text(errors="ignore"))
            if m:
                return m.group(1)
    for f in (STEAM / "userdata").glob("*/config/shortcuts.vdf"):
        try:
            data = f.read_bytes()
        except OSError:
            continue
        for blk in data.split(b"\x00\x02appid\x00")[1:]:
            if int.from_bytes(blk[:4], "little") == appid & 0xFFFFFFFF:
                m = re.search(rb"\x01AppName\x00([^\x00]*)\x00", blk, re.I)
                if m:
                    return m.group(1).decode("utf-8", "replace")
    return ""


def _hints(appid: int, loc: dict) -> dict:
    """Ubicaciones de ajustes conocidas por Ludusavi/PCGamingWiki."""
    try:
        return ludusavi.resolve(Path(loc["prefix"]), loc["install_dir"], appid, _app_name(appid))
    except Exception as e:
        decky.logger.error(f"Ludusavi {appid}: {e}")
        return {"files": [], "patterns": [], "registry": []}


def _known_locations(appid: int) -> dict:
    """Dónde guarda los ajustes según PCGamingWiki/Ludusavi, y si son legibles."""
    loc = _find_app(appid)
    h = _hints(appid, loc)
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


# ------------------------------------------------------------------ perfiles

def _read_profile_file(appid: int):
    # Los perfiles del usuario (p. ej. generados por Claude) tienen prioridad
    for d in (USER_PROFILES_DIR, PROFILES_DIR):
        f = d / f"{appid}.json"
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                data["_source"] = "usuario" if d == USER_PROFILES_DIR else "incluido"
                return data
            except (OSError, json.JSONDecodeError) as e:
                decky.logger.error(f"Perfil inválido {f}: {e}")
    return None


def _load_captures(appid: int) -> dict:
    f = CAPTURES_DIR / f"{appid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _load_discovered(appid: int):
    f = DISCOVERED_DIR / f"{appid}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except (OSError, json.JSONDecodeError):
        return None


def _save_discovered(appid: int, cand: dict, method: str) -> dict:
    spec = {"file": cand["file"], "format": cand["format"], "keys": cand["keys"],
            "engine": cand.get("engine"), "method": method, "source": cand.get("source"), "detected_at": time.strftime("%Y-%m-%d %H:%M")}
    DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    (DISCOVERED_DIR / f"{appid}.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False))
    return spec


def _auto_detect(appid: int):
    """Detección automática (solo si aún no hay especificación de captura)."""
    loc = _find_app(appid)
    prefix = Path(loc["prefix"])
    hints = _hints(appid, loc)
    if not prefix.exists() and not hints["files"]:
        return None
    cands = discovery.discover(prefix, loc["install_dir"], hints)
    if not cands:
        return None
    best = cands[0]
    decky.logger.info(f"Detectados ajustes de {appid}: {best['file']} ({best['format']}, {len(best['keys'])} claves)")
    return _save_discovered(appid, best, "auto")


def _baseline(appid: int, spec: dict) -> dict:
    """Valores originales del juego (antes de cualquier cambio nuestro), guardados una vez."""
    f = DISCOVERED_DIR / f"{appid}.baseline.json"
    try:
        data = json.loads(f.read_text())
        if data.get("file") == spec["file"] and set(spec["keys"]) <= set(data["values"]):
            return data["values"]
    except (OSError, ValueError, KeyError):
        pass
    path = _expand(spec["file"], appid)
    src = path
    root = BACKUP_DIR / str(appid)
    for stamp in sorted(p.name for p in root.glob("*") if p.is_dir()) if root.exists() else []:
        try:
            man = json.loads((root / stamp / "manifest.json").read_text())
        except (OSError, ValueError):
            continue
        hit = next((e for e in man["files"] if e["path"] == str(path) and e.get("backup")), None)
        if hit:
            src = root / stamp / hit["backup"]
            break
    if not src.exists():
        return {}
    text = _read_raw(src).replace("\r\n", "\n")
    getter = GETTERS[spec["format"]]
    values = {}
    for k in spec["keys"]:
        try:
            values[k] = getter(text, k)
        except Exception:
            values[k] = None
    DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"file": spec["file"], "values": values}, ensure_ascii=False))
    return values


def _load_profile(appid: int):
    """Perfil del juego con los ajustes capturados por el usuario mezclados."""
    data = _read_profile_file(appid)
    disc = _load_discovered(appid)
    if not data and not disc:
        return None
    if not data:
        data = {"appid": appid, "presets": {}, "_source": "auto"}
    if disc and not data.get("capture"):
        data["capture"] = disc
    spec = data.get("capture")
    # Objetivo de FPS elegido por el usuario para cada perfil (manda sobre el del perfil)
    for k, fps in ((_get_last(appid) or {}).get("targets") or {}).items():
        prk = data.setdefault("presets", {}).get(k)
        if prk is not None and fps:
            prk["target_fps"] = int(fps)
            prk["target_user"] = True
    if engines.is_unreal(spec):
        for preset in PRESETS:
            pr = data.setdefault("presets", {}).setdefault(preset, {})
            if pr.get("files"):
                continue
            cur = engines.curated_cfg(preset, pr)  # el perfil incluido manda si describe los niveles
            cfg = cur or engines.UE_PRESETS[preset]
            pr["files"] = engines.unreal_files(spec, preset, cfg)
            if cur:
                pr["engine_auto"] = "Unreal Engine · perfil incluido"
                pr["settings"] = {**engines.unreal_display(preset, cfg),
                                  **{k: v for k, v in (pr.get("settings") or {}).items()
                                     if k.lower() not in engines._CURATED_GROUP and k != "Display Resolution"}}
                pr.setdefault("resolution", "{}x{}".format(*cfg["res"]))
            else:
                pr["settings"] = engines.unreal_display(preset)
                pr["engine_auto"] = "Unreal Engine"
                pr["summary"] = cfg["summary"]
                pr["target_fps"] = cfg["fps"] or pr.get("target_fps") or 90
                pr["resolution"] = "{}x{}".format(*cfg["res"])
            pr.setdefault("tdp_w", DEFAULT_TDP[preset])
    elif spec and spec.get("format") in GETTERS:
        try:
            base = _baseline(appid, spec)
        except Exception as e:
            decky.logger.error(f"Valores originales {appid}: {e}")
            base = {}
        for preset in PRESETS:
            pr = data.setdefault("presets", {}).setdefault(preset, {})
            if pr.get("files"):
                continue
            files, settings = autoprofile.build(spec, base, preset)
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
            pr.setdefault("tdp_w", DEFAULT_TDP[preset])
    skip = set((disc or {}).get("skip", []))
    if skip:
        for pr in (data.get("presets") or {}).values():
            if pr.get("files") and not pr.get("captured_at"):
                pr["files"] = [f for f in pr["files"] if f["key"] not in skip]
    for k, fps in ((_get_last(appid) or {}).get("targets") or {}).items():  # también en perfiles automáticos
        if (data.get("presets") or {}).get(k) is not None and fps:
            data["presets"][k]["target_fps"], data["presets"][k]["target_user"] = int(fps), True
    for preset, cap in _load_captures(appid).items():
        pr = data.setdefault("presets", {}).setdefault(preset, {})
        pr["files"] = cap["files"]
        pr["captured_at"] = cap.get("captured_at")
        pr["captured_count"] = len(cap["files"])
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
    return data


def _is_res_label(label: str) -> bool:
    """«Resolución», «Resolución (ancho)»… pero no «Resolución de sombras»."""
    return label.startswith("Resolución") and not label.startswith("Resolución de")


def _diff_rows(appid: int, pr: dict) -> list:
    """Por ajuste: valor actual en el juego → valor del perfil (como la vista de GeForce Now)."""
    texts, groups = {}, {}
    for f in pr.get("files") or []:
        path = _expand(f["file"], appid)
        if path not in texts:
            try:
                texts[path] = _read_raw(path).replace("\r\n", "\n") if path.exists() else None
            except OSError:
                texts[path] = None
        try:
            now = GETTERS[f["format"]](texts[path], f["key"]) if texts[path] is not None else None
        except Exception:
            now = None
        label = f.get("setting") or f.get("label") or f["key"]
        if _is_res_label(label):
            label = "Resolución"
        groups.setdefault(label, []).append((f, now))
    rows = []
    for label, items in groups.items():
        if label == "Resolución":
            def wh(vals):
                nums = [autoprofile.Val(v).num for v in vals]
                nums = [int(n) for n in nums if n is not None and n >= 360]
                return f"{max(nums)}×{min(nums)}" if len(nums) >= 2 else None
            now_t, new_t = wh([n for _, n in items]), wh([f["value"] for f, _ in items])
            changed = now_t != new_t
        else:
            f0, now0 = items[0]
            now_t = _value_text(f0, now0) if now0 is not None else None
            new_t = _value_text(f0, f0["value"])
            changed = any(n is None or not _same(n, f["value"]) for f, n in items)
        rows.append({"label": label, "now": now_t or "—", "new": new_t or "—", "changed": changed})
    covered = set(groups) | {f.get("label") for f in pr.get("files") or []}
    for label, val in (pr.get("settings") or {}).items():
        if label not in covered and not _is_res_label(label):
            rows.append({"label": label, "now": "—", "new": str(val), "changed": False, "manual": True})
    rows.sort(key=lambda r: (r.get("manual", False), not r["changed"]))
    return rows


def _load_overrides(appid: int) -> dict:
    try:
        return json.loads((OVERRIDES_DIR / f"{appid}.json").read_text())
    except (OSError, ValueError):
        return {}


def _save_overrides(appid: int, data: dict):
    OVERRIDES_DIR.mkdir(parents=True, exist_ok=True)
    (OVERRIDES_DIR / f"{appid}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False))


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
    profile = _load_profile(appid) or {}
    presets = profile.get("presets") or {}
    pr = presets.get(preset) or {}
    spec = profile.get("capture")
    base = {}
    if spec and spec.get("format") in GETTERS:
        try:
            base = _baseline(appid, spec)
        except Exception:
            base = {}
    ov = _load_overrides(appid).get(preset, {})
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
            # Hasta dos niveles por encima de lo conocido: si el juego no los tiene, los revierte y se ve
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



# ---------------------------------------------------------------- adaptadores
# Cada cambio: {"file": "{user}/AppData/...", "format": "ini|kv|json|xml_attr",
#               "key": "...", "value": ...}
#   ini      key = "Seccion/Clave"  (edición por líneas, conserva comentarios)
#   kv       key = "Clave"          (líneas "Clave = valor" o "Clave valor")
#   json     key = "a.b.c"          (ruta con puntos)
#   xml_attr key = "Etiqueta@atributo"  (primera coincidencia)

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
            lines[i] = f"{name}={value}"
            return "\n".join(lines) + "\n"
    new = f"{name}={value}"
    if section and cur != section and sec_end is None:
        # sección inexistente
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
            pad = len(old) - len(old.rstrip())  # algunos juegos rellenan con espacios hasta un ancho fijo
            new = str(value).ljust(len(old)) if pad else str(value)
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
    """key = "Etiqueta@atributo" o "Etiqueta[filtro=valor]@atributo" (p. ej. option[id=ShadowQuality]@value)."""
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
        raise ValueError(f"No se encontró {key}")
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
        raise ValueError(f"No se encontró {key}")
    return pat.sub(lambda m: f"{m.group(1)}{value}{m.group(3)}", text, count=1)


GETTERS = {"kv": _get_kv, "ini": _get_ini, "json": _get_json, "xml_elem": _get_xml_elem, "xml_attr": _get_xml_attr,
           "reg": discovery.get_reg}


def _read_raw(path: Path) -> str:
    """Lee sin traducir fines de línea."""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


SETTERS = {"ini": _set_ini, "kv": _set_kv, "json": _set_json, "xml_attr": _set_xml_attr,
           "xml_elem": _set_xml_elem, "reg": discovery.set_reg}


def _game_running(appid: int) -> bool:
    """Algún proceso del juego o de su prefijo de Wine sigue vivo."""
    target = f"SteamAppId={appid}".encode()
    pfx = f"/compatdata/{appid}".encode()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if target in env:
                return True
            for e in env:
                if (e.startswith(b"STEAM_COMPAT_DATA_PATH=") or e.startswith(b"WINEPREFIX=")) and pfx in e:
                    return True
        except OSError:
            continue
    return False


def _last_file(appid: int) -> Path:
    return APPLIED_DIR / f"{appid}.last.json"


def _get_last(appid: int):
    try:
        return json.loads(_last_file(appid).read_text())
    except (OSError, ValueError):
        return None


def _set_last(appid: int, **kw):
    data = _get_last(appid) or {}
    data.update(kw)
    APPLIED_DIR.mkdir(parents=True, exist_ok=True)
    _last_file(appid).write_text(json.dumps(data))


# ------------------------------------------------ situación (batería / enchufada / TV)
SITU_DEFAULT = {"bateria": "equilibrado", "enchufado": "calidad", "tv": "calidad"}


def _timeline(appid: int, sessions: list) -> list:
    """Partidas registradas + cierres inesperados, de la más reciente a la más antigua."""
    items = [dict(r, kind="ses") for r in sessions]
    try:
        cr = (json.loads(CRASHES.read_text()).get(str(appid)) or {}).get("history") or []
    except Exception:
        cr = []
    items += [{"kind": "crash", "at": c["at"], "min": round(c["dur"] / 60, 1), "tool": c.get("tool"),
               "reasons": c["reasons"]} for c in cr if c.get("reasons")]
    items.sort(key=lambda r: r["at"], reverse=True)
    return items[:12]


def _regression(sessions: list):
    """¿La última actualización del juego bajó los FPS con el mismo perfil? (≥10 min antes y después)"""
    by: dict = {}
    for r in sessions:
        if r.get("build"):
            by.setdefault(r["preset"], []).append(r)
    for preset, lst in by.items():
        builds = []
        for r in lst:
            if not builds or builds[-1] != r["build"]:
                builds.append(r["build"])
        if len(builds) < 2:
            continue
        def agg(b):
            rs = [r for r in lst if r["build"] == b]
            m = sum(r["min"] for r in rs)
            return m, (sum(r["fps"] * r["min"] for r in rs) / m if m else 0), (sum(r["w"] * r["min"] for r in rs) / m if m else 0)
        m0, f0, w0 = agg(builds[-2])
        m1, f1, w1 = agg(builds[-1])
        if m0 >= 10 and m1 >= 10 and f1 < f0 * 0.9:
            return {"preset": preset, "fps_before": round(f0, 1), "fps_after": round(f1, 1),
                    "w_before": round(w0, 1), "w_after": round(w1, 1), "build": builds[-1]}
    return None


def _situation() -> str:
    """tv si hay una pantalla externa conectada; enchufado si hay corriente; si no, bateria."""
    for c in Path("/sys/class/drm").glob("card*-*"):
        if "eDP" in c.name or "Writeback" in c.name:
            continue
        try:
            if (c / "status").read_text().strip() == "connected":
                return "tv"
        except OSError:
            pass
    for ps in Path("/sys/class/power_supply").glob("*"):
        try:
            if (ps / "type").read_text().strip() == "Mains" and (ps / "online").read_text().strip() == "1":
                return "enchufado"
        except OSError:
            pass
    return "bateria"


def _suggest(appid: int, profile) -> dict:
    """Sugerencia (nunca se aplica sola) si el perfil aplicado no encaja con la situación actual."""
    now = _situation()
    last = _get_last(appid) or {}
    prefs = last.get("situ") or {}
    out = {"situation": now, "prefs": prefs, "suggest": None}
    cur = last.get("preset")
    if not cur:
        return out
    want = prefs.get(now)
    if want is None:
        # sin preferencia aprendida: solo sugiere si el perfil actual se eligió en otra situación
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


# Procesos que solo aparecen cuando un juego falla (informe de errores de Unreal, depurador de Wine…)
CRASH_PROCS = {
    "crashreportclient": "se abrió el informe de errores de Unreal",
    "winedbg": "Wine detectó un fallo del programa",
    "werfault": "se abrió el informe de errores de Windows",
    "crashsender": "se abrió el informe de errores del juego",
    "bugsplat": "se abrió el informe de errores del juego",
}


def _running_appids(marks: dict | None = None) -> set:
    """AppIDs de juegos en marcha (Steam y no-Steam), según el entorno de sus procesos.
    Si se pasa `marks`, anota por juego los procesos de informe de fallos que estén abiertos."""
    ids = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            continue
        found = set()
        for e in env:
            if e.startswith(b"STEAM_COMPAT_DATA_PATH="):
                m = re.search(rb"/compatdata/(\d+)/?$", e)
                if m:
                    found.add(int(m.group(1)))
            elif e.startswith(b"SteamAppId="):
                v = e.split(b"=", 1)[1]
                if v.isdigit() and int(v) > 0:
                    found.add(int(v))
        ids |= found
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
    """Busca en los registros de Unity/Unreal escritos durante la partida señales de cierre por error."""
    try:
        loc = _find_app(appid)
    except Exception:
        return None
    pfx = Path(loc.get("prefix") or "/nonexistent") / "drive_c/users/steamuser"
    inst = Path(loc.get("install_dir") or "/nonexistent")
    checks = [
        (list(pfx.glob("AppData/LocalLow/*/*/Player.log")), ("Crash!!!", "Received signal SIGSEGV", "Unhandled exception"),
         "Unity registró un cierre por error"),
        (list(pfx.glob("AppData/Local/*/Saved/Logs/*.log")) + list(inst.glob("*/Saved/Logs/*.log")),
         ("=== Critical error: ===", "Fatal error!", "LowLevelFatalError"), "Unreal registró un error crítico"),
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
                return "Unreal guardó un informe de fallo"
        except OSError:
            pass
    return None


def _read_values(appid: int, spec: dict) -> dict:
    path = _expand(spec["file"], appid)
    if not path.exists():
        return {}
    text = _read_raw(path).replace("\r\n", "\n")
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
            texts[path] = _read_raw(path).replace("\r\n", "\n") if path.exists() else ""
        try:
            cur = GETTERS[c["format"]](texts[path], c["key"])
        except Exception:
            cur = None
        if cur is None or not _same(cur, c["value"]):
            reverted.append({"key": c["key"], "label": c.get("label") or c["key"], "applied": c["value"], "now": cur})
    return {"total": len(changes), "reverted": reverted}


# -------------------------------------------------------------------- plugin

class Plugin:
    _tdp_base = None  # TDP de antes de que lo cambiara el TDP propio
    async def get_game(self, appid: int) -> dict:
        """Perfil + datos de ProtonDB + estado de copias de seguridad."""
        profile = _load_profile(appid)
        if not (profile and profile.get("capture")):
            try:
                if await asyncio.to_thread(_auto_detect, appid):
                    profile = _load_profile(appid)
            except Exception as e:
                decky.logger.error(f"Detección {appid}: {e}")
        protondb = None
        if appid < 2**31:  # solo juegos de Steam
            try:
                protondb = await asyncio.to_thread(_http_json, PROTONDB_SUMMARY.format(appid=appid))
            except Exception as e:  # sin red o sin informes
                decky.logger.info(f"ProtonDB {appid}: {e}")
        backups = sorted((p.name for p in (BACKUP_DIR / str(appid)).glob("*") if p.is_dir()), reverse=True) \
            if (BACKUP_DIR / str(appid)).exists() else []
        can_apply = bool(profile and any(
            (pr := (profile.get("presets", {}).get(p) or {})).get("files")
            and (profile.get("adapter_verified") or pr.get("captured_at") or pr.get("engine_auto"))
            for p in PRESETS))
        return {
            "appid": appid,
            "profile": profile,
            "protondb": protondb,
            "backups": backups,
            "can_apply_graphics": can_apply,
            "can_capture": bool(profile and profile.get("capture")),
            "fps_cap": {"available": bool(GAMESCOPECTL), "value": (_get_last(appid) or {}).get("fps_cap")},
            "research": {
                "available": bool(RESEARCH_LOCAL.exists() and profile and profile.get("capture")
                                  and research.claude_bin(str(HOME))),
                "running": appid in getattr(self, "_research", {}),
                "done": (profile or {}).get("research"),
                "confidence": (profile or {}).get("confidence") if (profile or {}).get("research") else None,
                "sources": (profile or {}).get("sources") if (profile or {}).get("research") else None,
            },
            "capture_info": _capture_info(profile),
            "learning": (LEARN_DIR / f"{appid}.json").exists(),
            "running": await asyncio.to_thread(_game_running, appid),
            "known_locations": await asyncio.to_thread(_known_locations, appid),
            "last_applied": _get_last(appid),
            "situation": _suggest(appid, profile),
            "diffs": await asyncio.to_thread(
                lambda: {k: _diff_rows(appid, v) for k, v in ((profile or {}).get("presets") or {}).items()
                         if v.get("files")}),
        }

    async def research_game(self, appid: int, name: str) -> dict:
        """Lanza en segundo plano la investigación con Claude Code; avisa con el evento «research»."""
        appid = int(appid)
        if not RESEARCH_LOCAL.exists():  # solo en la consola del dueño (ver RESEARCH_LOCAL)
            return {"ok": False, "error": "Investigar no está activado en esta consola"}
        self._research = getattr(self, "_research", {})
        if appid in self._research:
            return {"ok": False, "error": "Ya se está investigando"}
        prof = _load_profile(appid)
        spec = (prof or {}).get("capture")
        if not spec:
            return {"ok": False, "error": "Aún no conozco el archivo de ajustes de este juego"}
        values = research.safe_values(await asyncio.to_thread(_read_values, appid, spec))
        if not values:
            return {"ok": False, "error": "No pude leer el archivo de ajustes"}

        async def job():
            t0 = time.time()
            try:
                data = await asyncio.to_thread(research.run, name, spec.get("engine"), spec["format"], values, str(HOME))
                newp, dropped = research.to_profile(appid, name, spec, values, data)
                if not newp["presets"]:
                    raise RuntimeError("La propuesta no tenía cambios válidos")
                USER_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
                f = USER_PROFILES_DIR / f"{appid}.json"
                if f.exists():
                    f.rename(f.with_suffix(f".{time.strftime('%Y%m%d-%H%M%S')}.bak"))
                f.write_text(json.dumps(newp, indent=2, ensure_ascii=False))
                res = {"ok": True, "presets": len(newp["presets"]), "dropped": dropped,
                       "confidence": newp["confidence"], "secs": round(time.time() - t0)}
                decky.logger.info(f"Investigación {appid} ({name}): {res}")
            except Exception as e:
                res = {"ok": False, "error": str(e)[:200], "secs": round(time.time() - t0)}
                decky.logger.error(f"Investigación {appid}: {e}")
            finally:
                self._research.pop(appid, None)
            await decky.emit("ally_event", "research", appid, json.dumps(res, ensure_ascii=False))

        self._research[appid] = asyncio.get_event_loop().create_task(job())
        return {"ok": True, "keys": len(values)}

    async def game_status(self, appid: int) -> dict:
        """Estado ligero para el botón de la ficha del juego (sin red ni búsquedas)."""
        profile = await asyncio.to_thread(_load_profile, appid)
        return {"has_profile": bool(profile and any((profile.get("presets") or {}).get(p, {}).get("files")
                                                     for p in PRESETS)),
                "last_applied": _get_last(appid)}

    async def set_fps_cap(self, appid: int, fps) -> bool:
        """Límite de FPS de este juego: se pone al abrirlo y se quita al cerrarlo. Si ya está abierto, al momento."""
        cap = int(fps) if fps else None
        _set_last(appid, fps_cap=cap)
        if int(appid) in getattr(self, "_sessions", {}):
            _gamescope_cap(cap or 0)
        return bool(GAMESCOPECTL)

    async def set_goal(self, appid: int, fps, hours) -> bool:
        """Lo que quiere el usuario en este juego: FPS y, opcional, horas de batería."""
        _set_last(appid, goal={"fps": int(fps) if fps else None, "hours": float(hours) if hours else None})
        return True

    async def set_target(self, appid: int, preset: str, fps) -> bool:
        """Objetivo de FPS propio para un perfil de este juego (None = el del perfil)."""
        if preset not in PRESETS:
            return False
        t = (_get_last(appid) or {}).get("targets") or {}
        if fps:
            t[preset] = int(fps)
        else:
            t.pop(preset, None)
        _set_last(appid, targets=t)
        return True

    async def keep_for_situation(self, appid: int) -> bool:
        """«No, en esta situación me quedo con el actual»: aprende la preferencia."""
        last = _get_last(appid) or {}
        if not last.get("preset"):
            return False
        prefs = last.get("situ") or {}
        prefs[_situation()] = last["preset"]
        _set_last(appid, situ=prefs)
        return True

    async def apply_graphics(self, appid: int, preset: str) -> dict:
        """Aplica los ajustes gráficos de un preset. Copia de seguridad previa."""
        if preset not in PRESETS:
            return {"ok": False, "error": f"Preset desconocido: {preset}"}
        profile = _load_profile(appid)
        pr_data = ((profile or {}).get("presets") or {}).get(preset) or {}
        if not profile or not (profile.get("adapter_verified") or pr_data.get("captured_at")
                               or pr_data.get("engine_auto")):
            return {"ok": False, "error": "Este juego no tiene adaptador de ajustes verificado."}
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": "Cierra el juego antes de aplicar ajustes gráficos."}
        changes = (profile["presets"].get(preset) or {}).get("files") or []
        if not changes:
            return {"ok": False, "error": "Este preset no cambia archivos."}

        # Agrupar por archivo y calcular el contenido nuevo antes de escribir nada
        by_file: dict[Path, list] = {}
        for c in changes:
            by_file.setdefault(_expand(c["file"], appid), []).append(c)
        new_contents = {}
        try:
            for path, cs in by_file.items():
                if not path.exists() and not all(c.get("create") for c in cs):
                    return {"ok": False, "error": f"No existe {path.name}. Abre el juego una vez y cambia algún ajuste gráfico para que lo cree."}
                raw = _read_raw(path) if path.exists() else ""
                # Respetar el fin de línea original (los juegos de Windows usan CRLF)
                nl = "\r\n" if "\r\n" in raw else "\n"
                text = raw.replace("\r\n", "\n")
                for c in cs:
                    text = SETTERS[c["format"]](text, c["key"], c["value"])
                new_contents[path] = text.replace("\n", nl) if nl != "\n" else text
        except Exception as e:
            return {"ok": False, "error": f"No se pudo preparar el cambio: {e}"}

        # Copia de seguridad
        stamp = time.strftime("%Y%m%d-%H%M%S")
        n = 0
        while (BACKUP_DIR / str(appid) / f"{stamp}-{n:02d}").exists():
            n += 1
        stamp = f"{stamp}-{n:02d}"
        bdir = BACKUP_DIR / str(appid) / stamp
        bdir.mkdir(parents=True)
        manifest = {"preset": preset, "files": []}
        for i, path in enumerate(new_contents):
            entry = {"path": str(path), "existed": path.exists()}
            if path.exists():
                shutil.copy2(path, bdir / f"{i}.bak")
                entry["backup"] = f"{i}.bak"
            manifest["files"].append(entry)
        (bdir / "manifest.json").write_text(json.dumps(manifest, indent=2))

        # Escritura atómica
        for path, text in new_contents.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".ally-tmp")
            with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
                f.write(text)
            if path.exists():
                shutil.copymode(path, tmp)
            os.replace(tmp, path)
        APPLIED_DIR.mkdir(parents=True, exist_ok=True)
        (APPLIED_DIR / f"{appid}.json").write_text(json.dumps(
            {"preset": preset, "changes": [{**{k: c[k] for k in ("file", "format", "key", "value")},
                                            "label": c.get("label") or c["key"]} for c in changes]}))
        situ = _situation()
        prefs = (_get_last(appid) or {}).get("situ") or {}
        prefs[situ] = preset  # lo que eliges en cada situación es tu preferencia para ella
        _set_last(appid, preset=preset, at=time.strftime("%d/%m %H:%M"), total=len(changes), verified=None,
                  situation=situ, situ=prefs)
        decky.logger.info(f"Aplicado preset {preset} a {appid} ({len(new_contents)} archivos)")
        return {"ok": True, "backup": stamp, "files": len(new_contents)}

    async def restore_backup(self, appid: int, stamp: str = "") -> dict:
        """Restaura una copia (por defecto la más antigua = ajustes originales)."""
        root = BACKUP_DIR / str(appid)
        stamps = sorted(p.name for p in root.glob("*") if p.is_dir()) if root.exists() else []
        if not stamps:
            return {"ok": False, "error": "No hay copias de seguridad."}
        stamp = stamp if stamp in stamps else stamps[0]
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": "Cierra el juego antes de restaurar."}
        manifest = json.loads((root / stamp / "manifest.json").read_text())
        for entry in manifest["files"]:
            path = Path(entry["path"])
            if entry.get("existed"):
                shutil.copy2(root / stamp / entry["backup"], path)
            elif path.exists():
                path.unlink()
        # Restaurar los originales deja obsoletas las copias posteriores
        if stamp == stamps[0]:
            for s in stamps:
                shutil.rmtree(root / s, ignore_errors=True)
        decky.logger.info(f"Restaurada copia {stamp} de {appid}")
        _last_file(appid).unlink(missing_ok=True)
        return {"ok": True, "restored": stamp}

    async def capture_preset(self, appid: int, preset: str) -> dict:
        """Guarda los ajustes gráficos actuales del juego como un preset."""
        if preset not in PRESETS:
            return {"ok": False, "error": f"Preset desconocido: {preset}"}
        profile = _load_profile(appid)
        spec = (profile or {}).get("capture")
        if not spec:
            return {"ok": False, "error": "Este juego no permite guardar ajustes."}
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": "Cierra el juego primero: guarda sus ajustes al salir."}
        path = _expand(spec["file"], appid)
        if not path.exists():
            return {"ok": False, "error": f"No existe {path.name}. Abre el juego y cambia algún ajuste gráfico."}
        text = _read_raw(path).replace("\r\n", "\n")
        get = GETTERS[spec["format"]]
        files = []
        for key in spec["keys"]:
            try:
                val = get(text, key)
            except Exception:
                val = None
            if val is not None:
                files.append({"file": spec["file"], "format": spec["format"], "key": key, "value": val})
        if not files:
            return {"ok": False, "error": "No se encontró ningún ajuste gráfico en el archivo."}
        caps = _load_captures(appid)
        caps[preset] = {"captured_at": time.strftime("%Y-%m-%d %H:%M"), "files": files}
        CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        (CAPTURES_DIR / f"{appid}.json").write_text(json.dumps(caps, indent=2, ensure_ascii=False))
        decky.logger.info(f"Capturado preset {preset} de {appid}: {len(files)} valores")
        return {"ok": True, "count": len(files)}

    async def learn_start(self, appid: int) -> dict:
        """Modo aprendizaje: guarda una huella antes de que el usuario cambie los gráficos."""
        loc = _find_app(appid)
        prefix = Path(loc["prefix"])
        if not prefix.exists():
            return {"ok": False, "error": "Este juego aún no tiene prefijo de Proton: ábrelo una vez primero."}
        snap = await asyncio.to_thread(discovery.snapshot, prefix, loc["install_dir"])
        LEARN_DIR.mkdir(parents=True, exist_ok=True)
        (LEARN_DIR / f"{appid}.json").write_text(json.dumps(snap))
        return {"ok": True, "files": len(snap["files"])}

    async def learn_finish(self, appid: int) -> dict:
        f = LEARN_DIR / f"{appid}.json"
        if not f.exists():
            return {"ok": False, "error": "No se había empezado la detección."}
        if await asyncio.to_thread(_game_running, appid):
            return {"ok": False, "error": "Cierra el juego primero: guarda sus ajustes al salir."}
        before = json.loads(f.read_text())
        loc = _find_app(appid)
        res = await asyncio.to_thread(discovery.learn, before, Path(loc["prefix"]), loc["install_dir"])
        f.unlink()
        if not res:
            return {"ok": False, "error": "No cambió ningún archivo de ajustes legible. El juego puede guardarlos en la nube o en un formato binario."}
        spec = _save_discovered(appid, res[0], "aprendizaje")
        return {"ok": True, "file": spec["file"], "count": len(spec["keys"])}

    async def learn_cancel(self, appid: int) -> dict:
        (LEARN_DIR / f"{appid}.json").unlink(missing_ok=True)
        return {"ok": True}

    async def forget_detection(self, appid: int) -> dict:
        (DISCOVERED_DIR / f"{appid}.json").unlink(missing_ok=True)
        return {"ok": True}

    async def get_editor(self, appid: int, preset: str) -> list:
        """Ajustes del perfil con sus opciones, para el editor del panel."""
        return await asyncio.to_thread(_editor_rows, appid, preset)

    async def set_override(self, appid: int, preset: str, key: str, value) -> dict:
        data = _load_overrides(appid)
        data.setdefault(preset, {})[key] = value
        _save_overrides(appid, data)
        return {"ok": True}

    async def clear_overrides(self, appid: int, preset: str) -> dict:
        data = _load_overrides(appid)
        data.pop(preset, None)
        _save_overrides(appid, data)
        return {"ok": True}

    async def clear_capture(self, appid: int, preset: str) -> dict:
        caps = _load_captures(appid)
        if preset in caps:
            del caps[preset]
            (CAPTURES_DIR / f"{appid}.json").write_text(json.dumps(caps, indent=2, ensure_ascii=False))
        return {"ok": True}

    async def get_tdp_pending(self) -> dict:
        """TDP elegidos aquí que se guardarán en Panel de Control al abrir cada juego."""
        try:
            return json.loads(PDC_PENDING.read_text())
        except Exception:
            return {}

    async def set_tdp_pending(self, appid: int, key: str | None = None, watts: int | None = None,
                              fps: int | None = None) -> dict:
        """fps != None → Auto-TDP con ese objetivo (watts = TDP inicial); si no, TDP fijo."""
        d = await self.get_tdp_pending()
        if watts is None:
            d.pop(str(appid), None)
        else:
            d[str(appid)] = {"key": key or str(appid), "watts": int(watts), "fps": int(fps) if fps else None}
        PDC_PENDING.parent.mkdir(parents=True, exist_ok=True)
        PDC_PENDING.write_text(json.dumps(d, indent=2))
        return d

    async def save_launch_original(self, appid: int, original: str) -> bool:
        """Guarda las opciones de arranque originales (solo la primera vez)."""
        f = BACKUP_DIR / str(appid) / "launch_original.txt"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(original)
        return True

    async def pop_launch_original(self, appid: int):
        """Devuelve y elimina las opciones de arranque originales guardadas."""
        f = BACKUP_DIR / str(appid) / "launch_original.txt"
        if not f.exists():
            return None
        text = f.read_text()
        f.unlink()
        return text

    async def has_launch_original(self, appid: int) -> bool:
        return (BACKUP_DIR / str(appid) / "launch_original.txt").exists()

    async def list_custom_tools(self) -> list:
        """Proton personalizados (GE, etc.) instalados en compatibilitytools.d."""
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

    # ----------------------------------------------------------- vigilante
    async def _watch(self):
        """Detecta inicio y cierre de juegos para aprender sus ajustes sin intervención."""
        active, gone = set(), {}
        while True:
            try:
                marks: dict = {}
                now = await asyncio.to_thread(_running_appids, marks)
                for a, m in marks.items():
                    ses = getattr(self, "_sessions", {}).get(a)
                    if ses is not None:
                        ses.setdefault("marks", set()).update(m)
                if now:
                    await asyncio.to_thread(self._sample_power, now)
                for a in now - active:
                    await self._on_start(a)
                for a in active - now:
                    gone.setdefault(a, time.monotonic())
                for a in list(gone):
                    if a in now:
                        del gone[a]
                    elif time.monotonic() - gone[a] >= 10:  # margen para que Wine guarde y cierre
                        del gone[a]
                        await self._on_exit(a)
                active = now | set(gone)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                decky.logger.error(f"Vigilante: {e}")
            await asyncio.sleep(5)

    def _sample_power(self, running: set):
        """Con un juego abierto y sin enchufar, acumula el consumo real de la batería para su perfil."""
        if len(running) == 1:
            ses = getattr(self, "_sessions", {}).get(next(iter(running)))
            w = _apu_watts()
            if ses is not None and w and not ses.get("lab") and time.time() - ses["t0"] >= WARMUP_S:  # el laboratorio cambia el TDP: no cuenta
                ses["apu_s"] += w
                ses["apu_n"] += 1
                t = _apu_temp()
                if t:
                    ses["t_s"] = ses.get("t_s", 0.0) + t
                    ses["t_n"] = ses.get("t_n", 0) + 1
                    ses["t_max"] = max(ses.get("t_max", 0.0), t)
        b = _battery()
        if b["status"] != "Discharging" or not b["power_w"] or len(running) != 1:
            return
        appid = next(iter(running))
        preset = (_get_last(appid) or {}).get("preset") or "sin_perfil"
        log = getattr(self, "_power_log", None)
        if log is None:
            try:
                log = json.loads(POWER_LOG.read_text())
            except Exception:
                log = {}
            self._power_log = log
        e = log.setdefault(str(appid), {}).setdefault(preset, {"secs": 0, "wh": 0.0})
        dt = 5  # periodo del vigilante
        e["secs"] += dt
        e["wh"] = round(e["wh"] + b["power_w"] * dt / 3600, 4)
        e["at"] = time.strftime("%Y-%m-%d")
        self._power_dirty = getattr(self, "_power_dirty", 0) + 1
        if self._power_dirty >= 12:  # guardar cada minuto
            self._power_dirty = 0
            POWER_LOG.write_text(json.dumps(log))

    async def set_session_tool(self, appid: int, tool: str, launch: str) -> bool:
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None:
            ses["tool"], ses["launch"] = tool or "", launch or ""
        return True

    def _check_crash(self, appid: int):
        ses = getattr(self, "_sessions", {}).get(appid)
        if not ses:
            return None
        dur = time.time() - ses["t0"]
        reasons = [CRASH_PROCS[k] for k in sorted(ses.get("marks", ()))]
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
            reasons.append(f"se cerró a los {round(dur)} s dos veces seguidas")
        rec = {"at": time.strftime("%Y-%m-%d %H:%M"), "dur": round(dur), "tool": ses.get("tool"),
               "launch": ses.get("launch"), "short": short, "reasons": reasons}
        g["history"] = (g["history"] + [rec])[-20:]
        if dur >= STABLE_S and not reasons and ses.get("tool") is not None:
            g["works"] = {"tool": ses["tool"], "min": round(dur / 60), "at": rec["at"]}
        CRASHES.write_text(json.dumps(d, indent=1, ensure_ascii=False))
        if reasons:
            decky.logger.warning(f"Cierre inesperado {appid}: {rec}")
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

    async def lab_active(self, appid: int, on: bool) -> bool:
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is not None:
            ses["lab"] = bool(on)
        return True

    async def add_fps(self, appid: int, avg: float, low: float, n: int) -> bool:
        """Muestra de FPS de la partida en curso (el frontend la toma de Panel de Control)."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None or n < 4 or avg <= 0:
            return False
        ses["fps"].append([round(avg, 1), round(low, 1), int(n), round(time.time() - ses["t0"])])
        return True

    # ----- TDP propio
    def _native_ok(self) -> bool:
        return _TDP_HELPER is not None and _TDP_HELPER.poll() is None and not _panel_active()

    def _native_write(self, watts: int) -> bool:
        if not self._native_ok():
            return False
        if self._tdp_base is None:  # lo que había antes de tocar nada: se devuelve al cerrar el juego
            st = _helper("get")
            if st.get("ok"):
                self._tdp_base = st["pl1"]
        r = _helper(f"set {int(watts)}")
        decky.logger.info(f"TDP propio: {watts} W ({'ok' if r.get('ok') else r.get('error')})")
        return bool(r.get("ok"))

    def _native_restore(self):
        if self._tdp_base is not None and self._native_ok():
            r = _helper(f"set {int(self._tdp_base)}")
            decky.logger.info(f"TDP propio: restaurado a {self._tdp_base} W ({'ok' if r.get('ok') else r.get('error')})")
        self._tdp_base = None

    async def native_tdp_state(self, appid: int) -> dict:
        """TDP propio para un juego: disponible solo sin Panel de Control y en la ROG Ally."""
        ok = self._native_ok()
        st = _helper("get") if ok else {}
        return {"available": ok and bool(st.get("ok")), "panel": _panel_active(),
                "min": st.get("min"), "max": st.get("max"), "current": st.get("pl1"),
                "watts": _native_get().get(str(appid)), "running": int(appid) in getattr(self, "_sessions", {})}

    async def set_native_tdp(self, appid: int, watts) -> bool:
        """Guarda el TDP del juego (None = quitarlo). Con el juego abierto se aplica ya; si no, al abrirlo."""
        if not self._native_ok():
            return False
        d = _native_get()
        if watts is None:
            d.pop(str(appid), None)
        else:
            d[str(appid)] = int(watts)
        NATIVE_TDP.write_text(json.dumps(d))
        if int(appid) in getattr(self, "_sessions", {}):
            if watts is None:
                self._native_restore()
                return True
            return self._native_write(int(watts))
        return True

    async def try_native_tdp(self, appid: int, watts) -> bool:
        """Laboratorio: aplica un TDP sin guardarlo (None = volver al guardado o al de antes). Solo con el juego abierto."""
        if int(appid) not in self._sessions or not self._native_ok():
            return False
        if watts is None:
            w = _native_get().get(str(appid))
            if w:
                return self._native_write(w)
            self._native_restore()
            return True
        return self._native_write(int(watts))

    async def sample_fps(self, appid: int, seconds: float = 4.0) -> dict:
        """Mide los FPS del juego durante unos segundos: {fps, low, frames, windows} o {error}."""
        seconds = max(0.5, min(float(seconds), 20.0))
        return await asyncio.to_thread(_probe_fps, appid, seconds)

    async def live_check(self, appid: int, fps) -> list:
        """Avisos durante la partida (solo sugerencias; cada uno una vez por partida)."""
        ses = getattr(self, "_sessions", {}).get(int(appid))
        if ses is None or ses.get("lab"):
            return []
        return _live_warnings(ses, time.time(), fps, _apu_temp(), _battery())

    def _close_session(self, appid: int):
        ses = getattr(self, "_sessions", {}).pop(appid, None)
        if not ses:
            return
        secs = time.time() - ses["t0"]
        if secs < MIN_SESSION_S or len(ses["fps"]) < 5 or not ses["apu_n"]:
            decky.logger.info(f"Partida {appid} sin registrar ({round(secs)} s, {len(ses['fps'])} muestras)")
            return
        smp = [x for x in ses["fps"] if x[3] >= WARMUP_S]
        if len(smp) < 5:
            smp = ses["fps"]
        avgs = sorted(x[0] for x in smp)
        fps = avgs[len(avgs) // 2]  # mediana: los ratos de pausa o menú no la mueven
        lows = sorted(x[1] for x in smp)
        rec = {"preset": ses["preset"], "min": round(secs / 60), "fps": round(fps, 1),
               "low": min(lows[len(lows) // 10], round(fps, 1)), "w": round(ses["apu_s"] / ses["apu_n"], 1),
               "at": time.strftime("%Y-%m-%d %H:%M"), "build": ses.get("build"), "tool": ses.get("tool"),
               "situ": ses.get("situ")}
        if ses.get("t_n"):
            rec["temp"] = round(ses["t_s"] / ses["t_n"])
            rec["tmax"] = round(ses["t_max"])
        b1 = _battery()
        if not ses.get("plug0") and b1["status"] == "Discharging" and ses.get("bat0") and b1["pct"] is not None:
            rec["bat"] = round(ses["bat0"] - b1["pct"])  # % de batería gastado en la partida
        try:
            d = json.loads(SESSIONS.read_text())
        except Exception:
            d = {}
        lst = d.setdefault(str(appid), [])
        lst.append(rec)
        d[str(appid)] = lst[-30:]
        SESSIONS.write_text(json.dumps(d))
        decky.logger.info(f"Partida {appid} registrada: {rec}")

    async def get_sessions(self, appid: int) -> dict:
        """Media por perfil de las partidas registradas (ponderada por minutos)."""
        try:
            lst = json.loads(SESSIONS.read_text()).get(str(appid), [])
        except Exception:
            lst = []
        out = {}
        for r in lst:
            e = out.setdefault(r["preset"], {"min": 0, "n": 0, "fps": 0.0, "low": 0.0, "w": 0.0})
            e["min"] += r["min"]; e["n"] += 1
            for k in ("fps", "low", "w"):
                e[k] += r[k] * r["min"]
        for e in out.values():
            for k in ("fps", "low", "w"):
                e[k] = round(e[k] / e["min"], 1) if e["min"] else 0
        cur = getattr(self, "_sessions", {}).get(int(appid))
        live = None
        if cur:
            live = {"preset": cur["preset"], "min": round((time.time() - cur["t0"]) / 60), "samples": len(cur["fps"])}
        return {"presets": out, "live": live, "history": _timeline(int(appid), lst), "regress": _regression(lst)}

    async def get_lab(self, appid: int) -> dict:
        try:
            return json.loads(LAB_FILE.read_text()).get(str(appid), {})
        except Exception:
            return {}

    async def save_lab(self, appid: int, preset: str, result: dict) -> bool:
        try:
            d = json.loads(LAB_FILE.read_text())
        except Exception:
            d = {}
        d.setdefault(str(appid), {})[preset] = result
        LAB_FILE.write_text(json.dumps(d, indent=1, ensure_ascii=False))
        decky.logger.info(f"Laboratorio {appid}/{preset}: mejor {result.get('best')} W, objetivo {result.get('target')}")
        return True

    async def get_battery(self, appid: int) -> dict:
        """Batería y consumo medido de este juego por perfil (W medios, minutos)."""
        log = getattr(self, "_power_log", None)
        if log is None:
            try:
                log = json.loads(POWER_LOG.read_text())
            except Exception:
                log = {}
        measured = {p: {"w": round(e["wh"] * 3600 / e["secs"], 1), "min": round(e["secs"] / 60)}
                    for p, e in (log.get(str(appid)) or {}).items() if e.get("secs", 0) >= 60}
        return {**_battery(), "measured": measured}

    async def _on_start(self, appid: int):
        decky.logger.info(f"Juego iniciado: {appid}")
        if not hasattr(self, "_sessions"):
            self._sessions = {}
        b0 = _battery()
        self._sessions[appid] = {"t0": time.time(), "preset": (_get_last(appid) or {}).get("preset") or "sin_perfil",
                                 "fps": [], "apu_s": 0.0, "apu_n": 0, "build": _buildid(appid),
                                 "bat0": b0["pct"], "plug0": b0["status"] != "Discharging", "situ": _situation()}
        cap = (_get_last(appid) or {}).get("fps_cap")
        if cap:
            _gamescope_cap(cap)
        w = _native_get().get(str(appid))
        if w and self._native_ok():
            self._native_write(w)
        await decky.emit("ally_event", "started", appid, "")
        profile = _load_profile(appid)
        ses = self._sessions[appid]
        ses["target"] = (((profile or {}).get("presets") or {}).get(ses["preset"]) or {}).get("target_fps")
        ses["goal_h"] = ((_get_last(appid) or {}).get("goal") or {}).get("hours")
        spec = (profile or {}).get("capture")
        LEARN_DIR.mkdir(parents=True, exist_ok=True)
        if spec:
            vals = await asyncio.to_thread(_read_values, appid, spec)
            (LEARN_DIR / f"{appid}.last.json").write_text(json.dumps(vals))
            return
        loc = _find_app(appid)
        prefix = Path(loc["prefix"])
        snap = await asyncio.to_thread(discovery.snapshot, prefix, loc["install_dir"]) if prefix.exists() \
            else {"files": {}, "reg": {}}
        (LEARN_DIR / f"{appid}.passive.json").write_text(json.dumps(snap))

    async def _on_exit(self, appid: int):
        decky.logger.info(f"Juego cerrado: {appid}")
        if CAP_MARK.exists() and not (set(getattr(self, "_sessions", {})) - {appid}):
            _gamescope_cap(0)
        if self._tdp_base is not None and not (set(getattr(self, "_sessions", {})) - {appid}):
            self._native_restore()
        if getattr(self, "_power_dirty", 0):
            self._power_dirty = 0
            POWER_LOG.write_text(json.dumps(self._power_log))
        try:
            crash = self._check_crash(appid)
            if crash:
                await decky.emit("ally_event", "crash", appid, json.dumps(crash, ensure_ascii=False))
        except Exception as e:
            decky.logger.error(f"Detección de cierres {appid}: {e}")
        try:
            self._close_session(appid)
        except Exception as e:
            decky.logger.error(f"Registro de partida {appid}: {e}")
        try:
            if not await self._verify_applied(appid):
                await self._report_status(appid)
        except Exception as e:
            decky.logger.error(f"Verificación {appid}: {e}")
        passive = LEARN_DIR / f"{appid}.passive.json"
        if passive.exists():
            before = json.loads(passive.read_text())
            passive.unlink()
            loc = _find_app(appid)
            prefix = Path(loc["prefix"])
            if not prefix.exists():
                return
            res = await asyncio.to_thread(discovery.learn, before, prefix, loc["install_dir"], True)
            if not res:
                res = await asyncio.to_thread(discovery.discover, prefix, loc["install_dir"], _hints(appid, loc))
            if res:
                spec = _save_discovered(appid, res[0], "automático")
                await decky.emit("ally_event", "detected", appid, str(len(spec["keys"])))
            return
        last = LEARN_DIR / f"{appid}.last.json"
        spec = (_load_profile(appid) or {}).get("capture")
        if spec and last.exists():
            before = json.loads(last.read_text())
            after = await asyncio.to_thread(_read_values, appid, spec)
            last.unlink()
            changed = [k for k in after if before.get(k) != after[k]]
            if before and changed and not _get_last(appid):  # con perfil aplicado ya avisa _report_status
                await decky.emit("ally_event", "changed", appid, str(len(changed)))

    async def _report_status(self, appid: int):
        """Al cerrar un juego con perfil aplicado: ¿sigue igual o se cambió algo en el juego?"""
        last = _get_last(appid)
        if not last or not last.get("preset"):
            return
        pr = ((_load_profile(appid) or {}).get("presets") or {}).get(last["preset"])
        if not pr or not pr.get("files"):
            return
        rows = [r for r in await asyncio.to_thread(_diff_rows, appid, pr) if not r.get("manual")]
        changed = [r["label"] for r in rows if r["changed"]]
        await decky.emit("ally_event", "status", appid, json.dumps({
            "preset": last["preset"], "total": len(rows), "kept": len(rows) - len(changed),
            "changed": changed[:3], "by": "user", "first": False}))

    async def _verify_applied(self, appid: int):
        """Tras la primera partida con un perfil aplicado: ¿el juego respetó los valores?"""
        f = APPLIED_DIR / f"{appid}.json"
        if not f.exists():
            return False
        rec = json.loads(f.read_text())
        f.unlink()
        r = await asyncio.to_thread(_check_values, appid, rec["changes"])
        decky.logger.info(f"Verificación {appid}: {r}")
        _set_last(appid, verified=r["total"] - len(r["reverted"]), total=r["total"])
        # Autocorrección: lo que el juego revierte no se vuelve a escribir en perfiles automáticos
        disc = _load_discovered(appid)
        learned = False
        if disc and r["reverted"]:
            keys = {x["key"] for x in r["reverted"]} & set(disc.get("keys", []))
            if keys:
                disc["skip"] = sorted(set(disc.get("skip", [])) | keys)
                learned = True
                (DISCOVERED_DIR / f"{appid}.json").write_text(json.dumps(disc, indent=2, ensure_ascii=False))
                decky.logger.info(f"Descartadas {len(keys)} claves que {appid} revierte")
        last = _get_last(appid) or {}
        await decky.emit("ally_event", "status", appid, json.dumps({
            "preset": last.get("preset"), "total": r["total"], "kept": r["total"] - len(r["reverted"]),
            "changed": [x["label"] for x in r["reverted"]][:3], "learned": learned, "by": "game", "first": True}))
        return True

    async def _main(self):
        USER_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
        CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        if CAP_MARK.exists():  # quedó puesto de antes (p. ej. se reinició el plugin con un juego abierto)
            _gamescope_cap(0)
        self.watch_task = asyncio.get_event_loop().create_task(self._watch())
        decky.logger.info("SweetSpot cargado")

    async def _unload(self):
        if getattr(self, "watch_task", None):
            self.watch_task.cancel()
        self._native_restore()
        if _TDP_HELPER is not None:
            try:
                _TDP_HELPER.stdin.close()
                _TDP_HELPER.wait(timeout=2)
            except Exception:
                _TDP_HELPER.kill()
        decky.logger.info("SweetSpot descargado")

    async def _uninstall(self):
        pass
