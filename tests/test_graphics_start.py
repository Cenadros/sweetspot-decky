"""How the image is drawn (advisor/rendering.py) and the graphics to start with (advisor/candidates.py), plan block 05. Pure, on made-up
settings. Usage: python3 tests/test_graphics_start.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import candidates as C, optimal, rendering as R  # noqa: E402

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
    d = drawn(("EnableUpscaling", "false"), ("FSRMode", "Performance"), ("ResolutionScale", "80"))
    eq([d["upscaler"]["on"], d["share"]], [False, 0.8], "off: its mode does nothing")
    eq([drawn(("FSR3Mode", "1", t))["share"] for t in ("Calidad", "Rendimiento", "No")][1:], [0.5, None], "the menu's own words")
    eq(drawn(("FSR3Mode", "0", "No"))["upscaler"]["on"], False)
    d = drawn(("FSRMode", "2"))
    eq([d["upscaler"]["on"], d["share"], d["why"]], [None, None, ["upscaler_unknown"]], "a bare number says no mode")
    d = drawn(("DLSSMode", "Quality"), ("FSRMode", "Performance"))
    eq([d["share"], d["why"]], [None, ["upscaler_unknown"]], "two, and nobody says which")
    d = drawn(("Upscaler", "2", "AMD FSR 2"), ("DLSSMode", "0", "Calidad"), ("FSRMode", "1", "Rendimiento"))
    eq(d["share"], 0.5, "the one picked")
    eq(drawn(("FSRSharpness", "0.5"))["upscaler"], None)


@test
def generated_frames_are_not_rendered_ones():
    off, on, what = drawn(("FrameGeneration", "false")), drawn(("FrameGeneration", "true")), drawn(("FSRFrameGen", "3"))
    eq([x["framegen"]["on"] for x in (off, on, what)], [False, True, None])
    eq([R.rendered(60, x) for x in (off, on, what, drawn(("ShadowQuality", "1")))], [60, None, None, 60], "not known isn't off")
    for n in ("FrameGeneration", "DLSSG", "EnableDLSSFG", "FluidMotionFrames", "AFMF", "FrameInterpolation"):
        d = drawn((n, "true"))
        eq([d["framegen"]["on"], d["upscaler"]], [True, None], f"{n}: nor an upscaler")
    eq(drawn(("FSRMode", "Quality"), ("FSRFrameGen", "false"))["share"], 1 / 1.5)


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
    eq([c["id"] for c in made(now=SETS["calidad"])][:2], ["now", "lighter:equilibrado"], "the same twice is one")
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


@test
def the_two_places_of_an_unreal_group_move_together():
    now = {**NOW, "Custom[1]": "3", "Custom[2]": "2"}
    m = {"sg.ShadowQuality": ["Custom[1]"], "sg.FoliageQuality": ["Custom[2]"]}
    sc = {**SC, "Custom[1]": UE["sg.ShadowQuality"], "Custom[2]": UE["sg.FoliageQuality"]}
    sets = {g: {**s, "Custom[1]": s["sg.ShadowQuality"], "Custom[2]": s["sg.FoliageQuality"]} for g, s in SETS.items()}
    for c in made(sets=sets, now=now, sc=sc, mirrors=m):
        full = {**now, **c["values"]}
        eq([full["sg.ShadowQuality"], full["sg.FoliageQuality"]], [full["Custom[1]"], full["Custom[2]"]], c["id"])
    half = next(c for c in made(sets=sets, now=now, sc={k: v for k, v in sc.items() if k != "Custom[1]"}, mirrors=m) if c["id"] == "own")
    eq(["sg.ShadowQuality" in half["values"], ["sg.ShadowQuality", "with_its_pair"] in half["left"]], [False, True], "one that can't be written takes the other with it")


def ref(fps, w, measured=False):
    return {"fps": fps, "watts": w, "measured": measured}


REFS = {"calidad": ref(45, 28), "equilibrado": ref(60, 25, True), "bateria": ref(60, 17, True)}


@test
def the_same_game_at_30_40_60_and_90():
    def of(goal, fps, refs=REFS, **k):
        x = C.choose(goal, fps, refs, made(goal), **k)
        return [x["id"], x["why"], x["sure"]]
    eq([of("calidad", f) for f in (30, 40, 45, 60, 90)],
       [["own", "room_not_measured", "estimate"]] * 2 + [["own", "its_reference", "documented"], ["lighter:equilibrado", "reaches_it", "measured"], ["lighter:bateria", "closest_known", "estimate"]])
    eq([of("equilibrado", f) for f in (30, 60, 90)], [["own", "room_not_measured", "estimate"], ["own", "its_reference", "measured"], ["lighter:bateria", "closest_known", "estimate"]])
    eq([of("bateria", f) for f in (30, 40, 60, 90)], [["own", "fewer_fps_fewer_watts", "estimate"]] * 2 + [["own", "its_reference", "measured"], ["own", "no_lighter_known", "estimate"]])
    eq(of("calidad", 50)[2], "estimate", "a set measured at 60 isn't measured at 50")
    eq([of("calidad", f, {}) for f in (30, 90)], [["own", "no_reference", "estimate"]] * 2, "with nobody's word, nothing is lowered")
    eq(of("calidad", 90, played=True)[:2], ["own", "in_use"], "one in use isn't moved")
    eq(C.choose("calidad", 60, REFS, made(sets={}))["why"], "nothing_known")
    eq(C.choose("calidad", 60, {**REFS, "equilibrado": ref(60, 25)}, made())["sure"], "documented")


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
            assert not (x["framegen"] or {}).get("on"), (f.name, g)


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
