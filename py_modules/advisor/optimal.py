"""The "Optimal" column: what each graphics setting should be for a goal on a handheld.

Two pieces, both pure (no files, no game):
- Scales: which values a setting takes and in which order (lowest first). Never guessed from a bare number:
  they come from the engine (Unreal's sg.* 0-4), words (Low/Medium/High), on/off toggles, a checked profile's
  option lists, or snapshots of the game's own presets (the game writes its Low and its High; comparing them gives
  each setting's order and ends).
- Cost by type of setting (the name says the type) and the position on the scale each goal gets.
A setting without a known scale or type is "unknown": listed, never written.
"""
import re

LEVEL_WORDS = [("off", "none", "disabled"), ("verylow", "lowest"), ("low",), ("medium", "med", "normal", "moderate"),
               ("high",), ("veryhigh",), ("ultra",), ("epic", "max", "maximum", "extreme"), ("cinematic",)]
WORD_RANK = {w: i for i, ws in enumerate(LEVEL_WORDS) for w in ws}
UPSCALER_MODES = ["ultraperformance", "performance", "balanced", "quality", "ultraquality", "nativeaa"]

GOALS = ("bateria", "equilibrado", "calidad")
GOAL_OF_PRESET = {"bateria": "bateria", "rendimiento": "bateria", "equilibrado": "equilibrado", "calidad": "calidad"}

# Type of setting → (name pattern, position per goal: battery, balanced, quality). Most expensive first: the order
# is also the order in which learning from sessions lowers settings.
#   lowest / low / medium / high: positions on the learned scale; off: the toggle off or the scale's first value;
#   on_min: the cheapest value that isn't off.
CATEGORIES = [
    ("raytracing", r"ray_?trac|rtx|path_?trac|lumen|hwrt", ("off", "off", "off")),
    ("shadows", r"shadow", ("lowest", "low", "medium")),
    ("lighting", r"globa_?l?_?illum|^gi$|gi_?quality|volumetric|fog|cloud|light_?shaft|god_?ray|^lighting",
     ("lowest", "low", "medium")),
    ("reflections", r"reflect|ssr", ("lowest", "low", "medium")),
    ("ambient_occlusion", r"ambient_?occl|^ao$|ssao|hbao|^ao_?|(^|_)ao(_|$)|occlusion", ("on_min", "on_min", "medium")),
    ("detail", r"view_?dist|draw_?dist|distance|lod|parallax|level_?of_?detail|foliage|vegetation|grass|crowd|traffic|"
               r"density|terrain|landscape|object_?detail|geometry|mesh|tessell|hair|vehicle", ("lowest", "low", "medium")),
    ("post", r"post_?proc|post_?fx|particle|effect|shading|shader|bloom|water|physics", ("low", "medium", "medium")),
    ("filtering", r"aniso|texture_?filter|filtering", ("highest", "highest", "highest")),
    ("textures", r"texture|mip", ("high", "high", "high")),
    ("camera", r"motion_?blur|depth_?of_?field|^dof|chromatic|film_?grain|^grain|lens_?flare|vignette|blur",
     ("off", "off", "off")),
    ("vsync", r"v_?sync|vertical_?sync", ("off", "off", "off")),
]
_CAT_RE = [(n, re.compile(p, re.I), pos) for n, p, pos in CATEGORIES]
COST_ORDER = [n for n, _, _ in CATEGORIES]


# Names that look like graphics but aren't, or that cost less when on (variable rate shading, shader caches)
NOT_GRAPHICS = re.compile(r"sound|audio|haptic|vibrat|rumble|camera_?(distance|shake|height)|subtitle|variable_?rate|"
                          r"^vrs|cache|precompil|shake", re.I)
# "RT" as its own word: RTReflections, bRTShadows, rt_ao; not ShortShadows
RT_WORD = re.compile(r"(^|[_a-z])RT(?=[A-Z_]|$)|(^|_)rt_")


# Names whose "on" or high value is the cheap one (r_cheap_water, HalfResolutionReflections, DisableMotionBlur)
_REVERSED = re.compile(r"^(b?disabled?|half|quarter|cheap|skip|simpl|reduc|lowres|downsampl|fallback)")


def is_reversed(name: str) -> bool:
    """The name says that turning it on lowers the quality: what its value means can't be read from the value alone."""
    words = [w.lower() for w in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+", name)]
    return any(_REVERSED.match(w) or w in ("no", "fast") or (w == "low" and nxt in ("res", "resolution", "quality"))
               for w, nxt in zip(words, words[1:] + [""]))


def category(name: str) -> str | None:
    """Type of a setting from its name (or the game's words for it). A name matching several types takes the most
    expensive one ("RTReflections" is ray tracing, "ShadowResolution" is shadows)."""
    flat = re.sub(r"[\s.\-]", "_", name.replace("sg.", ""))
    if NOT_GRAPHICS.search(flat):
        return None
    if RT_WORD.search(flat):
        return "raytracing"
    for n, rx, _ in _CAT_RE:
        if rx.search(flat):
            return n
    return None


def _norm(v) -> str:
    return str(v).strip().strip('"')


def _num(v):
    s = _norm(v).lower()
    if s.startswith("dword:"):
        try:
            return int(s[6:], 16)
        except ValueError:
            return None
    if s in ("true", "on", "yes", "enabled"):
        return 1
    if s in ("false", "off", "no", "disabled"):
        return 0
    try:
        f = float(s)
        return int(f) if f == int(f) else f
    except (ValueError, OverflowError):  # (nan; inf, or too big for a number: 1e999)
        return None


_LEVEL = r"(?:very[\s_\-]?)?(?:low|high)|lowest|medium|normal|ultra|epic|off|none|disabled"


def split_level(v) -> tuple:
    """(before, level word, after): many games wrap the word (kSettingLevel_Low, TQ_HIGH, TextureQualityHigh, "Low
    Quality"). ("", value, "") when it isn't wrapped."""
    raw = _norm(v)
    m = re.fullmatch(rf"([A-Za-z]\w*?_)?({_LEVEL})([\s_]quality)?", raw, re.I) \
        or re.fullmatch(r"([A-Za-z]\w*?[a-z])((?:Very)?(?:Low|High)|Lowest|Medium|Normal|Ultra|Epic|Off|None|Disabled)()", raw)
    if not m or re.sub(r"[\s_\-]", "", raw.lower()) in WORD_RANK:  # "very_low" is a word, not "very_" + "low"
        return "", raw, ""
    if re.search(r"(ultra|extra|super|very|medium|low|high|epic|not?|semi|mid)_?$", m.group(1) or "", re.I):
        return "", raw, ""  # "UltraHigh", "MediumHigh": a level of the game's own, not a wrapped "High"
    return m.group(1) or "", m.group(2), m.group(3) or ""


def _word(v) -> str | None:
    s = re.sub(r"[\s_\-]", "", split_level(v)[1].lower())
    return s if s in WORD_RANK else None


# ------------------------------------------------------------ scales

def scale_from_presets(snapshots: dict) -> dict:
    """{key: scale} from the values the game itself wrote for its presets.
    snapshots: {preset word (Low, Medium, High…): {key: value}}. Needs at least two presets.
    A setting the presets don't move is not learned; one that goes up and down (a choice, not a scale) neither.
    The labels name the preset each value belongs to, so "high" means the game's own High."""
    levels = sorted((WORD_RANK[w], w, vals) for w0, vals in snapshots.items() if (w := _word(w0)) is not None)
    if len(levels) < 2:
        return {}
    keys = set.intersection(*(set(v) for _, _, v in levels))
    out = {}
    for k in keys:
        seq = [(_norm(v[k]), _num(v[k]), w) for _, w, v in levels]
        if any(n is None for _, n, _ in seq) or len({n for _, n, _ in seq}) < 2:
            continue
        nums = [n for _, n, _ in seq]
        up = all(a <= b for a, b in zip(nums, nums[1:]))
        down = all(a >= b for a, b in zip(nums, nums[1:]))
        if not (up or down):
            continue
        order, labels = [], {}
        for raw, _, w in seq:
            if raw not in order:
                order.append(raw)
            labels.setdefault(raw, w)
        # Only values the game itself wrote: steps in between are never assumed (0, 2, 4 may have no 1)
        out[k] = {"kind": "scale", "order": order, "labels": labels, "source": "presets", "inverted": down and not up}
    return out


def scale_from_value(key: str, value, engine: str | None = None) -> dict | None:
    """What the value alone says: Unreal's sg.* groups, on/off toggles, words. Bare numbers: nothing."""
    raw = _norm(value)
    if engine == "Unreal" and re.search(r"(^|/)sg\.\w+Quality$", key) and "Resolution" not in key:
        return {"kind": "scale", "order": ["0", "1", "2", "3", "4"], "source": "engine",
                "labels": {"0": "low", "1": "medium", "2": "high", "3": "epic", "4": "cinematic"}}
    low = raw.lower()
    if low in ("true", "false", "on", "off", "yes", "no", "enabled", "disabled") or isinstance(value, bool):
        return {"kind": "toggle", "source": "value"}
    if _word(raw) is not None:
        return {"kind": "words", "source": "value"}
    if re.sub(r"[\s_\-]", "", low) in UPSCALER_MODES:
        return {"kind": "upscaler", "source": "value"}
    return None


OFF_TEXTS = ("no", "off", "desactivado", "desactivada", "ninguno", "ninguna", "none", "disabled")
ON_TEXTS = ("sí", "si", "yes", "on", "activado", "activada", "enabled")


def _label_rank(lab) -> float | None:
    s = str(lab).strip().lower()
    if s in OFF_TEXTS:
        return 0
    if s in ON_TEXTS:
        return 0.5
    w = _word(s.replace("muy bajo", "verylow").replace("muy alto", "veryhigh").replace("bajo", "low")
              .replace("medio", "medium").replace("alto", "high"))
    return WORD_RANK[w] if w else None


def scale_from_options(options: dict) -> dict | None:
    """A checked profile's options for a setting: {value: label}. Ordered by what the labels say (Off before On,
    Low before High) when they all say it, else in the profile's order (lowest first)."""
    if not options or len(options) < 2:
        return None
    items = [(_norm(k), lab) for k, lab in options.items()]
    ranks = [_label_rank(lab) for _, lab in items]
    if all(r is not None for r in ranks) and len(set(ranks)) == len(ranks):
        items = [it for _, it in sorted(zip(ranks, items), key=lambda x: x[0])]
    order = [k for k, _ in items]
    labels = {}
    for k, lab in items:
        r = _label_rank(lab)
        if r == 0:
            labels[k] = "off"
        elif r is not None and r >= 1:
            labels[k] = LEVEL_WORDS[int(r)][0]
    return {"kind": "scale", "order": order, "labels": labels, "source": "profile", "texts": dict(options)}


def scale_from_list(values: list) -> dict:
    """The file itself lists the values a setting takes, lowest first (Cyberpunk 2077)."""
    sc = scale_from_options({_norm(v): v for v in values})
    sc.pop("texts")
    return {**sc, "cap": True}


# What each game's numbers mean: {appids: {setting: [(value, level word), lowest first]}}. Only values the game's own
# menu offers. GTA V: fivelaunch.help/reference/gta-settings, which matches 30 public settings files.
_UP = [("0", "normal"), ("1", "high"), ("2", "veryhigh"), ("3", "ultra")]
CATALOGUE = {
    (271590,): {  # GTA V Legacy; Enhanced is another version of the game, not checked
        "Tessellation": [("0", "off"), ("1", "normal"), ("2", "high"), ("3", "veryhigh")],
        "ShadowQuality": [("1", "normal"), ("2", "high"), ("3", "veryhigh")],
        "ReflectionQuality": _UP, "GrassQuality": _UP, "PostFX": _UP,
        "TextureQuality": _UP[:3], "ParticleQuality": _UP[:3], "WaterQuality": _UP[:3], "ShaderQuality": _UP[:3],
        "SSAO": [("0", "off"), ("1", "normal"), ("2", "high")],
        "AnisotropicFiltering": [("0", "off"), ("2", "2x"), ("4", "4x"), ("8", "8x"), ("16", "16x")],
    },
    # Counter-Strike 2 and Deadlock: their menus and preset files (video_defaults_0..3.txt), as SteamDB's
    # GameTracking-CS2 and GameTracking-Deadlock mirror them
    (730,): {
        "shaderquality": [("0", "low"), ("1", "high")],
        "r_texturefilteringquality": [("0", "off"), ("1", "low"), ("2", "2x"), ("3", "4x"), ("4", "8x"), ("5", "16x")],
        "videocfg_shadow_quality": [("0", "low"), ("1", "medium"), ("2", "high"), ("3", "veryhigh")],
        "videocfg_texture_detail": [("0", "low"), ("1", "medium"), ("2", "high")],
        "videocfg_particle_detail": [("0", "low"), ("1", "medium"), ("2", "high"), ("3", "veryhigh")],
        "videocfg_ao_detail": [("0", "off"), ("2", "medium"), ("3", "high")],
    },
    (1422450,): {
        "r_citadel_ssao_quality": [("0", "off"), ("1", "low"), ("2", "medium"), ("3", "high"), ("4", "ultra")],
        "r_citadel_shadow_quality": [("0", "low"), ("1", "medium"), ("2", "high"), ("3", "ultra")],
        "r_citadel_fog_quality": [("0", "low"), ("1", "high")],
        "r_texture_stream_mip_bias": [("2", "low"), ("1", "medium"), ("0", "high")],  # Texture Quality, backwards
        "r_citadel_shader_quality": [("0", "low"), ("1", "medium"), ("2", "high")],
    },
    # Warframe: wiki.warframe.com/w/Options. A value it doesn't list (Ludicrous shadows) is left alone
    (230410,): {
        "Graphics.GeometryDetail": [("GD_LOW", "low"), ("GD_MEDIUM", "medium"), ("GD_HIGH", "high"),
                                    ("GD_LUDICROUS", "ultra")],
        "Graphics.TextureQuality": [("TQ_LOW", "low"), ("TQ_MEDIUM", "medium"), ("TQ_HIGH", "high")],
        "Graphics.AnisotropicFiltering": [("ATF_NONE", "off"), ("ATF_2X", "2x"), ("ATF_4X", "4x"), ("ATF_8X", "8x")],
        "Graphics.ShadowQuality": [("SQ_LOW", "low"), ("SQ_MEDIUM", "medium"), ("SQ_HIGH", "high")],
        "Graphics.ParticleSysQuality": [("PQ_LOW", "low"), ("PQ_MEDIUM", "medium"), ("PQ_HIGH", "high")],
    },
    # Rust: corrosionhour.com/rust-settings-guide and pcoptimizedsettings.com agree on these
    (252490,): {
        "graphics.shadowcascades": [("0", "off"), ("1", "medium"), ("2", "high")],
        "water.quality": [("0", "low"), ("1", "medium"), ("2", "high")],
        "graphics.parallax": [("0", "off"), ("1", "low"), ("2", "high")],
    },
}


def scale_from_catalogue(appid: int, name: str, current) -> dict | None:
    steps = next((c.get(name) for ids, c in CATALOGUE.items() if appid in ids), None)
    if not steps or _norm(current) not in (order := [v for v, _ in steps]):
        return None  # a value the menu doesn't have was put there by hand: left alone
    return {"kind": "scale", "order": order, "labels": dict(steps), "source": "profile", "cap": True}


# ------------------------------------------------------------ positions

def _pick(scale: dict, pos: str):
    order = scale["order"]
    labels = scale.get("labels") or {}
    by_word = {w: v for v, w in labels.items()}
    n = len(order)
    if pos in ("lowest", "off"):
        return order[0]
    if pos == "highest":
        return order[-1]
    if pos == "on_min":
        texts = scale.get("texts") or {}
        if order[0] in labels or order[0] in texts:
            first_off = labels.get(order[0]) == "off" or str(texts.get(order[0], "")).strip().lower() in (
                "no", "off", "desactivado", "ninguno", "none", "disabled")
        else:
            first_off = _num(order[0]) == 0 and scale.get("source") != "presets"
        return order[1] if first_off and n > 1 else order[0]
    if n <= 2:
        return order[0] if pos in ("low", "medium") else order[-1]
    if pos == "low":  # the second step (Spider-Man: Bajo after Muy bajo; Unreal: Medium after Low)
        return order[1]
    if pos in by_word:  # the game's own Medium / High
        return by_word[pos]
    if n <= 2:
        return order[0] if pos in ("low", "medium") else order[-1]
    if pos == "low":
        return order[1]
    if pos == "medium":
        return order[(n - 1) // 2]
    if pos == "high":
        # Without the game's own "High": the step below the top (the top is usually an extreme level)
        return order[-2] if n >= 4 else order[-1]
    return None


def _word_value(current, rank: int) -> str:
    """A word level written like the game writes it (LOW, Low, low, kSettingLevel_Low)."""
    before, raw, after = split_level(current)
    return before + _styled(raw, rank) + after


def _styled(raw: str, rank: int) -> str:
    w = LEVEL_WORDS[rank][0]
    sep = " " if " " in raw else "_" if "_" in raw else ""
    pretty = {"verylow": f"Very{sep}Low", "veryhigh": f"Very{sep}High"}.get(w, w.capitalize())
    if sep and w in ("verylow", "veryhigh"):
        w = w[:4] + sep + w[4:]
    if raw.isupper():
        return w.upper()
    if raw[:1].isupper():
        return pretty
    return w


def optimal(key: str, name: str, scale: dict | None, current, goal: str):
    """(value, category) of the optimal setting, or (None, category) when it isn't known how to optimize it."""
    cat = category(name)
    goal = GOAL_OF_PRESET.get(goal, goal)
    if cat is None or scale is None or (scale.get("source") == "value" and is_reversed(name)):
        return None, cat
    pos = dict((n, p) for n, _, p in CATEGORIES)[cat][GOALS.index(goal)]
    kind = scale["kind"]
    if kind == "toggle":
        if pos == "off":
            n = 0
        elif pos in ("high", "highest", "medium", "on_min"):
            n = 1
        else:  # lowest/low on a toggle: off
            n = 0
        raw = _norm(current)
        if isinstance(current, bool):
            return bool(n), cat
        pairs = {"true": "false", "on": "off", "yes": "no", "enabled": "disabled"}
        lo = raw.lower()
        on = lo if lo in pairs else next((k for k, v in pairs.items() if v == lo), "true")
        v = on if n else pairs[on]
        v = v.upper() if raw.isupper() else v.capitalize() if raw[:1].isupper() else v
        return v, cat
    if kind == "words":
        if pos == "off":  # "Off" may not be one of the game's words: only when it already is
            return (current, cat) if WORD_RANK.get(_word(current) or "", -1) == 0 else (None, cat)
        cur = WORD_RANK.get(_word(current) or "")
        if pos == "highest":  # the top word isn't known: keep it
            return current, cat
        target = {"lowest": 2, "low": 2, "on_min": 2, "medium": 3, "high": 4}[pos]
        if cur == 0 and pos == "high":
            return current, cat  # off on purpose: not turned on
        if cur is not None and pos != "high":
            target = min(target, cur)  # a type that is lowered is never raised (Off stays Off)
        if cur == target:
            return current, cat  # same level, the game's own word (Normal stays Normal)
        return _word_value(current, target), cat
    if kind == "upscaler":
        mode = {"bateria": "performance", "equilibrado": "balanced", "calidad": "quality"}[goal]
        raw = _norm(current)
        return (mode.capitalize() if raw[:1].isupper() else mode), cat
    if kind == "scale":
        v, order, cur = _pick(scale, pos), scale["order"], _norm(scale.get("from", current))
        if scale.get("cap") and pos not in ("high", "highest") and cur in order and v in order \
                and order.index(v) > order.index(cur):
            return order[order.index(cur)], cat  # no session has shown there's room: a type that is lowered is never raised
        return v, cat
    return None, cat


def text(scale: dict | None, value) -> str:
    """How a value reads: the game's words when known, else the level word, else the raw value."""
    v = _norm(value)
    if scale:
        if v in (scale.get("texts") or {}):
            return str(scale["texts"][v])
        w = (scale.get("labels") or {}).get(v)
        if w:
            return {"off": "No", "low": "Bajo", "medium": "Medio", "high": "Alto", "epic": "Épico",
                    "cinematic": "Cinemático", "verylow": "Muy bajo", "veryhigh": "Muy alto",
                    "ultra": "Ultra", "normal": "Normal"}.get(w, w)
        if scale["kind"] == "toggle":
            return "Sí" if _num(v) else "No"
        if scale["kind"] == "words":
            return split_level(v)[1]
    return v


PRESET_NAMES = {"preset", "graphicspreset", "qualitypreset", "graphicsqualitypreset", "qualitylevel",
                "graphicsqualitylevel", "graphicsquality", "unitygraphicsquality", "overallquality", "videopreset",
                "overallqualitylevel", "overallpreset", "detailpreset", "graphicsdetail"}


def is_preset_key(name: str) -> bool:
    """The game's own preset setting (Low / Medium / High / Custom). Exact names only: ShadowQualityLevel or
    UpscalerQualityPreset are ordinary settings."""
    flat = re.sub(r"[\s_\-.]", "", name).lower()
    if flat.startswith("b"):
        flat = flat[1:] if flat[1:] in PRESET_NAMES else flat
    return flat in PRESET_NAMES or bool(re.fullmatch(r"overall\w*(option|quality|preset)", flat))


CUSTOM_WORDS = ("custom", "personalizado", "user", "userdefined")


def is_custom(v) -> bool:
    return re.sub(r"[\s_\-]", "", _norm(v).lower()) in CUSTOM_WORDS


def alike(a, b) -> bool:
    """One value, written either way: 2 and 2.0 (as main.py's _same_value)."""
    return _norm(a) == _norm(b) or _num(a) is not None and _num(a) == _num(b) and _word(a) is None


def rows(settings: list, scales: dict, current: dict, goal: str, skip=()) -> dict:
    """The table: settings = [(key, name)], current = {key: value}.
    → {"rows": [{key, name, category, yours, optimal, ok, yours_text, optimal_text}], "unknown": [(key, name)]}
    Rows follow the cost order (most expensive first)."""
    out, unknown = [], []
    for key, name in settings:
        if key in skip or key not in current or current[key] is None:
            continue
        sc = scales.get(key)
        val, cat = optimal(key, name, sc, current[key], goal)
        if val is None:
            unknown.append((key, name))
            continue
        ok = _norm(val) == _norm(current[key]) or (_num(val) is not None and _num(val) == _num(current[key])
                                                   and _word(val) is None)
        out.append({"key": key, "name": name, "category": cat, "yours": current[key], "optimal": val, "ok": ok,
                    "yours_text": text(sc, current[key]), "optimal_text": text(sc, val)})
    out.sort(key=lambda r: COST_ORDER.index(r["category"]))
    return {"rows": out, "unknown": unknown}


RT_MASTER = re.compile(r"^(b?(enable|use)?)?(raytrac(ing|ed)|rtx|pathtracing)(enabled|on)?$", re.I)


def ray_tracing_off(names: list, current: dict) -> bool:
    """The game's main ray tracing setting is there and off: its other ray tracing settings do nothing."""
    on = [_num(current.get(k)) for k, n in names if RT_MASTER.match(re.sub(r"[\s_\-.]", "", n))]
    return bool(on) and all(v == 0 for v in on)


def why_untouched(name: str, value, rt_off: bool) -> dict:
    """Why a setting without a known optimal is left alone: {group, off}.
    inactive: needs ray tracing, which is off; taste: changes the look of the picture; unclear: the rest."""
    cat = category(name)
    # Lumen and path tracing don't depend on the ray tracing setting
    needs_rt = cat == "raytracing" and not re.search(r"lumen|path_?trac", name, re.I)
    if needs_rt and rt_off and not RT_MASTER.match(re.sub(r"[\s_\-.]", "", name)):
        return {"group": "inactive", "off": False}
    if cat == "camera" and not re.match(r"b?([Dd]isable|[Nn]o_?[A-Z])", name):
        return {"group": "taste", "off": _num(value) == 0}
    return {"group": "unclear", "off": False}


def least(scale: dict | None, value) -> bool:
    """Whether a value is known to be the lowest of its scale. shift() leaves as it is one it can't lower, also when it doesn't know what it is: that's no lowest."""
    if not scale or value is None:
        return False
    raw, kind = _norm(value), scale.get("kind")
    if kind == "scale":
        order = scale.get("order") or []
        return bool(order) and (raw == order[0] or raw not in order and _num(value) is not None and _num(value) == _num(order[0]))
    if kind == "toggle":
        return raw.lower() in ("false", "off", "no", "disabled", "0")
    if kind == "words":
        return WORD_RANK.get(_word(value) or "", 99) <= 2  # (Low, or what's under it: only Low, Medium and High are sure to exist)
    return False


def shift(scale: dict | None, value, steps: int):
    """value moved steps along its scale (negative: cheaper), staying inside the values that are known; None when
    the scale can't say. Used by learning from sessions to lower or raise one setting a step."""
    if not scale or not steps:
        return value if scale else None
    kind = scale.get("kind")
    if kind == "scale":
        order = scale["order"]
        raw = _norm(value)
        i = order.index(raw) if raw in order else next(
            (j for j, o in enumerate(order) if _num(o) is not None and _num(o) == _num(value)), None)
        if i is None:
            return None
        j = max(0, min(len(order) - 1, i + steps))
        n = _num(value)
        out = order[j]
        if isinstance(value, (int, float)) and not isinstance(value, bool) and _num(out) is not None:
            out = int(_num(out)) if float(_num(out)).is_integer() else _num(out)
        return out if j != i else value
    if kind == "toggle":
        raw = _norm(value).lower()
        on = raw in ("true", "on", "yes", "enabled", "1") or value is True
        if (steps > 0) == on:
            return value
        if isinstance(value, bool):
            return not value
        pairs = {"true": "false", "on": "off", "yes": "no", "enabled": "disabled"}
        back = {v: k for k, v in pairs.items()}
        new = pairs.get(raw) or back.get(raw)
        if new is None:
            return None
        txt = _norm(value)
        return new.upper() if txt.isupper() else new.capitalize() if txt[:1].isupper() else new
    if kind == "words":
        cur = WORD_RANK.get(_word(value) or "")
        if cur is None:
            return None
        # Only Low, Medium and High are sure to exist among a game's words
        new = max(2, min(4, cur + steps)) if 2 <= cur <= 4 else cur
        return value if new == cur else _word_value(value, new)
    return None
