"""How the image is drawn (advisor/rendering.py) and the graphics to start with (advisor/candidates.py), plan block 05. Pure, on made-up
settings. Usage: python3 tests/test_graphics_start.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import candidates as C, evidence as E, optimal, performance as P, rendering as R  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def drawn(*rows, size=(1920, 1080)):
    return R.describe([{"key": f"S/{n}", "name": n, "value": v, "text": t[0] if t else None} for n, v, *t in rows], list(size) if size else None)


@test
def the_render_scale():
    eq([drawn(("ResolutionScale", v))["internal"] for v in ("100", "50", "0.5", 67)], [[1920, 1080], [960, 540], [960, 540], [1286, 724]])
    for v in ("0", "1", "2", "3"):
        d = drawn(("ResolutionScale", v))
        eq([d["share"], d["why"]], [None, ["percent_unclear", "unsaid"]], f"{v}: a full size, not set or a menu's position")
    d = drawn(("sg.ResolutionQuality", "50"), ("ResolutionScaling", "75.0"))
    eq([d["share"], d["why"]], [None, ["percent_conflict"]], "written twice, and they don't agree")
    eq(drawn(("sg.ResolutionQuality", "67"), ("ResolutionScaling", "67.000000"))["share"], 0.67)
    eq([drawn(("ShadowQuality", "2"))[k] for k in ("share", "why")], [None, ["unsaid"]], "not said isn't full size")
    eq(drawn(("ResolutionScale", "50"), size=None)["internal"], None)
    for n in ("ShadowResolutionScale", "TextureResolutionQuality", "DynamicResolutionScale", "UIScalePercent"):
        eq(drawn((n, "50"))["share"], None, n)


@test
def the_upscaler_decides_while_it_is_on():
    eq([round(drawn(("FSRMode", m))["share"], 2) for m in ("Quality", "Balanced", "Performance", "UltraPerformance", "NativeAA")], [0.67, 0.59, 0.5, 0.33, 1.0])
    d = drawn(("FSRMode", "Performance"), ("ResolutionScale", "80"))
    eq([d["share"], d["percent"]["value"]], [0.5, 0.8], "each told apart; the mode is the one that counts")
    for off in (("EnableUpscaling", "false"), ("EnableFSR", "false"), ("EnableFSR", "0"), ("Upscaler", "None")):
        d = drawn(off, ("FSRMode", "Performance"), ("ResolutionScale", "80"))
        eq([d["upscaler"]["on"], d["share"]], [False, 0.8], f"{off}: its mode does nothing")
    eq([drawn(("FSR3Mode", "1", t))["share"] for t in ("Rendimiento", "No")], [0.5, None], "the menu's own words")
    eq(drawn(("FSR3Mode", "0", "No"))["upscaler"]["on"], False)
    for rows in ([("FSRMode", "2")], [("DLSSMode", "Quality"), ("FSRMode", "Performance")], [("UpscalingMethod", "TAA"), ("DLSSQuality", "Quality")],
                 [("UpscalingMethod", "0"), ("DLSSQuality", "Quality")], [("Upscaler", "2", "AMD FSR 2"), ("EnableFSR", "false"), ("FSRMode", "Quality")]):
        d = drawn(*rows, ("ResolutionScale", "100"))
        eq([d["upscaler"]["on"], d["share"], d["why"]], [None, None, ["upscaler_unknown"]], str(rows))
    eq(drawn(("EnableDLSS", "false"), ("DLSSMode", "Quality"), ("EnableFSR", "true"), ("FSRMode", "Performance"))["share"], 0.5, "one off, the other on")
    eq(drawn(("Upscaler", "2", "AMD FSR 2"), ("DLSSMode", "0", "Calidad"), ("FSRMode", "1", "Rendimiento"))["share"], 0.5, "the one picked")
    for n in ("XeSSMode", "UpscalerQualityPreset"):
        d = drawn((n, "Quality"), ("ResolutionScale", "100"))
        eq([d["upscaler"]["on"], d["share"], d["why"]], [True, None, ["ratio_unknown"]], f"{n}: on, and how much it draws isn't known")
    eq(drawn(("FSRSharpness", "0.5"))["upscaler"], None)


@test
def names_are_whole_words():
    for n in ("SpotLightsRange", "EffectsResolution", "LightsRayTracing"):
        d = drawn((n, "1"), ("ResolutionScale", "50"))
        eq([d["share"], d["upscaler"]], [0.5, None], n)
    for v, share in (("True", None), ("2", None), ("False", 1.0), ("0", 1.0)):
        eq(drawn(("bUseDynamicResolution", v), ("sg.ResolutionQuality", "100"))["share"], share, f"dynamic resolution {v}")


FG = ("FrameGeneration", "DLSSG", "EnableDLSSFG", "FluidMotionFrames", "AFMF", "FSR3FrameInterpolation", "Graphics/FrameInterpolation", "XeSSFGMode", "XeSSFG", "XeFG", "bDLSSGEnabled", "DLSSGMode",
      "r.Streamline.DLSSG.Enable", "DLSSMFG", "bEnableFG", "r.FidelityFX.FI.Enabled", "LSFG", "fsr3_frame_generation", "FrameGeneration/Enabled",
      "/Script/Griffin.GfnUserSettingsPC/XeSSFGMode", "/Script/Griffin.GfnUserSettingsPC/bDLSSGEnabled", "/Script/Griffin.GfnUserSettingsPC/bEnableFG",
      "/Script/Engine.GameUserSettings/XeSSFGMode", "Render/XeSSFG", "SystemSettings/r.FidelityFX.FI.Enabled")


@test
def generated_frames_are_not_rendered_ones():
    def state(*rows):
        return (drawn(*rows)["framegen"] or {}).get("state")
    for n in FG:
        eq([state((n, v)) for v in ("true", "false", "0", "3", "Auto")], ["on", "off", "off", "ambiguous", "ambiguous"], n)
        if "/" not in n and "." not in n:
            for low in (n.lower(), n.upper()):  # (written all together, it's made of the same words)
                eq([state((low, v)) for v in ("true", "false")], ["on", "off"], low)
        eq(state((n, "1")), "ambiguous" if "Mode" in n else "on", f"{n}: 1 is a switch's, or one of its modes")
        eq(drawn((n, "true"))["upscaler"], None, f"{n}: nor an upscaler")
    for n in ("MultiFrameAA", "MultiFrameSampledAA", "FGColor", "FrameRateLimit", "MaxFrames", "FrameBuffer", "DLSSMode", "ShadowQuality", "Config",
              "Physics/FrameInterpolation", "Net/bFrameInterpolation", "FrameInterpolation", "Fluid/MotionQuality", "FGColor/Enabled", "Frame/Generation2D",
              "physicsframeinterpolation", "frameinterpolationenabled", "BFG", "bfg", "BFGEnabled", "bfg_mode", "uiframegenerationhint", "gameframegenre", "fgcolor", "animationframes", "framerate", "multiframeaa"):
        eq(state((n, "1")), None, f"{n}: no hint")
    for n in ("framegenerationenabled", "bframegenerationenabled", "enableframegeneration", "dlssgenabled", "enabledlssg", "fsr3framegenenabled"):
        eq([state((n, v)) for v in ("true", "0")], ["on", "off"], n)
    # said twice, and not the same: which one counts isn't known, whatever the order and whatever else says off
    for a, b in (("0", "1"), ("1", "0"), ("0", "2"), ("2", "0"), ("false", "Auto")):
        eq([state(("Graphics/FrameGeneration", a), ("Graphics/FrameGeneration", b)), state(("Graphics/FrameGeneration", a), ("Render/FrameGeneration", b))], ["ambiguous"] * 2, f"{a}, {b}")
        eq(state(("EnableFrameGeneration", "false"), ("FrameGeneration", a), ("FrameGeneration", b)), "ambiguous", f"{a}, {b}: its switch doesn't settle it")
    eq([state(("FrameGeneration", v), ("FrameGeneration", v)) for v in ("0", "1")], ["off", "on"], "the same twice")
    eq([state(("Upscaler", "3", x)) for x in ("FSR 3 con generación de fotogramas", "FSR 3 sin generación de fotogramas", "FSR 3 without frame generation", "FSR 3")], ["on", "off", "off", None])
    says = {"on": ("FSR 3 + Frame Generation", "FSR 3 (no sharpening) + Frame Generation", "Frame Generation + No AA", "DLSS FG", "DLSS 3 (FG)", "FSR 3 con generación de fotogramas", "FSR 3 + FI", "FSR3_FI", "FidelityFX FI",
                   "FidelityFX Frame Interpolation", "Sharpening: No - Frame Generation", "FSR 3, HDR: No. Frame Generation", "VSync Disabled - FG (DLSS)"),
            "off": ("FSR 3 (FG desactivado)", "FSR 3 (FG desactivada)", "Frame Generation: Off", "FSR 3 - no frame generation", "FSR 3 sin generación de fotogramas", "DLSS (without FG)", "FSR 3 + FI: Off", "FSR3_NoFG"),
            "ambiguous": ("DLSS FG sin nitidez", "No sharpening Frame Generation"), None: ("FSR 3", "FSR 3 (no sharpening)", "BFG 9000", "Off", "Sin reescalado", "Physics frame interpolation")}
    for want, texts in says.items():
        for x in texts:
            eq(state(("Upscaler", "3", x)), want, x)
    eq([state(("LastMenu", "FrameGeneration")), state(("Upscaler", "FSR3_FrameGeneration"))], [None, "on"], "a text that mentions it isn't it")
    eq(state(("FrameGenerationSupported", "true")), "ambiguous", "the game has it: not that it's on")
    eq(state(("FrameGenerationSupported", "false")), None)
    eq(state(("FrameGenerationSupported", "true"), ("FrameGeneration", "false")), "off")
    eq(state(("Upscaler", "3", "FSR 3 + Frame Generation")), "on", "picked with another setting")
    eq(state(("DisableFrameGeneration", "true")), "off")
    eq([state(("EnableDLSSFG", "false"), ("DLSSFGMode", "2")), state(("EnableDLSSFG", "false"), ("FSRFrameGenMode", "2")), state(("EnableDLSSFG", "false"), ("XeFG", "true"))],
       ["off", "ambiguous", "on"], "its own switch says it for its mode, not for another's")
    for how in ("DLSSMultiFrameGenCount", "FrameGenerationMultiplier"):
        eq([state(("FrameGeneration", v), (how, "2")) for v in ("false", "Off", "true")] + [state((how, "2"))], ["off", "off", "on", "ambiguous"], f"{how}: how many isn't whether")
    for off, which in ((("EnableDLSSFG", "false"), "DLSSFGMode"), (("FrameGeneration", "Off"), "FrameGenerationMode"), (("FrameGeneration", "0"), "FrameGenerationMode"),
                       (("DLSSFrameGen", "false"), "DLSSFrameGenMode"), (("DLSSG", "Off"), "DLSSGMode")):
        eq([state(off, (which, v)) for v in ("1", "2")], ["off", "off"], f"{off} and {which}: whether, and which")
    for v in ("Off", "0"):
        eq([state(("FrameGenerationMode", v), ("FrameGenerationQuality", q)) for q in ("1", "2")], ["off", "off"], f"mode {v}: nothing to have a quality")
    eq(state(("FrameGenerationMode", "0"), ("DLSSGMode", "2")), "ambiguous")
    eq(state(("DLSSGMode", "0"), ("FSRFrameGenMode", "2")), "ambiguous", "a mode at 0 says nothing of another's")
    eq(state(("FrameGeneration", "Off"), ("DLSSFrameGen", "true")), "on", "they don't agree: nothing is verified on the kinder one")
    eq([state(("FrameGeneration/Enabled", "false"), ("FrameGeneration/Quality", "2")), state(("Shadows/Enabled", "true"))], ["off", None], "what its section says")
    eq([R.rendered(60, s) for s in (None, "off", "on", "ambiguous")], [60, 60, None, None])
    eq(R.rendered(120, "on", own=60), 60, "a reader of rendered frames, if there ever is one")


@test
def a_session_with_generated_frames_proves_nothing_of_what_was_drawn():
    def rec(a, b="same", **k):
        b = a if b == "same" else b
        where = {"device": "x", "screen": "own", "size": [1920, 1080]}
        ctx = [{"goal": "calidad", "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "plugged": True, "power": {"source": "steam", "limit": 15, "auto": False}, "where": where, "version": "1",
                "gfx": {"state": "confirmed", "print": "p", "at_goal": True}, **({"fg": f} if f else {})} for f in (a, b)]
        return {"min": 20, "fps": 60, "fps_n": 90, "target": 60, "w": 14, "apu_n": 90, "build": "1", "ctx0": ctx[0], "ctx1": ctx[1], **k}
    for a, b, why in ((None, "same", None), ("off", "same", None), ("on", "same", "fg_on"), ("ambiguous", "same", "fg_ambiguous"), ("off", "on", "fg_on"), (None, "off", "fg_ambiguous")):
        r = rec(a, b)
        x = E.assess(r)
        eq([x[u]["why"] for u in ("fps", "power", "graphics")], [why] * 3, f"{a} → {b}")
        eq([E.perf_block(r), E.same_config(r) is None], [why, why is not None], f"{a} → {b}: no verdict, and it's like no other")
    none, off = E.same_config(rec(None)), E.same_config(rec("off"))
    eq([len(none), off[:-1] == none, off[-1]], [14, True, "fg:off"], "with no hint, as it's always been; known to be off isn't the same as not knowing of any")
    eq(E.certain(off), True)
    eq([E.regression_key(rec(a)) is None for a in (None, "off", "on", "ambiguous")], [False, False, True, True], "nor of an update")
    assert E.regression_key(rec(None)) != E.regression_key(rec("off"))
    shown = [[60, 59, None, i * 30, "gamescope"] for i in range(40)]
    v = P.judge(shown, 60, 0, "fg_on")
    eq([v["state"], v["reasons"], v["fps"]], ["unknown", ["fg_on"], 60], "what was seen is kept")


UE = {f"sg.{g}": {"kind": "scale", "order": ["0", "1", "2", "3", "4"], "labels": {}, "source": "engine"} for g in ("ShadowQuality", "FoliageQuality", "TextureQuality")}
UP = {"kind": "scale", "order": ["0", "1", "2", "3"], "labels": {}, "source": "profile", "texts": {"0": "No", "1": "Calidad", "2": "Equilibrado", "3": "Rendimiento"}}
NOW = {"sg.ShadowQuality": "3", "sg.FoliageQuality": "2", "sg.TextureQuality": "2", "FSRMode": "0"}
SETS = {"calidad": {"sg.ShadowQuality": "2", "sg.FoliageQuality": "2", "sg.TextureQuality": "2", "FSRMode": "1"},
        "equilibrado": {"sg.ShadowQuality": "1", "sg.FoliageQuality": "3", "sg.TextureQuality": "2", "FSRMode": "2"},
        "bateria": {"sg.ShadowQuality": "0", "sg.FoliageQuality": "0", "sg.TextureQuality": "1", "FSRMode": "3"}}
SC = {**UE, "FSRMode": UP}


def made(goal="calidad", sets=SETS, now=NOW, sc=SC, **k):
    return C.build(goal, sets, now, sc, {x: x for x in now}, **k)


@test
def what_there_is_to_choose_from():
    got = {c["id"]: c["values"] for c in made()}
    eq(list(got), ["now", "own", "lighter:equilibrado", "lighter:bateria", "richer"])
    eq(got["now"], {}, "as it is")
    eq(got["lighter:equilibrado"], {"sg.ShadowQuality": "1", "sg.FoliageQuality": "2", "sg.TextureQuality": "2", "FSRMode": "2"}, "nothing goes up in a lighter one; the upscaler by what it draws")
    eq({k: v for k, v in got["richer"].items() if v != SETS["calidad"][k]}, {"sg.FoliageQuality": "3"}, "one setting, one step, and never the textures")
    top = {**SETS, "calidad": {**SETS["calidad"], "sg.ShadowQuality": "4", "sg.FoliageQuality": "4"}}
    assert "richer" not in [c["id"] for c in made(sets=top)], "the textures are all that's left"
    same = made(now=SETS["calidad"])
    eq([same[0]["id"], same[0]["also"], same[1]["id"]], ["now", ["own"], "lighter:equilibrado"], "the same twice is one, and it's both")
    eq([c["whole"] for c in made()], [False, True, False, True, False], "Balanced's foliage was held back: it isn't that set any more")
    eq([c["id"] for c in made("bateria")], ["now", "own", "richer"])
    eq([c["id"] for c in made(sets={})], ["now", "richer"], "a game nobody chose anything for")


@test
def only_values_the_file_takes():
    bad = {**SETS, "calidad": {**SETS["calidad"], "sg.ShadowQuality": "9", "Gone": "1", "sg.TextureQuality": "2"}}
    own = next(c for c in made(sets=bad) if c["id"] == "own")
    eq(own["left"], [["sg.ShadowQuality", "not_known"], ["Gone", "not_there"]])
    own = next(c for c in made(hidden=["sg.ShadowQuality"]) if c["id"] == "own")
    eq([own["left"], "sg.ShadowQuality" in own["values"]], [[["sg.ShadowQuality", "hidden"]], False])
    for c in made(hidden=["sg.FoliageQuality"]):
        assert "sg.FoliageQuality" not in c["values"], c
    number = {"Mystery": "2"}
    eq([c["id"] for c in C.build("calidad", {"calidad": {"Mystery": "3"}}, number, {}, {"Mystery": "ShadowQuality"})], ["now"], "a number nobody can read is left alone")
    eq([C.legal(v, "Low", {"kind": "words", "source": "value"}) for v in ("High", "Ultra", "7")], [True, False, False], "only the words sure to be there")
    eq([C.legal(v, "true", {"kind": "toggle"}) for v in ("false", "off", "yes")], [True, False, False], "in the file's own words")
    eq(C.legal("NativeAA", "Quality", {"kind": "upscaler"}), False, "nothing says the game has it")


@test
def lighter_is_lighter_in_everything():
    toggle = {"kind": "toggle", "source": "value"}
    ao = {"kind": "scale", "order": ["0", "1", "2"], "labels": {}, "source": "profile", "texts": {"0": "No", "1": "Rendimiento", "2": "Calidad"}}
    now = {"SSR": "false", "DisableFog": "true", "AO": "0", "Shadow": "1"}
    sc = {"SSR": toggle, "DisableFog": toggle, "AO": ao, "Shadow": UE["sg.ShadowQuality"]}
    sets = {"calidad": {"SSR": "false", "DisableFog": "true", "AO": "0"}, "bateria": {"SSR": "true", "DisableFog": "false", "AO": "1", "Shadow": "2"}}
    x = C.build("calidad", sets, now, sc, {"SSR": "SSR", "DisableFog": "DisableFog", "AO": "AmbientOcclusion", "Shadow": "ShadowQuality"})
    eq([[c["id"], c["also"]] for c in x][0], ["now", ["own", "lighter:bateria"]], "switches, what only it says, and a menu that says Quality of something else")


@test
def the_two_places_of_an_unreal_group_move_together():
    now = {**NOW, "Custom[1]": "3", "Custom[2]": "2"}
    m = {"sg.ShadowQuality": ["Custom[1]"], "sg.FoliageQuality": ["Custom[2]"]}
    sc = {**SC, "Custom[1]": UE["sg.ShadowQuality"], "Custom[2]": UE["sg.FoliageQuality"]}
    sets = {g: {**s, "Custom[1]": s["sg.ShadowQuality"], "Custom[2]": s["sg.FoliageQuality"]} for g, s in SETS.items()}
    for c in made(sets=sets, now=now, sc=sc, mirrors=m):
        full = {**now, **c["values"]}
        eq([full["sg.ShadowQuality"], full["sg.FoliageQuality"]], [full["Custom[1]"], full["Custom[2]"]], c["id"])
    for turned in ({"Custom[1]": ["sg.ShadowQuality"], "Custom[2]": ["sg.FoliageQuality"]}, m):  # whichever comes first; and only one of them with its values known
        for known in (sc, SC):
            got = made(sets=sets, now=now, sc=known, mirrors=turned)
            eq([c["id"] for c in got], ["now", "own", "lighter:equilibrado", "lighter:bateria", "richer"])
            for c in got:
                full = {**now, **c["values"]}
                eq([full["sg.ShadowQuality"], full["sg.FoliageQuality"]], [full["Custom[1]"], full["Custom[2]"]], c["id"])
    half = next(c for c in made(sets=sets, now={k: v for k, v in now.items() if k != "Custom[1]"}, sc=sc, mirrors=m) if c["id"] == "own")
    eq(["sg.ShadowQuality" in half["values"], ["sg.ShadowQuality", "with_its_pair"] in half["left"]], [False, True], "one that can't be written takes the other with it")


def ref(fps, w, measured=False):
    return {"fps": fps, "watts": w, "measured": measured}


REFS = {"calidad": ref(45, 28), "equilibrado": ref(60, 25, True), "bateria": ref(60, 17, True)}


@test
def the_same_game_at_30_40_60_and_90():
    whole = {**SETS, "equilibrado": {**SETS["equilibrado"], "sg.FoliageQuality": "1"}}

    def of(goal, fps, refs=REFS, sets=whole, now=NOW, **k):
        x = C.choose(goal, fps, refs, made(goal, sets=sets, now=now), **k)
        return [x["id"], x["why"], x["sure"]]
    eq([of("calidad", f) for f in (30, 40, 45, 50, 60, 90)],
       [["own", "room_not_measured", "estimate"]] * 2 + [["own", "its_reference", "documented"], ["own", "no_measured_lighter", "estimate"],
                                                         ["lighter:equilibrado", "measured_there", "measured"], ["own", "no_measured_lighter", "estimate"]], "measured at 60 isn't measured at 50, nor at 90")
    eq(of("calidad", 60, sets=SETS)[1:], ["measured_there", "estimate"], "part of it held back: an estimate")
    eq([of("calidad", 60, fg=s)[2] for s in (None, "off", "on", "ambiguous")], ["measured", "measured", "estimate", "estimate"])
    eq([of("equilibrado", f)[1] for f in (30, 60, 90)], ["room_not_measured", "its_reference", "no_measured_lighter"])
    eq([of("bateria", f)[1] for f in (30, 60, 90)], ["fewer_fps_fewer_watts", "its_reference", "no_measured_lighter"])
    eq([of("calidad", f, {}) for f in (30, 60, 90)], [["own", "no_reference", "estimate"]] * 3, "with nobody's word, nothing is lowered")
    eq(of("calidad", 60, {**REFS, "equilibrado": ref(60, 25), "bateria": ref(60, 17)})[1], "no_measured_lighter", "a documented one isn't enough")
    eq(of("calidad", 60, {**REFS, "equilibrado": ref(60, 25)})[0], "lighter:bateria", "the one that was")
    eq(of("calidad", 60, used=True)[:2], ["own", "in_use"], "one in use isn't moved")
    eq([of("calidad", f, now=SETS["calidad"])[1] for f in (45, 60)], ["its_reference", "measured_there"], "with its own already there")
    eq(of("calidad", 60, now=whole["equilibrado"])[:2], ["lighter:equilibrado", "measured_there"], "with that set already there")
    eq(C.choose("calidad", 60, REFS, made(sets={}))["why"], "nothing_known")


@test
def a_set_is_only_that_one_if_all_of_it_can_be_written():
    whole = {**SETS, "equilibrado": {**SETS["equilibrado"], "sg.FoliageQuality": "1"}}

    def of(sets, now=NOW, **k):
        x = C.lighter_set("calidad", "equilibrado", sets, now, SC, {n: n for n in now}, **k)
        return x and x["whole"]
    eq([of(whole), of(SETS), of(whole, whole["equilibrado"])], [True, False, True])
    eq(of({**whole, "equilibrado": {**whole["equilibrado"], "sg.ShadowQuality": "9"}}), None, "a value it doesn't take")
    eq(of({**whole, "equilibrado": {**whole["equilibrado"], "Gone": "1"}}), None, "a setting that isn't there")
    eq(of(whole, hidden=["sg.ShadowQuality"]), None, "one its menu doesn't show")
    eq(of({"calidad": SETS["calidad"]}), None)


@test
def nothing_goes_over_what_the_file_has_that_nobody_can_answer_for():
    four = {"kind": "scale", "order": ["0", "1", "2", "3"], "labels": {}, "source": "profile"}

    def of(k, now, own, lighter, scale=four, name=None, texts=None):
        x = C.lighter_set("calidad", "equilibrado", {"calidad": {k: own, "Shadows": "3"}, "equilibrado": {k: lighter, "Shadows": "2"}}, {k: now, "Shadows": "3"},
                          {k: scale, "Shadows": four}, {k: name or k, "Shadows": "ShadowQuality"}, {k: ["0", "1", "2", "3"]}, texts=texts and {k: texts})
        return x and [x["values"][k], x["values"]["Shadows"], x["whole"]]
    eq(of("sg.TextureQuality", "0", "3", "2"), ["0", "2", False], "textures, over what's there")
    eq(of("sg.TextureQuality", "3", "3", "2"), ["2", "2", True], "down is fine")
    eq(of("sg.TextureQuality", "2", "3", "2"), ["2", "2", True], "and as it is")
    eq(of("TextureQuality", "0", "3", "2", None), ["0", "2", False], "nobody knows which is more")
    eq(of("StreamingPoolSize", "0", "3", "2"), ["0", "2", False], "the memory they take, by another name")
    for k in ("FrameGeneration", "framegenerationenabled", "DLSSGMode"):
        eq([of(k, "0", "3", "2"), of(k, "0", "1", "1"), of(k, "1", "0", "0")], [["0", "2", False], ["0", "2", False], ["1", "2", False]], f"{k}: neither on nor off")
    # in both places, when the file says it in two, and though only one of them says what it is
    two = {"sg.TextureQuality": "0", "Custom[7]": "0", "Shadows": "3"}
    x = C.lighter_set("calidad", "equilibrado", {"calidad": {**two, "sg.TextureQuality": "3", "Custom[7]": "3"}, "equilibrado": {"sg.TextureQuality": "2", "Custom[7]": "2", "Shadows": "2"}},
                      two, {k: four for k in two}, {k: k for k in two}, {k: ["0", "1", "2", "3"] for k in two}, mirrors={"Custom[7]": ["sg.TextureQuality"]})
    eq([x["values"], x["whole"]], [{"sg.TextureQuality": "0", "Custom[7]": "0", "Shadows": "2"}, False], "Unreal's two places")
    k = "FrameGeneration/Enabled"
    x = C.lighter_set("calidad", "equilibrado", {"calidad": {k: "0", "Shadows": "3"}, "equilibrado": {k: "0", "Shadows": "2"}}, {k: "1", "Shadows": "3"}, {k: four, "Shadows": four},
                      {k: "Enabled", "Shadows": "Shadows"}, {k: ["0", "1"]}, paths={k: k})
    eq([x["values"][k], x["whole"]], ["1", False], "what its section says it is")
    menu = {"0": "No", "1": "FSR 3", "2": "FSR 3 + Frame Generation", "3": "FSR 3 + generación de fotogramas"}
    eq([of("Upscaler", "1", "1", v, texts=menu) for v in ("2", "3")], [["1", "2", False]] * 2, "nor by an option that comes with it")
    eq(of("Upscaler", "2", "1", "1", texts=menu), ["2", "2", False], "the player's, on")
    eq(of("Upscaler", "0", "2", "1", texts=menu)[0], "0", "nobody can say which of them draws more: the file's")


@test
def the_shipped_profiles():
    for f in sorted((ROOT / "profiles").glob("*.json")):
        d = json.loads(f.read_text())
        for g in optimal.GOALS:
            fs = d["presets"][g].get("files") or []
            if not fs:
                continue
            x = R.describe([{"key": k["key"], "name": k["key"], "value": k["value"], "text": (k.get("options") or {}).get(str(k["value"]).strip('"'))} for k in fs], [1920, 1080])
            assert x["share"] is None or 0.3 < x["share"] <= 1, (f.name, g, x)
            assert (x["framegen"] or {}).get("state") in (None, "off"), (f.name, g, x["framegen"])


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
