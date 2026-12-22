"""'Research this game': Claude Code (the user's account) turns the discovered settings file into 4 profiles.

Security: safe mode, no file or command tools (only WebSearch/WebFetch), empty working directory,
session not saved. What is sent is built once by payload(): the game's name and engine, the device, and recognised
graphics settings with simple values, under their short names (never a section, registry path or account prefix).
The preview shows exactly that request, and the research refuses to run if it changed since.
Everything that comes back is validated: only keys that exist in the file and values of the same type are accepted.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time

import hashlib

from . import device, discovery
from .i18n import tr

PRESETS = ["bateria", "equilibrado", "rendimiento", "calidad"]

def preset_goals(dev: dict | None = None) -> dict:
    """What each profile aims for on this device (Spanish: it steers the answer's language)."""
    dev = dev or device.detect()
    hz = dev["max_hz"]
    top = "90-120 FPS" if hz >= 120 else f"hasta {hz} FPS"
    return {
        "bateria": "máxima autonomía: 40 FPS (o 30 si no llega), resolución/escala baja, efectos caros apagados",
        "equilibrado": f"60 FPS estables a {dev['res_native'][1]}p (con escalado FSR/temporal si el juego lo tiene),"
                       " calidad media",
        "rendimiento": f"la máxima fluidez posible ({top} si el juego lo permite), gráficos bajos",
        "calidad": "la mejor imagen que aguante 40-45 FPS estables",
    }

SCHEMA = {
    "type": "object",
    "required": ["presets", "confidence", "sources"],
    "properties": {
        "confidence": {"type": "string", "enum": ["alta", "media", "baja"]},
        "sources": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "notes": {"type": "string"},
        "presets": {
            "type": "object",
            "required": PRESETS,
            "properties": {
                k: {
                    "type": "object",
                    "required": ["summary", "target_fps", "tdp_w", "changes"],
                    "properties": {
                        "summary": {"type": "string"},
                        "target_fps": {"type": "integer"},
                        "tdp_w": {"type": "integer"},
                        "resolution": {"type": "string"},
                        "upscaling": {"type": "string"},
                        "changes": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["key", "value", "label"],
                                "properties": {
                                    "key": {"type": "string"},
                                    "value": {"type": "string"},
                                    "label": {"type": "string"},
                                    "text": {"type": "string"},
                                },
                            },
                        },
                        "manual": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "required": ["label", "text"],
                                "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
                            },
                        },
                    },
                }
                for k in PRESETS
            },
        },
    },
}


def short_names(keys) -> dict:
    """Short name (without the registry/section path) → full key, if unambiguous."""
    out, seen = {}, {}
    for k in keys:
        sh = re.split(r"[|/]", k)[-1]
        seen[sh] = seen.get(sh, 0) + 1
        out[sh] = k
    return {sh: k for sh, k in out.items() if seen[sh] == 1}


def claude_bin(home: str = "") -> str | None:
    for p in (f"{home}/.local/bin/claude" if home else None, os.path.expanduser("~/.local/bin/claude"), shutil.which("claude")):
        if p and os.path.exists(p):
            return p
    return None


def build_prompt(name: str, engine: str | None, fmt: str, values: dict, dev: dict | None = None) -> str:
    dev = dev or device.detect()
    inv = {k: sh for sh, k in short_names(values).items()}
    rows = "\n".join(f"- {inv.get(k, k)} = {v}" for k, v in values.items())
    goals = "\n".join(f"- {k}: {g}" for k, g in preset_goals(dev).items())
    return f"""Eres un experto en optimizar juegos de PC para la {dev["desc_es"]}.

Juego: {name}
Motor: {engine or "desconocido"}
Archivo de ajustes ({fmt}). Claves y valores actuales:
{rows}

Tarea: OBLIGATORIO usar WebSearch (al menos 2 búsquedas, p. ej. «<juego> PCGamingWiki» y «<juego> Steam Deck settings»)
y WebFetch sobre las páginas útiles antes de responder. Investiga este juego en la web (PCGamingWiki, guías de Steam Deck/ROG Ally, foros) para saber qué significa cada
clave y qué valores admite, y propón 4 perfiles para {dev["short_es"]}:
{goals}

Reglas estrictas:
- En "changes" usa SOLO claves de la lista de arriba, copiadas exactamente (el nombre tal cual aparece antes del «=»).
- El "value" debe tener el mismo formato que el valor actual (p. ej. "dword:00000002" si el actual es dword, "true"/"false",
  números como texto). No inventes rangos: si no estás seguro de qué valores admite una clave, no la cambies.
- No toques claves de ventana, monitor o pantalla completa salvo la resolución.
- "label" en español y corto (p. ej. "Sombras"); "text" = el valor legible en español (p. ej. "Alto").
- "manual": ajustes que el usuario debe poner a mano en el menú del juego porque no están en el archivo
  (label + text en español, p. ej. {{"label": "Escalado", "text": "FSR Calidad"}}). Inclúyelos solo si importan.
- "summary": una frase en español; "tdp_w" entre {dev["tdp_range"][0]} y {dev["tdp_range"][1]}; "sources": las URLs que usaste.
- "confidence": "alta" solo si encontraste documentación clara de las claves.
Devuelve solo el JSON pedido."""


def run(request: dict, home: str, gate, timeout: int = 600) -> dict:
    """Ask Claude Code about one request (payload). The process starts through gate.unless_stopped and is killed, with
    whatever it started, as soon as the gate is stopped (cancel or revoke) or after `timeout` seconds."""
    exe = claude_bin(home)
    if not exe:
        raise RuntimeError(tr("err.research.noClaude"))
    prompt = prompt_for(request)
    cwd = tempfile.mkdtemp(prefix="ally-research-")
    try:
        cmd = [exe, "-p", "--safe-mode", "--no-session-persistence", "--model", "sonnet",
               "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch",
               "--output-format", "json", "--json-schema", json.dumps(SCHEMA)]
        env = {k: v for k, v in os.environ.items() if not k.startswith("DECKY_")}
        env.update(HOME=home, USER=os.path.basename(home.rstrip("/")), PATH=f"{home}/.local/bin:/usr/bin:/bin")
        proc = gate.unless_stopped(lambda: subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=cwd, env=env,
            start_new_session=True))  # its own group: see the kill below
        t0, pending = time.monotonic(), prompt
        while True:
            try:
                stdout, stderr = proc.communicate(pending, timeout=1)
                break
            except subprocess.TimeoutExpired:
                pending = None  # already written
                if gate.stopped or time.monotonic() - t0 > timeout:
                    try:  # Claude Code and whatever it started (tools keep the output open otherwise)
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        proc.kill()
                    proc.communicate()
                    raise RuntimeError(tr("err.research.cancelled") if gate.stopped else tr("err.research.noResponse"))
        if gate.stopped:
            raise RuntimeError(tr("err.research.cancelled"))
        r = subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise RuntimeError((r.stderr or r.stdout or tr("err.research.noResponse")).strip()[:300])
    if out.get("is_error"):
        raise RuntimeError(str(out.get("result") or out.get("subtype"))[:300])
    data = out.get("structured_output")
    if data is None:
        txt = out.get("result") or ""
        m = re.search(r"\{.*\}", txt, re.S)
        if not m:
            raise RuntimeError(tr("err.research.noProfile"))
        data = json.loads(m.group(0))
    return data


# Settings whose name says they hold who the player is or where they connect: never sent, whatever the value.
# Whole words of the key (CamelCase and snake_case split), so "DirectionalShadow" or "PowerSave" are kept.
_PRIVATE_WORDS = {"user", "username", "player", "playername", "account", "profile", "nick", "nickname", "name", "email",
                  "mail", "login", "steamid", "uid", "guid", "uuid", "token", "password", "passwd", "secret", "server",
                  "host", "hostname", "address", "ip", "url", "uri", "path", "dir", "directory", "folder", "id", "key",
                  "apikey", "auth", "session", "save", "slot", "language", "locale", "region", "country", "mac"}
# Anything that can point at a person, a machine or a place, in a key or a value
_PRIVATE_TEXT = re.compile(r"\d{7,}|@|\b\d{1,3}(\.\d{1,3}){3}\b|[0-9a-f]{8}-[0-9a-f]{4}-|https?:|www\.|[a-z]:[\\/]|"
                           r"\\\\|(^|[\\/])(users|home|documents|appdata)([\\/]|$)", re.I)
# Values that are a setting, not free text. Numbers and a resolution; numeric registry values (checked on their own:
# their 8 or 16 hex digits are not an ID); a word only if it is a known graphics option or one a checked profile of
# this game lists for that setting. Anything else (a name, a free word) is not sent.
_NUMBER = re.compile(r"-?\d{1,6}(\.\d{1,6})?|\d{3,5}x\d{3,5}")
_REGISTRY_NUMBER = re.compile(r"dword:[0-9a-f]{8}|qword:[0-9a-f]{16}", re.I)
GRAPHICS_WORDS = frozenset("""
true false on off yes no none disabled enabled enable disable auto automatic default custom
lowest verylow very_low low lower medium med mid normal high higher veryhigh very_high highest ultra ultra_high
epic cinematic extreme insane max maximum min minimum potato
performance balanced quality ultraquality ultra_quality ultraperformance ultra_performance native nativeaa
dlaa dlss fsr fsr1 fsr2 fsr3 fsr4 xess tsr taa taau fxaa smaa msaa ssaa cas nis
bilinear trilinear anisotropic point linear
fullscreen windowed borderless exclusive windowedfullscreen
x2 x4 x8 x16 2x 4x 8x 16x
""".split())
_LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_.\- ]{0,47}")


def _words(text: str) -> list:
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)]


def _private_key(key: str) -> bool:
    words = _words(re.split(r"[|/\\]", str(key))[-1])
    return any(w in _PRIVATE_WORDS for w in words) or any(a + b in _PRIVATE_WORDS for a, b in zip(words, words[1:]))


def _label(fmt: str, key: str) -> str | None:
    """The setting's short name, if it is a graphics setting that can be sent; None otherwise."""
    if _PRIVATE_TEXT.search(str(key)):  # the whole key: a per-account or per-path section drops the setting
        return None
    label = discovery.key_name(fmt, str(key)).rpartition("|")[2].rpartition("\\")[2].strip()
    sec = str(key).rpartition("/")[0] if fmt == "ini" else ""
    if not _LABEL.fullmatch(label) or _private_key(label):
        return None
    if sec and discovery.NOT_GFX.search(sec.rpartition("/")[2]):  # [Audio] Quality is not a graphics setting
        return None
    if not (discovery.is_gfx(label) or sec.endswith("ScalabilityGroups")):
        return None
    return label


def safe_name(name: str | None) -> str | None:
    """The game's name without anything personal (a shortcut's name is the player's own text)."""
    n = re.sub(r"\S*(@|https?:|www\.|[\\/])\S*|\d{7,}", " ", str(name or ""))
    n = re.sub(r"\s+", " ", n).strip(" -_.")[:60]
    return n or None


def safe_value(v: str, known=()) -> bool:
    """A value that may be sent (see GRAPHICS_WORDS)."""
    bare = str(v).strip().strip('"')
    if not bare or len(bare) > 40:
        return False
    if _REGISTRY_NUMBER.fullmatch(bare):
        return True
    if _PRIVATE_TEXT.search(bare):
        return False
    if _NUMBER.fullmatch(bare):
        return True
    low = bare.lower()
    return bool(re.fullmatch(r"[a-z0-9_ ]{1,24}", low)) and (low.replace(" ", "_") in GRAPHICS_WORDS
                                                              or low.replace(" ", "") in GRAPHICS_WORDS
                                                              or bare in known)


def safe_values(values: dict, fmt: str = "ini") -> dict:
    """{label: value} of the settings that may be sent (see payload)."""
    return {s["label"]: s["value"] for s in payload("x", None, fmt, values, {"id": "-"})[0]["settings"]}


def checked_profile(profile: dict | None) -> bool:
    """Positive evidence that a profile's values are real options of the game: shipped with the plugin
    (provenance "bundled"), its adapter checked, and its mapping checked against the game's own menu. A discovered,
    captured, learned or AI-made profile, or one without these marks, never qualifies."""
    p = profile or {}
    prov = p.get("provenance") or {}
    return bool(not p.get("research") and p.get("adapter_verified") is True and prov.get("source") == "bundled"
                and prov.get("adapter_checked") is True
                and (p.get("mapping_verified") or p.get("menu_check") or p.get("checked")))


def known_options(profile: dict | None) -> dict:
    """{key: values} a checked profile (checked_profile) lists for each setting; {} for any other. Pass the bundled
    file as shipped, not a profile merged with what was learned or captured on the device."""
    out: dict = {}
    if not checked_profile(profile):
        return out
    for pr in (profile.get("presets") or {}).values():
        for f in pr.get("files") or []:
            if f.get("captured_at") or pr.get("captured_at") or pr.get("engine_auto"):
                continue
            k = f.get("key")
            if k is None:
                continue
            vals = out.setdefault(k, set())
            vals.add(str(f.get("value")).strip('"'))
            vals.update(str(o).strip('"') for o in (f.get("options") or {}))
    return out


def payload(name: str | None, engine: str | None, fmt: str, values: dict, dev: dict | None = None,
            known: dict | None = None) -> tuple:
    """(request, labels, removed). `request` is everything a research sends and the preview shows, all of it; `labels`
    maps each label back to its key (kept here, never sent); `removed` counts the settings left out. `known`: the
    options a checked profile of this game lists per key (known_options)."""
    dev = dev or device.detect()
    known = known or {}
    seen, labels, settings = {}, {}, []
    for k in sorted(values, key=str):
        v = str(values[k])
        label = _label(fmt, k)
        if not label or not safe_value(v, known.get(k, ())):
            continue
        n = seen[label] = seen.get(label, 0) + 1
        if n > 1:  # two settings with the same short name: numbered, never told apart by their (private) prefix
            label = f"{label} #{n}"
        labels[label] = k
        settings.append({"label": label, "value": v})
    request = {"name": safe_name(name), "engine": safe_name(engine), "format": fmt, "device": dev.get("id"),
               "settings": settings}
    return request, labels, len(values) - len(settings)


def digest(request: dict) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def prompt_for(request: dict, dev: dict | None = None) -> str:
    """The exact text sent: built only from the request."""
    return build_prompt(request["name"] or "?", request.get("engine"), request["format"],
                        {s["label"]: s["value"] for s in request["settings"]}, dev)


def _same_type(cur: str, new: str) -> bool:
    cur, new = str(cur), str(new)
    m = re.match(r"^(dword|hex(?:\(\w+\))?|qword):", cur)
    if m:
        return new.startswith(m.group(1) + ":") and (m.group(1) != "dword" or re.fullmatch(r"dword:[0-9a-fA-F]{8}", new))
    if cur.lower() in ("true", "false"):
        return new.lower() in ("true", "false")
    if re.fullmatch(r"-?\d+", cur):
        return bool(re.fullmatch(r"-?\d+", new))
    if re.fullmatch(r"-?\d+(\.\d+)?", cur):
        return bool(re.fullmatch(r"-?\d+(\.\d+)?", new))
    return True


def to_profile(appid: int, name: str, spec: dict, values: dict, data: dict, labels: dict | None = None) -> tuple:
    """Convert the response into a plugin profile. Returns (profile, number of dropped changes). `labels` (from payload)
    maps the names that were sent back to the file's keys: an answer about anything else is dropped."""
    keys = set(spec["keys"])
    shorts = {lb: k for lb, k in labels.items() if k in keys} if labels is not None else short_names(spec["keys"])
    dropped = 0
    presets = {}
    # readable text for each value, gathered from all profiles (stored in "options" to show «Alto» rather than «dword:…»)
    opts: dict = {}
    for k in PRESETS:
        for c in ((data.get("presets") or {}).get(k) or {}).get("changes") or []:
            if c.get("text"):
                ck = str(c.get("key"))
                opts.setdefault(shorts.get(ck, "") if labels is not None else ck if ck in keys else shorts.get(ck, ck), {})[str(c.get("value")).strip('"')] = str(c["text"])[:40]
    for k in PRESETS:
        src = (data.get("presets") or {}).get(k) or {}
        files, settings = [], {}
        for c in src.get("changes") or []:
            key, val = str(c.get("key", "")), str(c.get("value", ""))
            key = shorts.get(key, "") if labels is not None else key if key in keys else shorts.get(key, key)
            if key not in keys or not _same_type(values.get(key, ""), val):
                dropped += 1
                continue
            label = str(c.get("label") or key)[:40]
            ent = {"file": spec["file"], "format": spec["format"], "key": key, "value": val,
                   "label": label, "setting": label}
            if opts.get(key):
                ent["options"] = opts[key]
            files.append(ent)
            settings[label] = str(c.get("text") or val)[:40]
        if not files:
            continue
        pr = {
            "files": files,
            "settings": settings,
            "summary": str(src.get("summary") or "")[:200],
            "target_fps": max(30, min(144, int(src.get("target_fps") or 60))),
            "tdp_w": device.clamp_tdp(src.get("tdp_w") or 15),
            "engine_auto": "IA",
        }
        if src.get("resolution"):
            pr["resolution"] = str(src["resolution"])[:20]
        if src.get("upscaling"):
            pr["upscaling"] = str(src["upscaling"])[:30]
        for m in (src.get("manual") or [])[:6]:
            if isinstance(m, dict) and m.get("label") and m.get("text"):
                settings.setdefault(str(m["label"])[:40], str(m["text"])[:60])
        presets[k] = pr
    prof = {
        "appid": appid,
        "name": name,
        "device": device.detect()["id"],  # made for (and on) this device: no "check the resolution" notice
        "capture": spec,
        # A guess from the web, not a checked adapter: it goes through the same checks as a discovered file
        "adapter_verified": False,
        "provenance": {"source": "ai_research", "provider": "claude_code", "checked": False},
        "confidence": data.get("confidence", "baja"),
        "sources": [s for s in (data.get("sources") or []) if isinstance(s, str) and s.startswith("http")][:6],
        "research": {"at": time.strftime("%Y-%m-%d %H:%M"), "by": "Claude Code", "notes": str(data.get("notes") or "")[:400]},
        "presets": presets,
    }
    return prof, dropped
