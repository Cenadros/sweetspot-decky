"""The "Optimal" column (advisor/optimal.py): scales learned from the game's own presets, the engine, words and
checked profiles, and the position each goal gets by type of setting. Plain script: python3 tests/test_optimal.py
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))

from advisor import discovery, optimal  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


# What Star Wars Galactic Racer wrote for its own presets (ROG Ally X, Dec 16)
GR = {
    "Low": {"sg.ShadowQuality": "0", "sg.TextureQuality": "0", "sg.ResolutionQuality": "50", "Bloom": "1"},
    "Medium": {"sg.ShadowQuality": "1", "sg.TextureQuality": "1", "sg.ResolutionQuality": "75", "Bloom": "1"},
    "High": {"sg.ShadowQuality": "2", "sg.TextureQuality": "2", "sg.ResolutionQuality": "100", "Bloom": "1"},
}


@test
def presets_give_order_and_ends():
    sc = optimal.scale_from_presets(GR)
    assert sc["sg.ShadowQuality"]["order"] == ["0", "1", "2"]
    assert sc["sg.ShadowQuality"]["labels"] == {"0": "low", "1": "medium", "2": "high"}
    assert "Bloom" not in sc  # the presets don't move it: nothing learned


@test
def inverted_scale_is_learned_not_guessed():
    """Some games store 0 as the best quality (Unity mipmap levels): the presets say so."""
    sc = optimal.scale_from_presets({"Low": {"Tex": "3"}, "High": {"Tex": "0"}})["Tex"]
    assert sc["inverted"] and sc["order"] == ["3", "0"]
    v, _ = optimal.optimal("Tex", "TextureQuality", sc, "3", "bateria")
    assert v == "0"  # textures stay at the game's High even on Battery


@test
def only_values_the_game_wrote():
    """0, 2, 4 may have no 1: nothing in between is assumed."""
    sc = optimal.scale_from_presets({"Low": {"F": "0"}, "Medium": {"F": "2"}, "High": {"F": "4"}})["F"]
    assert sc["order"] == ["0", "2", "4"]
    for g in optimal.GOALS:
        assert optimal.optimal("F", "FoliageLOD", sc, "4", g)[0] in sc["order"]


@test
def booleans_learned_from_presets_keep_their_words():
    sc = optimal.scale_from_presets({"Low": {"D": "False"}, "High": {"D": "True"}})["D"]
    assert sc["order"] == ["False", "True"]
    assert optimal.optimal("D", "DynamicShadows", sc, "True", "bateria")[0] == "False"


@test
def preset_key_is_not_a_row():
    r = optimal.rows([("P", "GraphicsPreset")], {}, {"P": "High"}, "bateria", skip={"P"})
    assert r == {"rows": [], "unknown": []}
    assert optimal.is_custom("Custom") and not optimal.is_custom("High")
    for n in ("OverallScalabilityOption", "GraphicsPreset", "Graphics Preset", "UnityGraphicsQuality", "QualityLevel"):
        assert optimal.is_preset_key(n), n
    for n in ("ShadowQualityLevel", "TextureQualityLevel", "DLSSQualityLevel", "UpscalerQualityPreset"):
        assert not optimal.is_preset_key(n), n


@test
def a_choice_is_not_a_scale():
    sc = optimal.scale_from_presets({"Low": {"AA": "2"}, "Medium": {"AA": "0"}, "High": {"AA": "1"}})
    assert "AA" not in sc


@test
def one_preset_is_not_enough():
    assert optimal.scale_from_presets({"Low": {"X": "0"}}) == {}


@test
def goals_by_type_of_setting():
    sc = optimal.scale_from_presets(GR)
    shadows = sc["sg.ShadowQuality"]
    assert optimal.optimal("s", "ShadowQuality", shadows, "1", "bateria")[0] == "0"
    assert optimal.optimal("s", "ShadowQuality", shadows, "1", "calidad")[0] == "1"
    tex = sc["sg.TextureQuality"]
    assert optimal.optimal("t", "TextureQuality", tex, "0", "bateria")[0] == "2"  # the game's own High


@test
def spider_man_checked_profile():
    """Options from a checked profile: 0 Muy bajo … 3 Alto, and AO Off / SSAO / HBAO+."""
    shadows = optimal.scale_from_options({"0": "Muy bajo", "1": "Bajo", "2": "Medio", "3": "Alto"})
    assert optimal.optimal("k", "ShadowQuality", shadows, "3", "bateria")[0] == "0"
    assert optimal.optimal("k", "ShadowQuality", shadows, "3", "equilibrado")[0] == "1"
    ao = optimal.scale_from_options({"0": "No", "1": "SSAO", "2": "HBAO+"})
    assert optimal.optimal("k", "AO", ao, "2", "bateria")[0] == "1"  # the cheapest that isn't off
    onoff = optimal.scale_from_options({"ON": "Activado", "OFF": "Desactivado"})  # Episode I Racer's order
    assert onoff["order"] == ["OFF", "ON"]
    assert optimal.optimal("k", "Reflections", onoff, "ON", "bateria")[0] == "OFF"
    ao3 = optimal.scale_from_options({"0": "Bajo", "1": "Medio", "2": "Alto"})
    assert optimal.optimal("k", "AO", ao3, "2", "bateria")[0] == "0"  # Bajo is a real value, not off
    tex = optimal.scale_from_options({"0": "Bajo", "1": "Medio", "2": "Alto", "3": "Muy alto"})
    assert optimal.optimal("k", "TextureQuality", tex, "3", "bateria")[0] == "2"
    assert optimal.text(tex, "2") == "Alto"


@test
def unreal_groups_from_the_engine():
    sc = optimal.scale_from_value("ScalabilityGroups/sg.ShadowQuality", "3", "Unreal")
    assert optimal.optimal("k", "sg.ShadowQuality", sc, "3", "equilibrado")[0] == "1"
    assert optimal.scale_from_value("ScalabilityGroups/sg.ResolutionQuality", "100", "Unreal") is None


@test
def bare_numbers_stay_unknown():
    assert optimal.scale_from_value("ShadowQuality", "2") is None
    r = optimal.rows([("ShadowQuality", "ShadowQuality")], {}, {"ShadowQuality": "2"}, "bateria")
    assert r["rows"] == [] and r["unknown"] == [("ShadowQuality", "ShadowQuality")]


@test
def a_number_that_isnt_finite_is_no_number():
    inf = float("inf")
    for v in ("inf", "-inf", "+Infinity", "INF", '"inf"', "nan", "-NaN", inf, -inf, float("nan"), "1e999", "-1e999", "1e309", "9" * 400):
        assert optimal._num(v) is None, v
    for v, n in (("0", 0), ("-0.0", 0), ("3", 3), (" 3 ", 3), ('"3"', 3), ("3.0", 3), ("0.5", 0.5), ("-1.25", -1.25), (".5", 0.5), ("1e3", 1000), ("1e-3", 0.001), ("1e308", int(1e308)), ("1e-999", 0),
                 ("4294967295", 4294967295), (7, 7), (0.75, 0.75), (2.0, 2), ("dword:00000002", 2), ("DWORD:ffffffff", 4294967295), ("dword:3f800000", 1065353216), ("dword:zz", None),
                 ("dword:inf", None), (True, 1), (False, 0), ("true", 1), ("Yes", 1), ("on", 1), ("Enabled", 1), ("False", 0), ("no", 0), ("OFF", 0), ("disabled", 0), ("", None), (None, None), ("High", None)):
        got = optimal._num(v)
        assert got == n and type(got) is type(n), (v, got)
    # and who asks goes on: it's a value nobody knows, equal only to itself
    from advisor import autoprofile, candidates, rendering
    assert candidates._same("1e999", "1e999") and not candidates._same("1e999", "inf") and not candidates._same("1e999", "3")
    for v in ("inf", "1e999"):  # as "nan" was already
        for key in ("Video/RenderScale", "Video/FSRMode"):
            assert autoprofile.renders_below_screen("ini", {key: v}) == autoprofile.renders_below_screen("ini", {key: "nan"})
        assert optimal.shift({"kind": "scale", "order": ["0", "1", "2"]}, v, 1) is None
        rows = [{"file": "a.ini", "key": k, "name": k, "value": v} for k in ("Video/ResolutionScale", "Video/FSRMode", "Video/FrameGeneration", "Video/ShadowQuality")]
        assert rendering.describe(rows) == rendering.describe([{**r, "value": "nan"} for r in rows])


@test
def toggles_and_words_keep_the_games_spelling():
    t = optimal.scale_from_value("MotionBlur", "True")
    assert optimal.optimal("k", "MotionBlur", t, "True", "calidad")[0] == "False"
    w = optimal.scale_from_value("ShadowQuality", "HIGH")
    assert optimal.optimal("k", "ShadowQuality", w, "HIGH", "bateria")[0] == "LOW"
    # "Off" may not exist among a game's words: not proposed
    assert optimal.optimal("k", "MotionBlur", optimal.scale_from_value("MotionBlur", "High"), "High",
                           "bateria")[0] is None
    # never raised, the game's own word kept, spaces kept
    assert optimal.optimal("k", "VolumetricFog", optimal.scale_from_value("k", "Off"), "Off", "bateria")[0] == "Off"
    assert optimal.optimal("k", "PostProcess", optimal.scale_from_value("k", "Normal"), "Normal", "calidad")[0] == "Normal"
    assert optimal.optimal("k", "ShadowQuality", optimal.scale_from_value("k", "Very High"), "Very High",
                           "bateria")[0] == "Low"
    assert optimal.optimal("k", "AnisotropicFiltering", optimal.scale_from_value("k", "High"), "High",
                           "bateria")[0] == "High"  # no crash on the top value
    t = optimal.scale_from_value("k", "True")
    assert optimal.optimal("k", "bAnisotropicFiltering", t, "True", "calidad")[0] == "True"


@test
def upscaler_mode_follows_the_goal():
    sc = optimal.scale_from_value("FSRQualityMode", "Quality")
    assert sc and sc["kind"] == "upscaler"


@test
def name_types():
    assert optimal.category("RTReflections") == "raytracing"
    assert optimal.category("ShadowResolution") == "shadows"
    assert optimal.category("sg.FoliageQuality") == "detail"
    assert optimal.category("CrowdDetail") == "detail"
    assert optimal.category("AO") == "ambient_occlusion"
    assert optimal.category("TextureFiltering") == "filtering"  # cheap: always the top value
    assert optimal.category("ShortShadows") == "shadows"
    assert optimal.category("bRTShadows") == "raytracing"
    assert optimal.category("LightingQuality") == "lighting"
    for n in ("SoundEffects", "HapticEffects", "CameraDistance", "VariableRateShading", "ShaderCache"):
        assert optimal.category(n) is None, n
    assert optimal.category("Quality1") is None


@test
def table_rows_in_cost_order():
    sc = optimal.scale_from_presets(GR)
    cur = {"sg.TextureQuality": "1", "sg.ShadowQuality": "2", "MotionBlur": "true"}
    sc["MotionBlur"] = optimal.scale_from_value("MotionBlur", "true")
    r = optimal.rows([("sg.TextureQuality", "TextureQuality"), ("sg.ShadowQuality", "ShadowQuality"),
                      ("MotionBlur", "MotionBlur")], sc, cur, "bateria")
    assert [x["category"] for x in r["rows"]] == ["shadows", "textures", "camera"]
    assert not any(x["ok"] for x in r["rows"])
    assert r["rows"][0]["optimal"] == "0" and r["rows"][0]["optimal_text"] == "Bajo"


@test
def on_screen_statistics_are_not_graphics():
    # Metro 2033 Redux's user.cfg: st_* draw the engine's statistics; the table used to recommend two of them "on"
    cfg = {"r_vsync": "on", "st_particles": "off", "st_physics": "off", "st_profiler": "off", "r_quality_level": "3"}
    assert discovery.gfx_keys("kv", cfg) == ["r_vsync", "r_quality_level"]
    for name in ("ParticleQuality", "physics_detail", "EffectsQuality", "r_particles", "ST_ShadowQuality"):
        assert discovery.is_gfx(name), name



@test
def why_a_setting_is_left_alone():
    names = [(n, n) for n in ("Raytracing", "RaytracedShadowsQuality")]
    off = optimal.ray_tracing_off(names, {"Raytracing": '"0"', "RaytracedShadowsQuality": '"2"'})
    assert off and not optimal.ray_tracing_off(names, {"Raytracing": '"1"'})
    assert not optimal.ray_tracing_off(names[1:], {"RaytracedShadowsQuality": "0"})  # no main setting: not known
    why = lambda n, v, o=True: optimal.why_untouched(n, v, o)
    assert why("RaytracedShadowsQuality", "2")["group"] == "inactive"
    assert why("RaytracedShadowsQuality", "2", False)["group"] == "unclear"
    assert why("Raytracing", "0")["group"] == "unclear"
    assert why("LumenQuality", "2")["group"] == "unclear"  # works without the ray tracing setting
    assert why("ChromaticAberration", '"0"') == {"group": "taste", "off": True}
    assert why("DisableMotionBlur", "0")["group"] == "unclear"  # 0 means it is on
    assert why("ViewDistance", "0") == {"group": "unclear", "off": False}


@test
def settings_that_cost_less_when_on():
    # Real names: Dota 2, Call of Duty, Deadlock, Apex
    for n in ("dota_cheap_water", "ReflectionProbeHalfResolution", "r_citadel_half_res_noisy_effects",
              "bDisableMotionBlur", "ssao_downsample", "LowResReflections", "SkipShadows", "bNoMotionBlur"):
        assert optimal.is_reversed(n), n
        sc = optimal.scale_from_value(n, "true")
        assert optimal.optimal("k", n, sc, "true", "bateria")[0] is None, n
    for n in ("MotionBlur", "ShadowQuality", "VolumetricFog", "FullResReflections", "FilmGrain", "Noise",
              "FlowShadows", "ReflectionQuality"):
        assert not optimal.is_reversed(n), n
    # learned from the game's own presets, the direction is known
    sc = {"kind": "scale", "order": ["1", "0"], "labels": {"1": "low", "0": "high"}, "source": "presets"}
    assert optimal.optimal("k", "HalfResReflections", sc, "0", "bateria")[0] == "1"


@test
def the_automatic_profile_never_turns_an_effect_back_on():
    from advisor import autoprofile
    base = {"S/DisableMotionBlur": "True", "S/MotionBlur": "True", "S/bDisableVSync": "True"}
    spec = {"format": "ini", "file": "f", "keys": list(base)}
    files, _ = autoprofile.build(spec, base, "bateria")
    assert {f["key"]: f["value"] for f in files} == {"S/MotionBlur": "False"}, files


@test
def resolution_is_lowered_once():
    from advisor import autoprofile
    low, full = autoprofile.PRESET_RES["bateria"], autoprofile.PRESET_RES["calidad"]

    def size(extra):
        base = {"D/ResolutionWidth": "1920", "D/ResolutionHeight": "1080", **extra}
        files, _ = autoprofile.build({"format": "ini", "file": "f", "keys": list(base)}, base, "bateria")
        return tuple(int(f["value"]) for f in files if f["label"] == "Resolución")
    assert size({}) == low
    assert size({"D/RenderScaling": "50"}) == full  # Rainbow Six Siege
    assert size({"D/RenderScaling": "100"}) == low and size({"D/RenderScale": "1.0"}) == low
    assert size({"D/upscale": "DLSS", "D/upscale_quality": "UltraQuality"}) == full  # Path of Exile 2
    assert size({"D/upscale": "None", "D/upscale_quality": "UltraQuality"}) == low  # its modes don't count
    assert size({"D/upscale_sharpness": "0.15"}) == low


@test
def unreal_battery_never_draws_more_pixels():
    from advisor import engines
    gen = engines.UE_PRESETS["bateria"]
    fit = lambda cur, b=False, p="bateria": engines.fit_current(p, engines.UE_PRESETS[p], cur, b)
    size = lambda w, h, q: {"ResolutionSizeX": w, "ResolutionSizeY": h, "sg.ResolutionQuality": q}
    c = fit(size("1600", "900", "65"))  # Dead by Daylight: 585 lines, the preset's 720 would cost more
    assert (c["res"], c["rq"]) == ((1600, 900), 65)
    assert fit(size("1920", "1080", "100.000000")) == gen and fit({}) == gen
    assert fit(size("1920", "1080", "0")) == gen  # 0: not set
    # A borderless window draws at the screen's resolution: the percentage does the lowering
    h = engines.UE_PRESETS["calidad"]["res"][1]
    assert abs(fit({}, True)["rq"] * h / 100 - gen["res"][1]) <= 10
    assert fit({"sg.ResolutionQuality": "50"}, True)["rq"] == 50
    for p in ("equilibrado", "calidad"):
        assert fit(size("1280", "720", "50"), p=p) == engines.UE_PRESETS[p]


@test
def words_the_game_wraps():
    w = lambda v, rank: optimal._word_value(v, rank)
    for raw, word, medium in (("kSettingLevel_Low", "low", "kSettingLevel_Medium"), ("TQ_HIGH", "high", "TQ_MEDIUM"),
                              ("TextureQualityHigh", "high", "TextureQualityMedium"), ("GD_VERY_HIGH", "veryhigh", "GD_MEDIUM"),
                              ("Low Quality", "low", "Medium Quality"), ("Very_Low", "verylow", "Medium"),
                              ("High", "high", "Medium")):
        assert optimal._word(raw) == word and w(raw, 3) == medium, (raw, optimal._word(raw), w(raw, 3))
    assert w("TextureQualityVeryHigh", 2) == "TextureQualityLow"
    for raw in ("UltraHigh", "ExtraHigh", "MediumHigh", "Ultra_High", "kSettingLevel_Custom", "Below", "Follow", "Glow", "UltraQuality", "MODE_BORDERLESS", "ATF_4X"):
        assert optimal._word(raw) is None, raw
    assert discovery.is_gfx("volumetricsQuality") and not discovery.is_gfx("MusicVolume")


@test
def red_dead_redemption_2():
    from advisor import autoprofile
    hi = "kSettingLevel_High"
    base = {"shadowQuality": hi, "textureQuality": "kSettingLevel_Ultra", "farShadowQuality": "kSettingLevel_Low",
            "ssao": "kSettingLevel_Off", "volumetricsQuality": hi, "waterQuality": "kSettingLevel_Custom"}
    files, shown = autoprofile.build({"format": "xml_elem", "file": "f", "keys": list(base)}, base, "bateria")
    got = {f["key"]: f["value"] for f in files}
    low = "kSettingLevel_Low"
    assert got == {"shadowQuality": low, "textureQuality": hi, "farShadowQuality": low, "ssao": "kSettingLevel_Off",
                   "volumetricsQuality": low}, got
    assert shown["Sombras"] == "Low" and shown["Sombras lejanas"] == "Sin cambios", shown


@test
def written_levels_of_wrapped_words():
    from advisor import autoprofile

    def write(name, value, preset="bateria"):
        files, _ = autoprofile.build({"format": "kv", "file": "f", "keys": [name]}, {name: value}, preset)
        return files[0]["value"] if files else None
    assert write("ShadowQuality", "TextureQualityVeryHigh") == "TextureQualityLow"
    assert write("ShadowQuality", "TQ_VERY_HIGH") == "TQ_LOW"
    assert write("ShadowQuality", "TQ_VERY_HIGH", "calidad") == "TQ_MEDIUM"
    assert write("ShadowQuality", "UltraHigh") is None
    assert write("TextureStreaming", "None") == "None" and write("TextureQuality", "Low") == "High"
    assert write("ShadowQuality", '"High"') == '"Low"'


VDF = '"video.cfg"\n{\n\t"setting.defaultres"\t\t"1280"\n\t"setting.defaultresheight"\t\t"720"\n' \
      '\t"setting.mat_vsync"\t\t"1"\n\t"setting.videocfg_shadow_quality"\t\t"3"\n\t"setting.r_ssao"\t\t"true"\n}\n'


@test
def valve_format():
    from advisor import autoprofile
    assert discovery.detect_format(Path("cs2_video.txt"), VDF) == "vdf"
    keys = discovery.parse_keys("vdf", VDF)
    assert keys["setting.videocfg_shadow_quality"] == "3" and "video.cfg" not in keys
    assert discovery.get_vdf(VDF, "setting.mat_vsync") == "1" and discovery.get_vdf(VDF, "mat_vsync") is None
    out = discovery.set_vdf(VDF, "setting.mat_vsync", '"0"')
    assert out == VDF.replace('vsync"\t\t"1"', 'vsync"\t\t"0"')  # nothing else moves
    files, _ = autoprofile.build({"format": "vdf", "file": "f", "keys": discovery.gfx_keys("vdf", keys)}, keys, "bateria")
    assert [f["key"] for f in files] == ["setting.mat_vsync"], files  # never half a resolution nor a bare number


CP77 = """{
    "version": 140,
    "data": [
        {
            "group_name": "/controls/graphic",
            "options": [{"name": "MotionBlur", "type": "bool", "value": true}]
        },
        {
            "group_name": "/graphics/presets",
            "options": [
                {
                    "name": "QuickPresets",
                    "type": "string_list",
                    "value": "High",
                    "index": 3
                },
                {
                    "name": "TextureQuality",
                    "value": "Low",
                    "index": 0,
                    "default_index": 2,
                    "values": [
                        "Low",
                        "Medium",
                        "High"
                    ]
                }
            ]
        },
        {
            "group_name": "/graphics/raytracing",
            "options": [{"name": "RayTracing", "type": "bool", "value": true, "default_value": false}]
        },
        {
            "group_name": "/graphics/advanced",
            "options": [
                {"name": "CascadedShadowsRange", "value": "High", "index": 2, "values": ["Low", "Medium", "High"]},
                {"name": "LocalShadowsQuality", "value": "Off", "index": 0, "values": ["Off", "Low", "Medium", "High"]},
                {"name": "ScreenSpaceReflectionsQuality", "value": "Insane", "index": 5,
                 "values": ["Off", "Low", "Medium", "High", "Ultra", "Insane"]},
                {"name": "Anisotropy", "type": "int_list", "value": 4, "index": 1, "values": [1, 4, 8, 16]},
                {"name": "MotionBlur", "value": "High", "index": 2, "values": ["Off", "Low", "High"]},
                {"name": "FOV", "value": 80.0500000007}
            ]
        }
    ]
}"""


@test
def cyberpunk_format():
    from advisor import autoprofile
    import json
    assert discovery.detect_format(Path("UserSettings.json"), CP77) == "options"
    assert discovery.detect_format(Path("x.json"), '{"data": [1], "shadowQuality": 2}') == "json"
    keys = discovery.parse_keys("options", CP77)
    assert "/controls/graphic|MotionBlur" not in keys
    scales = {k: optimal.scale_from_list(v) for k, v in discovery.option_lists(CP77).items()}
    spec = {"format": "options", "file": "f", "keys": list(keys)}

    def write(preset):
        files, _ = autoprofile.build(spec, keys, preset, None, scales)
        return {f["key"].partition("|")[2]: f["value"] for f in files}, files
    got, files = write("bateria")
    assert got == {"QuickPresets": "Custom", "TextureQuality": "High", "RayTracing": False, "Anisotropy": 16,
                   "CascadedShadowsRange": "Low", "LocalShadowsQuality": "Off", "MotionBlur": "Off",
                   "ScreenSpaceReflectionsQuality": "Off"}, got
    by = {f["key"].partition("|")[2]: f for f in files}
    assert list(by["LocalShadowsQuality"]["options"]) == ["Off", "Low", "Medium", "High"]
    assert by["QuickPresets"]["editable"] is False
    assert not discovery.settable(CP77, "/graphics/presets|QuickPresets")
    assert discovery.settable(CP77, "/graphics/raytracing|RayTracing")
    # after Battery left it on Low, Quality still aims at what the player had allowed
    sc = {**scales["/graphics/advanced|CascadedShadowsRange"], "from": "High"}
    assert optimal.optimal("k", "CascadedShadowsRange", sc, "Low", "calidad")[0] == "Medium"
    assert write("equilibrado")[0]["ScreenSpaceReflectionsQuality"] == "Low"
    assert write("calidad")[0]["LocalShadowsQuality"] == "Off"  # off stays off
    assert "MotionBlur" not in write("calidad")[0]
    text = CP77
    for f in files:
        text = discovery.set_option(text, f["key"], f["value"])
    new = discovery._options(text)
    for k, o in new.items():
        if "values" in o:
            assert o["values"][o["index"]] == o["value"], k
    assert new["/graphics/presets|QuickPresets"]["index"] == 0 and new["/graphics/presets|TextureQuality"]["default_index"] == 2
    assert json.loads(text)["data"][0] == json.loads(CP77)["data"][0] and "80.0500000007" in text
    assert len(text.splitlines()) == len(CP77.splitlines())
    assert discovery.get_option(text, "/graphics/raytracing|RayTracing") is False
    for k, v in (("/graphics/presets|TextureQuality", "Ultra"), ("/graphics/presets|Nope", 1)):
        try:
            discovery.set_option(CP77, k, v)
        except ValueError:
            continue
        raise AssertionError(k)


@test
def gta_v():
    text = '<Settings>\n  <configSource>SMC_AUTO</configSource>\n  <graphics>\n    <ShadowQuality value="3" />\n' \
           '    <TextureQuality value="0" />\n  </graphics>\n</Settings>'
    assert discovery.detect_format(Path("settings.xml"), text) == "xml_attr"
    assert discovery.detect_format(Path("s.xml"), '<a><shadow>1</shadow><water>1</water><reflection>1</reflection><fog value="1"/></a>') == "xml_elem"
    few = '<a><ShadowQuality>High</ShadowQuality><VSync>true</VSync><Key value="W"/></a>'
    assert discovery.detect_format(Path("s.xml"), few) == "xml_elem"

    def best(name, cur, goal, app=271590):
        return optimal.optimal(name, name, optimal.scale_from_catalogue(app, name, cur), cur, goal)[0]
    assert [best("ShadowQuality", "3", g) for g in optimal.GOALS] == ["1", "2", "2"]
    assert best("ShadowQuality", "1", "equilibrado") == "1"  # never raised
    assert best("ShadowQuality", "0", "bateria") is None  # not in the game's menu: put there by hand
    assert best("TextureQuality", "0", "bateria") == "1" and best("AnisotropicFiltering", "4", "bateria") == "16"
    assert best("SSAO", "0", "calidad") == "0" and best("PostFX", "3", "bateria") == "1"
    assert best("ShadowQuality", "3", "bateria", 3240220) is None  # Enhanced: not checked


@test
def catalogue_of_more_games():
    c = optimal.scale_from_catalogue
    assert c(730, "videocfg_shadow_quality", "3")["order"] == ["0", "1", "2", "3"]
    assert c(730, "videocfg_ao_detail", "1") is None  # its menu has no 1: put there by hand
    assert c(1422450, "r_texture_stream_mip_bias", "0")["order"][0] == "2"  # backwards: 2 is the lowest
    assert c(230410, "Graphics.GeometryDetail", "GD_LUDICROUS")["order"][-1] == "GD_LUDICROUS"
    assert c(230410, "Graphics.ShadowQuality", "SQ_LUDICROUS") is None  # not listed: left alone
    assert c(252490, "water.quality", '"2"') and c(570, "videocfg_shadow_quality", "3") is None
    assert optimal.category("videocfg_ao_detail") == "ambient_occlusion" and optimal.category("chaos") != "ambient_occlusion"
    assert optimal.category("graphics.parallax") == "detail"


@test
def waits_for_the_games_own_file():
    c = lambda f, keys, src="búsqueda", eng=None: {"file": f, "format": "json", "keys": keys, "source": src, "engine": eng}
    good = ["ShadowQuality", "TextureQuality", "MotionBlur"]
    hints = {"patterns": ["/p/Cyberpunk 2077"], "files": [], "registry": []}
    intro = c("bumpersSettings.json", ["RTX"])
    pick = lambda cands, h=hints, n=0: discovery.choose(cands, h, n)
    assert pick([intro]) == (None, True)  # Cyberpunk before its first real start
    assert pick([intro], n=2) == (None, False)  # never taken, however long it takes
    assert pick([intro, c("a", good, "ludusavi")])[0]["file"] == "a"
    other = c("b", good)
    assert pick([other]) == (None, True) and pick([other], n=2)[0] == other  # the index may be wrong
    assert pick([other], {"patterns": [], "registry": []})[0] == other  # a game the index doesn't know
    basic = c("config.ini", ["Width", "Height", "Fullscreen", "VSync"])
    assert pick([basic], n=2)[0] == basic  # only screen settings, but it's the game's
    seen = {"patterns": ["/p"], "registry": [], "files": [Path("settings.dat")]}
    assert pick([other], seen)[0] == other  # Spider-Man: its own file is there and can't be read, the registry can
    own = c("settings.ini", ["Width", "VSync"], "ludusavi")
    assert pick([other, own])[0] == own  # the place the index knows goes before a lookalike
    few = c("prefs", ["zoom", "vsync"], "ludusavi")
    assert pick([few])[0] == few  # a game with few settings of its own
    like = lambda n: discovery.settings_like(Path(n))
    assert like("UserSettings.json") and like("videoconfig.txt") and like("config.blk")
    assert not like("GamePipelineLibrary.cache") and not like("save_01.dat")
    assert pick([c("g", ["sg.ShadowQuality"], eng="Unreal Engine")])[0]["file"] == "g"


@test
def names_read_as_a_phrase():
    from advisor import autoprofile
    for n, lab in {"RaytracedShadowsQuality": "Sombras con trazado de rayos", "Raytracing": "Trazado de rayos",
                   "TextureFilterQuality": "Filtrado de texturas", "ViewDistance": "Distancia de visión",
                   "FullResReflections": "Reflejos a resolución completa", "ShadowQuality": "Sombras",
                   "bRTReflections": "Reflejos con trazado de rayos"}.items():
        assert autoprofile.phrase_for(n) == lab, (n, autoprofile.phrase_for(n))


if __name__ == "__main__":
    bad = 0
    for fn in TESTS:
        try:
            fn()
            print(f"ok    {fn.__name__}")
        except Exception:
            bad += 1
            print(f"FAIL  {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(1 if bad else 0)
