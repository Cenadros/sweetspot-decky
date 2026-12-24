"""Generic per-engine profiles (no AI): standard scales documented by the engine.

Unreal Engine — GameUserSettings.ini
  [ScalabilityGroups] sg.<Group>Quality = 0 Low · 1 Medium · 2 High · 3 Epic · 4 Cinematic
  sg.ResolutionQuality = internal resolution percentage (10-100)
  ResolutionSizeX/Y, bUseVSync → in the *GameUserSettings section. FrameRateLimit is not written: each game
  offers its own list in the menu (Galactic Racer shows 45 as "Unlimited"), and SweetSpot caps FPS itself.
"""
import re

from . import device, i18n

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

# Profiles tuned on the ROG Ally X (Z1 Extreme, 1920x1080). Default level + exceptions.
# Resolution comes from the device: low (bateria, rendimiento) or native (equilibrado, calidad); see configure().
UE_PRESETS = {
    "bateria": {"level": 0, "over": {"TextureQuality": 1}, "rq": 100, "fps": 40},
    "equilibrado": {"level": 1, "over": {"TextureQuality": 2}, "rq": 67, "fps": 60},
    "rendimiento": {"level": 0, "over": {"TextureQuality": 2, "ViewDistanceQuality": 1}, "rq": 100, "fps": 0},
    "calidad": {"level": 2, "over": {"ShadowQuality": 1, "GlobalIlluminationQuality": 1}, "rq": 100, "fps": 45},
}
LOW_RES_PRESETS = ("bateria", "rendimiento")
_res_vars = {}


def res_vars() -> dict:
    """{low}/{high} placeholders of the summary.unreal.* texts: heights of the device's resolutions (720/1080)."""
    return dict(_res_vars)


def configure(dev: dict | None = None):
    """Fill each preset's "res" and Spanish "summary" from the device (in place: other modules keep the dict)."""
    dev = dev or device.detect()
    low, native = tuple(dev["res_low"]), tuple(dev["res_native"])
    _res_vars.update(low=low[1], high=native[1])
    for k, cfg in UE_PRESETS.items():
        cfg["res"] = low if k in LOW_RES_PRESETS else native
        cfg["summary"] = i18n.ES[f"summary.unreal.{k}"].format(**_res_vars)


configure()


# Names the bundled profiles use for the groups (the game's English name or the Spanish label)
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
    """Unreal config taken from the bundled profile (its per-group levels, resolution and FPS target).
    None if the profile doesn't describe enough groups: the generic one is used instead."""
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


def fit_current(preset: str, cfg: dict, cur: dict, borderless: bool = False) -> dict:
    """cfg with the resolution that really costs less in the low resolution presets. cur: {key name: value} of the
    game's file. In a borderless window the game draws at the screen's resolution, so the internal percentage does the
    lowering; and what the player already draws below the preset is never raised."""
    if preset not in LOW_RES_PRESETS:
        return cfg
    low, native = cfg["res"], tuple(UE_PRESETS["calidad"]["res"])
    if borderless:
        cfg = {**cfg, "rq": round(cfg["rq"] * low[1] / native[1])}

    def num(name):
        try:
            return float(str(cur.get(name)).strip())
        except ValueError:
            return None
    w, h, rq = num("ResolutionSizeX"), num("ResolutionSizeY"), num("sg.ResolutionQuality")
    rq = rq if rq and rq > 10 else 100.0  # 0 is Unreal's "not set"
    if borderless:
        return {**cfg, "rq": min(cfg["rq"], int(rq))}
    if w and h and h * rq < low[1] * cfg["rq"]:
        return {**cfg, "res": (int(w), int(h)), "rq": int(rq)}
    return cfg


def unreal_settings_section(keys: list) -> str:
    """Section where the game stores resolution/FPS (may be a game-specific subclass)."""
    for k in keys:
        sec, _, name = k.rpartition("/")
        if name in ("ResolutionSizeX", "FrameRateLimit", "bUseVSync"):
            return sec
    return "/Script/Engine.GameUserSettings"


def unreal_files(spec: dict, preset: str, cfg: dict | None = None, borderless: bool = False) -> list:
    """File changes (ini format) for an Unreal profile (generic or from the bundled profile), with readable labels.
    borderless: the game runs in a borderless window (FullscreenMode=1), where it renders at the desktop's
    resolution whatever ResolutionSizeX/Y say (Galactic Racer greys them out): resolution is not written."""
    cfg = cfg or UE_PRESETS[preset]
    f, keys = spec["file"], spec["keys"]
    sec = unreal_settings_section(keys)
    out = []

    def add(key, value, label, setting=None):
        e = {"file": f, "format": "ini", "key": key, "value": value, "label": label, "setting": setting or label}
        if label in UE_GROUP_LABEL.values():  # 0-4 → Bajo…Cinemático, not «Nivel 2»
            e["options"] = {str(i): t for i, t in UE_LEVEL.items()}
        out.append(e)

    for group, label in UE_GROUP_LABEL.items():
        lvl = cfg["over"].get(group, cfg["level"])
        add(f"ScalabilityGroups/sg.{group}", lvl, label)
    # If the game has its own upscaler (FSR/DLSS/XeSS), it decides the internal resolution
    # and overwrites sg.ResolutionQuality on exit: left alone to avoid false "reverted" reports.
    if not _own_upscaler(keys):
        add("ScalabilityGroups/sg.ResolutionQuality", cfg["rq"], "Resolución interna", "Resolución interna")
    w, h = cfg["res"]
    for k, v in (() if borderless else (("ResolutionSizeX", w), ("ResolutionSizeY", h),
                                         ("LastUserConfirmedResolutionSizeX", w), ("LastUserConfirmedResolutionSizeY", h))):
        add(f"{sec}/{k}", v, "Resolución", "Resolución")
    add(f"{sec}/bUseVSync", "False", "VSync", "VSync")
    out += _custom_preset_layer(spec, sec, cfg, add)
    return out


def _own_upscaler(keys) -> bool:
    """The game has its own upscaler setting (FSR, DLSS...): its mode sets the internal resolution."""
    return any(k.rpartition("/")[2] in ("FSRQualityMode", "DLSSSuperResolutionMode", "Current3PAAUMode")
               for k in keys)


def _custom_preset_layer(spec, sec, cfg, add) -> list:
    """Game-specific layer on top of Unreal (e.g. Star Wars Galactic Racer):
    OverallScalabilityOption=<Low|Medium|High|...> makes the game regenerate the sg.* values on startup.
    Per-group values require choosing "Custom" and filling CustomScalabilityGroupSettings[0..11]
    ([0] = internal resolution, [1..11] = groups in Unreal's standard order)."""
    keys = set(spec["keys"])
    if f"{sec}/OverallScalabilityOption" in keys and f"{sec}/CustomScalabilityGroupSettings[11]" in keys:
        add(f"{sec}/OverallScalabilityOption", "Custom", "Preajuste de calidad del juego", "Preajuste de calidad")
        if not _own_upscaler(keys):  # with FSR/DLSS the menu greys it out: the upscaler's mode decides
            add(f"{sec}/CustomScalabilityGroupSettings[0]", cfg["rq"], "Resolución interna", "Resolución interna")
        for i, (group, label) in enumerate(UE_GROUP_LABEL.items(), start=1):
            add(f"{sec}/CustomScalabilityGroupSettings[{i}]", cfg["over"].get(group, cfg["level"]), label)
    if f"{sec}/ResolutionScaling" in keys and not _own_upscaler(keys):
        add(f"{sec}/ResolutionScaling", f"{cfg['rq']:.6f}", "Resolución interna", "Resolución interna")
    if f"{sec}/bIsVSyncEnabled" in keys:
        add(f"{sec}/bIsVSyncEnabled", "False", "VSync", "VSync")
    return []


def unreal_display(preset: str, cfg: dict | None = None, keys=(), borderless: bool = False) -> dict:
    cfg = cfg or UE_PRESETS[preset]
    d = {label: UE_LEVEL[cfg["over"].get(g, cfg["level"])] for g, label in UE_GROUP_LABEL.items()}
    if not _own_upscaler(keys):
        d["Resolución interna"] = f"{cfg['rq']} %"
    if not borderless:
        d["Resolución"] = "{}×{}".format(*cfg["res"])
    d["VSync"] = "Desactivado"
    return d


# The folder Unreal keeps its settings in, by platform: right under Saved/Config, and no other name
_PLACE = re.compile(r"/Saved/Config/(Windows(?:NoEditor|Client)?|WinGDK|Linux(?:NoEditor|Client)?)/GameUserSettings\.ini$")
# Its settings' class: one in code, /Script/Game.Class, or a blueprint, /Game/Path/BP.BP_C
_CLASS = re.compile(r"/Script/.+|/.+\..+_C")
_OF_CLASS = re.compile(r"(?:LastUserConfirmed)?ResolutionSize[XY]|(?:LastConfirmed|Preferred)?FullscreenMode|DesiredScreen(?:Width|Height)|FrameRateLimit|bUseVSync")


def unreal_place(file) -> bool:
    """A file with Unreal's name, in its place. It isn't enough to say it's Unreal's: see unreal_inside."""
    return isinstance(file, str) and bool(_PLACE.search(file))


def unreal_inside(text: str) -> bool:
    """A setting of Unreal's, inside one of its sections, told line by line as the file is read and written (main.py, _get_ini and _set_ini). After a line that opens like a section and
    doesn't close like one, whose the settings are isn't known."""
    cur = ""
    for line in text.removeprefix("\ufeff").splitlines():
        st = line.strip()
        if st.startswith("["):
            cur = st[1:-1] if st.endswith("]") else ""
            continue
        name, eq, _ = st.partition("=")
        name = name.rstrip()
        if eq and (cur == "ScalabilityGroups" and re.fullmatch(r"sg\.\w+Quality", name) or _CLASS.fullmatch(cur) and _OF_CLASS.fullmatch(name)):
            return True
    return False


def is_unreal(spec) -> bool:
    """By what's said of it, and by its name. "unreal": False, that its file was looked at and it isn't (main.py, _truly_unreal)."""
    return bool(spec) and spec.get("format") == "ini" and spec.get("unreal") is not False and (
        spec.get("engine") == "Unreal Engine" or unreal_place(spec.get("file")) and "/Saved/Config/Windows" in spec["file"])
