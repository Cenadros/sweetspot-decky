"""Perfil automático para cualquier juego cuyo archivo de ajustes se haya detectado.

Sin calibrar el juego a mano: solo toca lo que se puede deducir con seguridad.
- Resolución, VSync y límite de FPS (si el valor actual parece un número de FPS real).
- Efectos que se apagan (desenfoque, profundidad de campo, grano, aberración cromática...).
- Calidades con niveles en texto (Low/Medium/High/Ultra...) y numéricas pequeñas (0..10):
  nunca se sube por encima de tu valor original, así no se escribe un nivel que no exista.
- Nada de escaladores, antialiasing, HDR, brillo, FOV ni pantalla completa.
Las claves que el juego revierte al jugar se descartan solas (lista «skip»).
"""
import re

from . import discovery
from .i18n import tr

PRESET_LEVEL = {"bateria": 0, "rendimiento": 0, "equilibrado": 1, "calidad": None}
PRESET_RES = {"bateria": (1280, 720), "rendimiento": (1280, 720), "equilibrado": (1920, 1080),
              "calidad": (1920, 1080)}
PRESET_FPS = {"bateria": 40, "rendimiento": 0, "equilibrado": 60, "calidad": 45}
PRESET_SUMMARY = {
    "bateria": "Perfil automático: calidades al mínimo, 720p y 40 FPS.",
    "rendimiento": "Perfil automático: calidades al mínimo y 720p para sacar el máximo de FPS.",
    "equilibrado": "Perfil automático: calidades bajas-medias, 1080p y 60 FPS.",
    "calidad": "Perfil automático: tus calidades originales a 1080p y 45 FPS.",
}

SKIP = re.compile(r"default|native|initiali[sz]ed|refresh|stereo|monitor|adapter|position|hdr|bright|gamma|fov|"
                  r"sharp|fsr|dlss|xess|upscal|renderscale|resolutionscal|screenpercent|antialias|^aa$|taa|msaa|"
                  r"fxaa|smaa|fullscreen|windowmode|displaymode|framegen|reflex|antilag|latency|version|"
                  r"benchmark|first|hash|ui|hud|font|subtitle|language|scale$|window|expansion|snap", re.I)
WIDTH = re.compile(r"(width|resx|sizex|resolutionx)$", re.I)
HEIGHT = re.compile(r"(height|resy|sizey|resolutiony)$", re.I)
VSYNC = re.compile(r"v_?sync|verticalsync", re.I)
FPS = re.compile(r"fps_?limit|frame_?(rate_?)?limit|max_?fps|fps_?cap|frame_?rate_?cap|target_?fps|maxframerate",
                 re.I)
LOWSPEC = re.compile(r"low_?spec|low_?power|battery_?sav|power_?sav|potato|low_?end", re.I)
EFFECT = re.compile(r"motion_?blur|depth_?of_?field|^dof|chromatic|film_?grain|^grain|lens_?flare|vignette",
                    re.I)

# Escalera de niveles en texto: índice → variantes
LADDER = [("off", "none", "disabled"), ("verylow", "very low", "lowest"), ("low",), ("medium", "med", "normal"),
          ("high",), ("veryhigh", "very high"), ("ultra",), ("epic", "max", "maximum", "extreme"),
          ("cinematic",)]
WORD_LEVEL = {w: i for i, ws in enumerate(LADDER) for w in ws}

TOKENS_ES = {
    "texture": "Texturas", "textures": "Texturas", "shadow": "Sombras", "shadows": "Sombras",
    "reflection": "Reflejos", "reflections": "Reflejos", "effects": "Efectos", "effect": "Efectos",
    "particles": "Partículas", "particle": "Partículas", "fog": "Niebla", "water": "Agua",
    "foliage": "Vegetación", "grass": "Hierba", "vegetation": "Vegetación", "shader": "Sombreado",
    "shaders": "Sombreado", "lighting": "Iluminación", "volumetric": "Volumétrica", "detail": "Detalle",
    "distance": "Distancia", "view": "Visión", "draw": "Dibujado", "motion": "Desenfoque", "blur": "de movimiento",
    "depth": "Profundidad", "of": "de", "field": "campo", "ambient": "Oclusión", "occlusion": "ambiental",
    "anisotropic": "Filtrado anisotrópico", "filtering": "", "resolution": "Resolución", "width": "(ancho)",
    "height": "(alto)", "vsync": "VSync", "fps": "FPS", "limit": "límite", "quality": "", "level": "nivel",
    "post": "Posprocesado", "processing": "", "terrain": "Terreno", "geometry": "Geometría", "mesh": "Mallas",
    "lod": "Nivel de detalle", "clouds": "Nubes", "cloud": "Nubes", "physics": "Física", "crowd": "Público",
    "density": "densidad", "bloom": "Resplandor", "chromatic": "Aberración", "aberration": "cromática",
    "film": "Grano", "grain": "de película", "lens": "Destello", "flare": "de lente", "vignette": "Viñeteado",
    "graphics": "Gráficos", "overall": "General", "preset": "Preajuste", "global": "Global",
    "main": "", "light": "Luz principal", "illumination": "Iluminación", "tessellation": "Teselado", "screen": "Pantalla", "space": "",
}


def _base_name(fmt: str, key: str) -> str:
    name = discovery.key_name(fmt, key) if hasattr(discovery, "key_name") else key
    if fmt == "reg":
        name = key.partition("|")[2]
    name = re.sub(r"_h\d+$", "", name)
    return name.rpartition(".")[2] if fmt == "json" else name


def label_for(name: str) -> str:
    if re.fullmatch(r"(Unity)?(Graphics)?Quality_?Level|UnityGraphicsQuality|(Overall|Graphics)?Quality_?Preset",
                    name, re.I):
        return "Preajuste de calidad"
    if re.search(r"shadow_?(map_?)?resolution", name, re.I):
        return "Resolución de sombras"
    words = re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+", name.replace("sg.", ""))
    out = [TOKENS_ES.get(w.lower(), w) for w in words if w.lower() not in ("b", "screenmanager", "user", "setting",
                                                                            "settings", "option")]
    txt = " ".join(w for w in out if w).strip()
    return (txt[:1].upper() + txt[1:]) if txt else name


# ------------------------------------------------------------ valores tipados

class Val:
    """Valor de un archivo con su envoltorio, para escribirlo igual que estaba."""

    def __init__(self, raw):
        self.raw = raw
        self.kind, self.num, self.wrap = "other", None, "{}"
        if isinstance(raw, bool):
            self.kind, self.num = "bool", int(raw)
            return
        if isinstance(raw, (int, float)):
            self.kind, self.num = ("int" if isinstance(raw, int) else "float"), raw
            return
        s = str(raw).strip()
        if s.startswith('"') and s.endswith('"') and len(s) >= 2:
            self.wrap, s = '"{}"', s[1:-1]
        m = re.fullmatch(r"dword:([0-9a-fA-F]{8})", s)
        if m:
            self.kind, self.num, self.wrap = "dword", int(m.group(1), 16), "dword"
        elif s.lower() in ("true", "false"):
            self.kind, self.num, self.case = "boolw", int(s.lower() == "true"), s
        elif s.lower() in ("on", "off", "yes", "no", "enabled", "disabled"):
            self.kind, self.num, self.case = "onoff", int(s.lower() in ("on", "yes", "enabled")), s
        elif re.fullmatch(r"-?\d+", s):
            self.kind, self.num = "int", int(s)
        elif re.fullmatch(r"-?\d+\.\d+", s):
            self.kind, self.num = "float", float(s)
        elif s.lower() in WORD_LEVEL:
            self.kind, self.num, self.case = "word", WORD_LEVEL[s.lower()], s

    @property
    def numeric(self):
        return self.kind in ("int", "dword", "bool") or (self.kind == "float" and self.num == int(self.num))

    def make(self, n):
        """Mismo tipo y formato con el número n."""
        if self.kind == "bool":
            return bool(n)
        if isinstance(self.raw, (int, float)):
            return type(self.raw)(n)
        if self.kind == "dword":
            return f"dword:{int(n):08x}"
        if self.kind == "boolw":
            v = "true" if n else "false"
        elif self.kind == "onoff":
            pairs = {"on": "off", "yes": "no", "enabled": "disabled"}
            lo = self.case.lower()
            on = lo if lo in pairs else next(k for k, v in pairs.items() if v == lo)
            v = on if n else pairs[on]
        elif self.kind == "word":
            fam = LADDER[n]
            v = "normal" if (n == 3 and self.case.lower() == "normal") else fam[0]
            if re.search(r"[a-z][A-Z]", self.case) or self.case in ("Low", "Medium", "High", "Ultra", "Epic"):
                v = {"verylow": "VeryLow", "veryhigh": "VeryHigh"}.get(v, v.capitalize())
        elif self.kind == "float":
            v = f"{float(n):.6f}" if "." in str(self.raw) and len(str(self.raw).split(".")[1]) == 6 else str(float(n))
        else:
            v = str(int(n))
        if self.kind in ("boolw", "onoff", "word"):
            c = self.case
            v = v.upper() if c.isupper() else (v.capitalize() if c[:1].isupper() else v)
        return self.wrap.format(v) if self.wrap != "dword" else v

    def text(self, n):
        if self.kind == "word":
            return self.make(n).strip('"')
        if self.kind in ("bool", "boolw", "onoff"):
            return "Sí" if n else "No"
        # Escala propia del juego, desconocida: solo sabemos que 0 es lo más bajo
        return "Mínimo" if int(n) == 0 else str(int(n))


# ------------------------------------------------------------ generador

def build(spec: dict, baseline: dict, preset: str) -> tuple:
    """(files, settings) del perfil automático. baseline: {clave: valor original}."""
    fmt, f = spec["format"], spec["file"]
    skip = set(spec.get("skip", []))
    files, settings = [], {}
    w, h = PRESET_RES[preset]
    fps = PRESET_FPS[preset]
    lvl = PRESET_LEVEL[preset]

    def add(key, val, label, text):
        files.append({"file": f, "format": fmt, "key": key, "value": val, "label": label, "setting": label})
        settings[label] = text

    unity = spec.get("engine") == "Unity" or any("Screenmanager" in k for k in baseline)
    # Unity en modo juego (gamescope) vuelve siempre a la resolución de la pantalla, aunque se
    # apague «Use Native» (probado con Moonlighter 2): no se toca. La escala se pone en Steam.
    native = None
    res_ok = not unity
    res_added = False
    for key in spec.get("keys", []):
        if key in skip or key not in baseline or baseline[key] is None:
            continue
        name = _base_name(fmt, key)
        flat = re.sub(r"[\s_\-.]", "", name)
        v = Val(baseline[key])
        is_w = WIDTH.search(flat) and v.numeric and v.num >= 640 and not SKIP.search(flat.replace("Resolution", ""))
        is_h = HEIGHT.search(flat) and v.numeric and v.num >= 360 and not SKIP.search(flat.replace("Resolution", ""))
        if is_w or is_h:
            if res_ok:
                add(key, v.make(w if is_w else h), "Resolución", f"{w}×{h}")
                if native and not res_added:
                    nv = Val(baseline[native])
                    files.append({"file": f, "format": fmt, "key": native, "value": nv.make(0),
                                  "label": "Resolución", "setting": "Resolución"})
                res_added = True
            continue
        if unity and re.search(r"texture_?quality|mipmap|masterTextureLimit", flat, re.I):
            continue  # en Unity 0 es la máxima calidad (nivel de mipmap): mejor no tocarlo
        if FPS.search(flat):
            # Cada juego admite su propia lista de límites (40 suele no existir): se recomienda vía Steam.
            if v.numeric and v.num >= 20 and fps:
                settings["Límite de FPS"] = tr("auto.fpsViaSteam", fps=fps)
            continue
        if SKIP.search(flat):
            continue
        if LOWSPEC.search(flat):
            if v.kind in ("bool", "boolw", "onoff") or (v.numeric and v.num in (0, 1)):
                on = preset in ("bateria", "rendimiento")
                add(key, v.make(1 if on else v.num), "Modo de bajo consumo", "Sí" if (on or v.num) else "No")
            continue
        if VSYNC.search(flat):
            if v.kind in ("bool", "boolw", "onoff") or (v.numeric and v.num in (0, 1)):
                add(key, v.make(0), "VSync", "No")
            continue
        if EFFECT.search(flat):
            if lvl is not None and (v.kind in ("bool", "boolw", "onoff") or (v.numeric and v.num in (0, 1))):
                add(key, v.make(0), label_for(name), "No")
            continue
        if not discovery.is_gfx(name):
            continue
        # Calidad: tus valores originales. Resto: bajar hasta el nivel del perfil, nunca subir.
        if v.kind == "word":
            target = v.num if lvl is None else min(v.num, {0: 2, 1: 3}[lvl])
        elif v.numeric and v.kind not in ("float", "bool") and 0 <= v.num <= 10:
            target = v.num if lvl is None else min(v.num, lvl)
        else:
            continue
        add(key, v.make(target), label_for(name), "Sin cambios" if target == v.num else v.text(target))
    return files, settings


QUALITY_WORDS = {"bateria": "summary.auto.qualityMin", "rendimiento": "summary.auto.qualityMin",
                 "equilibrado": "summary.auto.qualityLowMed", "calidad": "summary.auto.qualityOriginal"}
NON_QUALITY = {"Resolución", "Límite de FPS", "VSync", "Modo de bajo consumo"}


def summarize(settings: dict, preset: str, changed=None) -> dict:
    """Resumen, resolución y FPS a partir de lo que el perfil toca de verdad.
    changed: etiquetas cuyo valor difiere del original (None = todas)."""
    parts = []
    quality = [k for k in settings if k not in NON_QUALITY and not EFFECT.search(k)]
    if quality and (changed is None or preset == "calidad" or any(k in changed for k in quality)):
        parts.append(tr(QUALITY_WORDS[preset]))
    res = settings.get("Resolución")
    if res:
        parts.append(res.replace("×", "x").split("x")[-1] + "p")
    fps_m = re.match(r"(\d+)", str(settings.get("Límite de FPS") or ""))
    fps = fps_m.group(1) if fps_m else None
    if settings.get("Modo de bajo consumo") == "Sí":
        parts.append(tr("summary.auto.lowPower"))
    if settings.get("VSync") == "No":
        parts.append(tr("summary.auto.noVsync"))
    text = ", ".join(parts[:-1]) + (tr("summary.auto.and") if len(parts) > 1 else "") + parts[-1] if parts \
        else tr("summary.auto.gameSettings")
    return {"summary": tr("summary.auto", text=text),
            "resolution": res.replace("×", "x") if res else None,
            "target_fps": int(fps) if fps else None}
