"""Perfiles genéricos por motor (sin IA): escalas estándar documentadas por el motor.

Unreal Engine — GameUserSettings.ini
  [ScalabilityGroups] sg.<Grupo>Quality = 0 Bajo · 1 Medio · 2 Alto · 3 Épico · 4 Cinemático
  sg.ResolutionQuality = porcentaje de resolución interna (10-100)
  ResolutionSizeX/Y, FrameRateLimit (0 = sin límite), bUseVSync → en la sección *GameUserSettings
"""
import re

UE_LEVEL = {0: "Bajo", 1: "Medio", 2: "Alto", 3: "Épico", 4: "Cinemático"}
UE_GROUP_LABEL = {
    "ViewDistanceQuality": "Distancia de visión",
    "AntiAliasingQuality": "Suavizado de bordes",
    "ShadowQuality": "Sombras",
    "GlobalIlluminationQuality": "Iluminación global",
    "ReflectionQuality": "Reflejos",
    "PostProcessQuality": "Posprocesado",
    "TextureQuality": "Texturas",
    "EffectsQuality": "Efectos",
    "FoliageQuality": "Vegetación",
    "ShadingQuality": "Sombreado",
    "LandscapeQuality": "Terreno",
}

# Perfiles para la ROG Ally X (Z1 Extreme, 1920x1080). Nivel por defecto + excepciones.
UE_PRESETS = {
    "bateria": {"level": 0, "over": {"TextureQuality": 1}, "res": (1280, 720), "rq": 100, "fps": 40,
                "summary": "Unreal: todo en Bajo (texturas Medio), 720p y 40 FPS para alargar la batería."},
    "equilibrado": {"level": 1, "over": {"TextureQuality": 2}, "res": (1920, 1080), "rq": 67, "fps": 60,
                    "summary": "Unreal: calidad Media, texturas Alto, 1080p con resolución interna al 67 % y 60 FPS."},
    "rendimiento": {"level": 0, "over": {"TextureQuality": 2, "ViewDistanceQuality": 1}, "res": (1280, 720), "rq": 100,
                    "fps": 0, "summary": "Unreal: Bajo (texturas Alto), 720p y sin límite de FPS para máxima fluidez."},
    "calidad": {"level": 2, "over": {"ShadowQuality": 1, "GlobalIlluminationQuality": 1}, "res": (1920, 1080),
                "rq": 100, "fps": 45, "summary": "Unreal: calidad Alta (sombras e iluminación en Medio), 1080p y 45 FPS."},
}


# Nombres con que los perfiles incluidos describen los grupos (inglés del juego o etiqueta española)
_CURATED_GROUP = {
    "anti-aliasing quality": "AntiAliasingQuality", "foliage quality": "FoliageQuality",
    "global illumination quality": "GlobalIlluminationQuality", "landscape quality": "LandscapeQuality",
    "post process quality": "PostProcessQuality", "reflection quality": "ReflectionQuality",
    "shader quality": "ShadingQuality", "shading quality": "ShadingQuality", "shadow quality": "ShadowQuality",
    "visual effects quality": "EffectsQuality", "effects quality": "EffectsQuality",
    "texture quality": "TextureQuality", "view distance quality": "ViewDistanceQuality",
    **{lab.lower(): g for g, lab in UE_GROUP_LABEL.items()},
}
_LEVEL_WORD = {"bajo": 0, "low": 0, "medio": 1, "medium": 1, "alto": 2, "high": 2, "épico": 3, "epico": 3,
               "epic": 3, "ultra": 3, "cinemático": 4, "cinematic": 4}


def curated_cfg(preset: str, pr: dict):
    """Configuración Unreal sacada del perfil incluido (sus niveles por grupo, resolución y objetivo de FPS).
    None si el perfil no describe suficientes grupos: entonces se usa el genérico."""
    levels = {}
    for label, val in (pr.get("settings") or {}).items():
        g = _CURATED_GROUP.get(str(label).strip().lower())
        lv = _LEVEL_WORD.get(str(val).strip().lower())
        if g and lv is not None:
            levels[g] = lv
    if len(levels) < 6:
        return None
    base = max(set(levels.values()), key=list(levels.values()).count)
    gen = UE_PRESETS[preset]
    res = gen["res"]
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", str((pr.get("settings") or {}).get("Display Resolution")
                                                       or pr.get("resolution") or ""))
    if m:
        res = (int(m.group(1)), int(m.group(2)))
    return {"level": base, "over": {g: lv for g, lv in levels.items() if lv != base}, "res": res,
            "rq": gen["rq"], "fps": int(pr.get("target_fps") or gen["fps"]), "summary": pr.get("summary") or gen["summary"]}


def unreal_settings_section(keys: list) -> str:
    """Sección donde el juego guarda resolución/FPS (puede ser una subclase propia del juego)."""
    for k in keys:
        sec, _, name = k.rpartition("/")
        if name in ("ResolutionSizeX", "FrameRateLimit", "bUseVSync"):
            return sec
    return "/Script/Engine.GameUserSettings"


def unreal_files(spec: dict, preset: str, cfg: dict | None = None) -> list:
    """Cambios de archivo (formato ini) de un perfil Unreal (genérico o del perfil incluido), con etiquetas legibles."""
    cfg = cfg or UE_PRESETS[preset]
    f, keys = spec["file"], spec["keys"]
    sec = unreal_settings_section(keys)
    out = []

    def add(key, value, label, setting=None):
        e = {"file": f, "format": "ini", "key": key, "value": value, "label": label, "setting": setting or label}
        if label in UE_GROUP_LABEL.values():  # 0-4 → Bajo…Cinemático, no «Nivel 2»
            e["options"] = {str(i): t for i, t in UE_LEVEL.items()}
        out.append(e)

    for group, label in UE_GROUP_LABEL.items():
        lvl = cfg["over"].get(group, cfg["level"])
        add(f"ScalabilityGroups/sg.{group}", lvl, label)
    # Si el juego trae su propio escalador (FSR/DLSS/XeSS), él decide la resolución interna
    # y sobrescribe sg.ResolutionQuality al cerrar: no lo tocamos para no dar falsos «revertido».
    if not any(k.rpartition("/")[2] in ("FSRQualityMode", "DLSSSuperResolutionMode", "Current3PAAUMode")
               for k in keys):
        add("ScalabilityGroups/sg.ResolutionQuality", cfg["rq"], "Resolución interna", "Resolución interna")
    w, h = cfg["res"]
    for k, v in (("ResolutionSizeX", w), ("ResolutionSizeY", h),
                 ("LastUserConfirmedResolutionSizeX", w), ("LastUserConfirmedResolutionSizeY", h)):
        add(f"{sec}/{k}", v, "Resolución", "Resolución")
    add(f"{sec}/FrameRateLimit", f"{cfg['fps']:.6f}", "Límite de FPS", "Límite de FPS")
    add(f"{sec}/bUseVSync", "False", "VSync", "VSync")
    out += _custom_preset_layer(spec, sec, cfg, add)
    return out


def _custom_preset_layer(spec, sec, cfg, add) -> list:
    """Capa propia del juego encima de Unreal (p. ej. Star Wars Galactic Racer):
    OverallScalabilityOption=<Low|Medium|High|...> hace que el juego regenere los sg.* al arrancar.
    Para valores por grupo hay que elegir «Custom» y rellenar CustomScalabilityGroupSettings[0..11]
    ([0] = resolución interna, [1..11] = grupos en el orden estándar de Unreal)."""
    keys = set(spec["keys"])
    if f"{sec}/OverallScalabilityOption" in keys and f"{sec}/CustomScalabilityGroupSettings[11]" in keys:
        add(f"{sec}/OverallScalabilityOption", "Custom", "Preajuste de calidad del juego", "Preajuste de calidad")
        add(f"{sec}/CustomScalabilityGroupSettings[0]", cfg["rq"], "Resolución interna", "Resolución interna")
        for i, (group, label) in enumerate(UE_GROUP_LABEL.items(), start=1):
            add(f"{sec}/CustomScalabilityGroupSettings[{i}]", cfg["over"].get(group, cfg["level"]), label)
    if f"{sec}/ResolutionScaling" in keys:
        add(f"{sec}/ResolutionScaling", f"{cfg['rq']:.6f}", "Resolución interna", "Resolución interna")
    if f"{sec}/bIsVSyncEnabled" in keys:
        add(f"{sec}/bIsVSyncEnabled", "False", "VSync", "VSync")
    return []


def unreal_display(preset: str, cfg: dict | None = None) -> dict:
    cfg = cfg or UE_PRESETS[preset]
    d = {label: UE_LEVEL[cfg["over"].get(g, cfg["level"])] for g, label in UE_GROUP_LABEL.items()}
    d["Resolución interna"] = f"{cfg['rq']} %"
    d["Resolución"] = "{}×{}".format(*cfg["res"])
    d["Límite de FPS"] = str(cfg["fps"]) if cfg["fps"] else "Sin límite"
    d["VSync"] = "Desactivado"
    return d


def is_unreal(spec) -> bool:
    return bool(spec) and spec.get("format") == "ini" and (
        spec.get("engine") == "Unreal Engine" or re.search(r"/Saved/Config/Windows[^/]*/GameUserSettings\.ini$",
                                                           spec.get("file", "")))
