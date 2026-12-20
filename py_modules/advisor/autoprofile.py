"""Automatic profile for any game whose settings file has been detected.

No manual per-game calibration: it only touches what can be inferred safely.
- Resolution, VSync and FPS limit (if the current value looks like a real FPS number).
- Effects that get turned off (blur, depth of field, film grain, chromatic aberration...).
- Qualities with text levels (Low/Medium/High/Ultra...) and small numeric ones (0..10):
  never raised above your original value, so a level that doesn't exist is never written.
- No upscalers, antialiasing, HDR, brightness, FOV or fullscreen.
Keys the game reverts while playing are dropped automatically ("skip" list).
"""
import re

from . import device, discovery, optimal
from .i18n import tr

PRESET_LEVEL = {"bateria": 0, "rendimiento": 0, "equilibrado": 1, "calidad": None}
PRESET_RES = {}  # from the device: low resolution for bateria/rendimiento, native for equilibrado/calidad
PRESET_FPS = {"bateria": 40, "rendimiento": 0, "equilibrado": 60, "calidad": 45}
PRESET_SUMMARY = {}
_SUMMARY_ES = {
    "bateria": "Perfil automático: calidades al mínimo, {low}p y 40 FPS.",
    "rendimiento": "Perfil automático: calidades al mínimo y {low}p para sacar el máximo de FPS.",
    "equilibrado": "Perfil automático: calidades bajas-medias, {high}p y 60 FPS.",
    "calidad": "Perfil automático: tus calidades originales a {high}p y 45 FPS.",
}


def configure(dev: dict | None = None):
    """Fill PRESET_RES / PRESET_SUMMARY from the device (in place)."""
    dev = dev or device.detect()
    low, native = tuple(dev["res_low"]), tuple(dev["res_native"])
    for k in PRESET_LEVEL:
        PRESET_RES[k] = low if k in ("bateria", "rendimiento") else native
        PRESET_SUMMARY[k] = _SUMMARY_ES[k].format(low=low[1], high=native[1])


configure()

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

SCALE_KEY = re.compile(r"renderscal|resolutionscal|screenpercent", re.I)
UPSCALER_KEY = re.compile(r"upscal|fsr|dlss|xess", re.I)
UPSCALER_MAIN = re.compile(r"^(b?(enable|use))?(upscal(e|er|ing)|resolutionscaling)(type|method|mode|technique)?$", re.I)


def renders_below_screen(fmt: str, values: dict) -> bool:
    """The game already draws fewer pixels than its resolution (render scale under 100 %, or an upscaler on)."""
    found = False
    for key, raw in values.items():
        flat = re.sub(r"[\s_\-.]", "", _base_name(fmt, key))
        if raw is None or "sharp" in flat.lower() or not (SCALE_KEY.search(flat) or UPSCALER_KEY.search(flat)):
            continue
        n = optimal._num(raw)
        if n is None:
            off = optimal._norm(raw).lower() in ("", "none", "native", "nativeaa", "disabled")
        elif SCALE_KEY.search(flat):
            off = not (0.2 < n < 1 or 20 <= n < 100)  # 1 and 100 are full size; a bare 2 or 3 is a menu index
        elif optimal._norm(raw).lower() in ("true", "on", "yes", "enabled"):
            off = False
        else:
            off = True  # a bare number doesn't say which mode it is
        if off and UPSCALER_MAIN.match(flat) and (n is None or n == 0):
            return False  # the upscaler itself is off: its modes don't count
        found = found or not off
    return found


# Ladder of text levels: index → variants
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


# Names that don't read well word by word: (pattern on the letters only, label)
_RT = "con trazado de rayos"
PHRASES_ES = [(re.compile(rx, re.I), lab) for rx, lab in [
    (r"^(shadowmesh)(quality)?$", "Detalle de las sombras"),
    (r"^(localshadows?)(quality)?$", "Sombras de luces cercanas"),
    (r"^(cascadedshadowsrange)(quality)?$", "Alcance de las sombras del sol"),
    (r"^(cascadedshadowsresolution)(quality)?$", "Resolución de las sombras del sol"),
    (r"^(distantshadowsresolution)(quality)?$", "Resolución de las sombras lejanas"),
    (r"^(volumetricfogresolution)(quality)?$", "Niebla volumétrica"),
    (r"^(screenspacereflections?)(quality)?$", "Reflejos en pantalla"),
    (r"^(ambientocclusion|ssao)(quality)?$", "Oclusión ambiental"),
    (r"^(global?illuminationrange)(quality)?$", "Alcance de la iluminación global"),
    (r"^(lodpreset)(quality)?$", "Nivel de detalle"),
    (r"^(crowddensity)(quality)?$", "Cantidad de gente"),
    (r"^(anisotropy|anisotropicfiltering)(quality)?$", "Filtrado anisotrópico"),
    (r"^(dof|depthoffield)(quality)?$", "Profundidad de campo"),
    (r"^(lensflares?)(quality)?$", "Destellos de lente"),
    (r"^(postfx)(quality)?$", "Efectos de posprocesado"),
    (r"^(raytracing)(quality)?$", "Trazado de rayos"),
    (r"^(raytracedsunshadows)(quality)?$", "Sombras del sol con trazado de rayos"),
    (r"^(raytracedlocalshadows)(quality)?$", "Sombras de luces cercanas con trazado de rayos"),
    (r"^(raytracedlighting)(quality)?$", "Iluminación con trazado de rayos"),
    (r"^(raytracedpathtracing)(quality)?$", "Trazado de caminos"),
    (r"^(raytracedpathtracingforphotomode)(quality)?$", "Trazado de caminos en el modo foto"),
    (r"^(b?(enable|use)?)?raytrac(ing|ed)(enabled|on)?$", "Trazado de rayos"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)shadows?(quality)?$", f"Sombras {_RT}"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)reflections?(quality)?$", f"Reflejos {_RT}"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)(foliage|vegetation)(quality)?$", f"Vegetación {_RT}"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)particles?(quality)?$", f"Partículas {_RT}"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)(ao|ambientocclusion)(quality)?$", f"Oclusión ambiental {_RT}"),
    (r"^(b?(enable|use)?)?(raytrac(ed|ing)|rt)(gi|globalillumination)(quality)?$", f"Iluminación global {_RT}"),
    (r"^(gtao|ssao|hbao|ambientocclusion)(quality)?$", "Oclusión ambiental"),
    (r"^texturefilter(ing)?(quality)?$", "Filtrado de texturas"),
    (r"^disabletrilinear(filtering)?$", "Desactivar filtrado trilineal"),
    (r"^fullres(olution)?reflections?$", "Reflejos a resolución completa"),
    (r"^(view|draw)distance(quality)?$", "Distancia de visión"),
    (r"^watersim(ulation)?(quality)?$", "Simulación de agua"),
    (r"^clutter(quality)?$", "Objetos decorativos"),
    (r"^fur(display)?(quality)?$", "Pelaje"),
    (r"^(farshadow)(quality)?$", "Sombras lejanas"),
    (r"^(shadowsoftshadows)(quality)?$", "Sombras suaves"),
    (r"^(shadowgrassshadows)(quality)?$", "Sombras de la hierba"),
    (r"^(terrainshadow)(quality)?$", "Sombras del terreno"),
    (r"^(ambientlighting)(quality)?$", "Iluminación ambiental"),
    (r"^(particlelighting)(quality)?$", "Iluminación de partículas"),
    (r"^(waterlighting)(quality)?$", "Iluminación del agua"),
    (r"^(waterreflections?)(quality)?$", "Reflejos en el agua"),
    (r"^(waterrefractions?)(quality)?$", "Refracción del agua"),
    (r"^(mirror)(quality)?$", "Espejos"),
    (r"^(decals?)(quality)?$", "Marcas en superficies"),
    (r"^(trees?)(quality)?$", "Árboles"),
    (r"^(deepsurface)(quality)?$", "Relieve de nieve y barro"),
    (r"^(pom|parallax(occlusionmapping)?)(quality)?$", "Relieve de superficies"),
    (r"^(volumetrics)(quality)?$", "Efectos volumétricos"),
    (r"^(volumetricslighting)(quality)?$", "Iluminación volumétrica"),
    (r"^(volumetricsraymarch)(quality)?$", "Trazado volumétrico"),
    (r"^(volumetricfog)(quality)?$", "Niebla volumétrica"),
    (r"^(volumetricclouds?)(quality)?$", "Nubes volumétricas"),
    (r"^(geocomplexity|geometrycomplexity)$", "Complejidad geométrica"),
]]


def phrase_for(name: str) -> str:
    """label_for, with whole phrases where word by word reads badly. Only to show: label_for's names also decide how
    values are written out and which keys share a row."""
    letters = re.sub(r"[\s_\-.]", "", name.replace("sg.", ""))
    return next((lab for rx, lab in PHRASES_ES if rx.match(letters)), None) or label_for(name)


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


# ------------------------------------------------------------ typed values

class Val:
    """A file value with its wrapping, so it can be written back the same way."""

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
        elif (lvl := re.sub(r"[\s_\-]", "", (word := optimal.split_level(s))[1].lower())) in WORD_LEVEL:
            before, s, after = word
            self.kind, self.num, self.case = "word", WORD_LEVEL[lvl], s
            self.wrap = self.wrap.format(before + "{}" + after)

    @property
    def numeric(self):
        return self.kind in ("int", "dword", "bool") or (self.kind == "float" and self.num == int(self.num))

    def make(self, n):
        """Same type and format, with the number n."""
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
            return optimal.split_level(self.make(n))[1]
        if self.kind in ("bool", "boolw", "onoff"):
            return "Sí" if n else "No"
        # The game's own scale, unknown: we only know 0 is the lowest
        return "Mínimo" if int(n) == 0 else str(int(n))


# ------------------------------------------------------------ generator

def build(spec: dict, baseline: dict, preset: str, seen: dict | None = None, scales: dict | None = None) -> tuple:
    """(files, settings) of the automatic profile. baseline: {key: original value}.
    seen: {key: [values seen while playing]}.
    scales: {key: scale} learned from the game's own presets or a checked profile (advisor/optimal.py): those
    settings get the optimal value for the goal by type of setting, numbers included."""
    fmt, f = spec["format"], spec["file"]
    skip = set(spec.get("skip", []))
    files, settings = [], {}
    w, h = PRESET_RES[preset]
    if renders_below_screen(fmt, baseline):  # lowering the resolution as well would shrink the image twice
        w, h = PRESET_RES["calidad"]
    fps = PRESET_FPS[preset]
    lvl = PRESET_LEVEL[preset]

    def add(key, val, label, text):
        files.append({"file": f, "format": fmt, "key": key, "value": val, "label": label, "setting": label})
        settings[label] = text

    unity = spec.get("engine") == "Unity" or any("Screenmanager" in k for k in baseline)
    # Unity in game mode (gamescope) always goes back to the display resolution, even with
    # "Use Native" off (tested with Moonlighter 2): left alone. Scaling is set in Steam.
    native = None
    res_ok = not unity and fmt != "vdf"  # Valve's width is "defaultres": changing the height alone would stretch it
    res_added = False
    for key in spec.get("keys", []):
        if key in skip or key not in baseline or baseline[key] is None:
            continue
        name = _base_name(fmt, key)
        flat = re.sub(r"[\s_\-.]", "", name)
        v = Val(baseline[key])
        if fmt == "options" and name == "QuickPresets":
            if baseline[key] != "Custom":  # its preset would be applied over the rest
                add(key, "Custom", "Preajuste de calidad", "Custom")
                files[-1]["editable"] = False
            continue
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
            continue  # in Unity 0 is the highest quality (mipmap level): better not to touch it
        if FPS.search(flat):
            # Each game accepts its own list of limits (40 often doesn't exist): recommended via Steam.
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
        if optimal.is_reversed(name) and (scales or {}).get(key, {}).get("source") not in ("presets", "profile"):
            continue  # "DisableMotionBlur", "CheapWater": off would raise the quality
        if VSYNC.search(flat):
            if v.kind in ("bool", "boolw", "onoff") or (v.numeric and v.num in (0, 1)):
                add(key, v.make(0), "VSync", "No")
            continue
        listed = (scales or {}).get(key, {}).get("cap")  # its values are known: Off / Low / High
        if EFFECT.search(flat) and not (listed and lvl is not None):
            if lvl is not None and (v.kind in ("bool", "boolw", "onoff") or (v.numeric and v.num in (0, 1))):
                add(key, v.make(0), phrase_for(name) if fmt == "options" or name == "DoF" else label_for(name), "No")
            continue
        if not discovery.is_gfx(name):
            continue
        if optimal.is_preset_key(name) and any(
                s.get("source") in ("presets", "profile") for s in (scales or {}).values()):
            # Fine-tuned settings need the game's preset on its own "Custom", or the game expands its preset over
            # them at launch. Written only if the game was seen using a Custom value.
            custom = next((c for c in (seen or {}).get(key, []) if optimal.is_custom(c)), None)
            if custom:
                add(key, f'"{custom}"' if v.wrap == '"{}"' else custom, label_for(name), custom)
            continue
        sc = (scales or {}).get(key)
        if sc and sc.get("source") in ("presets", "profile"):
            val, _ = optimal.optimal(key, name, sc, baseline[key], preset)
            if val is not None:
                n = Val(val).num
                if n is not None and v.numeric and Val(val).numeric:
                    out = v.make(n)
                else:  # the game's own spelling (True/False, words), with its quotes
                    out = f'"{val}"' if v.wrap == '"{}"' and not isinstance(val, bool) else val
                same = optimal._norm(val) == optimal._norm(baseline[key])
                add(key, out, phrase_for(name) if sc.get("cap") else label_for(name), "Sin cambios" if same else optimal.text(sc, val))
                if sc.get("cap"):  # all the values it takes are known: the editor offers those and no others
                    files[-1]["options"] = {o: optimal.text(sc, o) for o in sc["order"]}
            continue
        if v.kind in ("bool", "boolw") and optimal.category(name) == "raytracing":
            add(key, v.make(0), phrase_for(name), "No" if v.num else "Sin cambios")  # too heavy for a handheld
            continue
        # "calidad" preset: your original values. Others: lower to the profile's level, never raise.
        if v.kind == "word":
            label = phrase_for(name) if optimal.split_level(baseline[key])[0] else label_for(name)
            val, _ = optimal.optimal(key, name, {"kind": "words", "source": "value"}, baseline[key], preset)
            if val is not None:  # its type is known: the same level the "Optimal" table gives
                to = Val(val).num
                same = to == v.num  # the same level keeps the game's own word ("DISABLED" isn't rewritten as "OFF")
                add(key, baseline[key] if same else v.make(to), label, "Sin cambios" if same else v.text(to))
                continue
            target = v.num if lvl is None else min(v.num, {0: 2, 1: 3}[lvl])
        else:
            # A bare number: "1" is Low in one game and High in another, and the range seen while playing
            # doesn't say which end is the low one. Left alone until the scale is known (checked profile,
            # research with its options, or quick learn with the game's own presets).
            continue
        add(key, v.make(target), label, "Sin cambios" if target == v.num else v.text(target))
    return files, settings


QUALITY_WORDS = {"bateria": "summary.auto.qualityMin", "rendimiento": "summary.auto.qualityMin",
                 "equilibrado": "summary.auto.qualityLowMed", "calidad": "summary.auto.qualityOriginal"}
NON_QUALITY = {"Resolución", "Límite de FPS", "VSync", "Modo de bajo consumo"}


def summarize(settings: dict, preset: str, changed=None) -> dict:
    """Summary, resolution and FPS based on what the profile actually touches.
    changed: labels whose value differs from the original (None = all)."""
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
