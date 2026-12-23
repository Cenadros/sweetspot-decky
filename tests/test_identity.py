"""Which session it is and which graphics it was played with (advisor/identity.py, plan block 06). Pure, but for one check against
what main.py works out today, on made-up files. Usage: python3 tests/test_identity.py"""
import itertools
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, identity as I  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def tokens():
    n = itertools.count()
    return lambda size: f"{next(n):0{size * 2}x}"


BOOT, OTHER = "boot-a", "boot-b"


# ---------------------------------------------------------------- the session

@test
def a_name_says_nothing_and_isnt_repeated():
    got = {I.new_sid() for _ in range(2000)}
    eq(len(got), 2000)
    assert all(re.fullmatch(r"[0-9a-f]{16}", x) for x in got)


@test
def the_same_launch_is_the_same_session():
    t, one = tokens(), I.launch_of(BOOT, 5000)
    first = I.opened(one, token=t)
    eq([first["part"], first["doubt"]], [1, None])
    again = I.opened(I.launch_of(BOOT, 5000), first, late=True, token=t)
    eq([again["sid"] == first["sid"], again["part"], again["doubt"]], [True, 2, "resumed"], "the plugin was reloaded")
    third = I.opened(one, again, late=True, token=t)
    eq([third["sid"] == first["sid"], third["part"]], [True, 3])
    for launch, why in ((I.launch_of(BOOT, 6000), "opened again"), (I.launch_of(OTHER, 5000), "the console was started again, at the same moment of it")):
        x = I.opened(launch, first, token=t)
        eq([x["sid"] != first["sid"], x["part"], x["doubt"]], [True, 1, None], why)
    assert BOOT not in one and "5000" not in one, "nor are they kept as they are"


@test
def what_cant_be_told_is_a_doubt():
    t = tokens()
    for boot, start in ((None, 5), ("", 5), (BOOT, None), (BOOT, 0), (BOOT, -1), (BOOT, "5"), (BOOT, True), (BOOT, float("nan")), (BOOT, float("inf")), (BOOT, float("-inf")), (BOOT, 0.2),
                        (BOOT, 5000.7), (BOOT, 5000.0), (BOOT, [5]), ("  ", 5), (True, 5), ({}, 5)):
        eq(I.launch_of(boot, start), None, f"{boot} {start}")
    one = I.opened(I.launch_of(BOOT, 5000), token=t)
    for launch, kept, late in ((None, one, False), (I.launch_of(BOOT, 5000), {**one, "launch": None}, False), (I.launch_of(BOOT, 5000), None, True), (None, None, True)):
        x = I.opened(launch, kept, late, t)
        eq([x["sid"] != one["sid"], x["part"], x["doubt"]], [True, 1, "unseen"], f"{launch} {kept} {late}")
    eq(I.opened(None, None, token=t)["doubt"], None, "opened with the plugin there, though its process can't be read")
    for bad in ({}, {"sid": None}, "x", {"launch": I.launch_of(BOOT, 5000)}, 7):
        x = I.opened(I.launch_of(BOOT, 5000), bad, token=t)
        eq([x["part"], x["doubt"]], [1, "unseen"], f"a damaged note: {bad}")
    for part in (-5, True, None, 1.5):
        eq(I.opened(one["launch"], {**one, "part": part}, token=t)["part"], 2)
    eq(I.opened(one["launch"], {**one, "part": "x"}, token=t)["part"], 2)


def row(at="2026-12-23 10:00", fps=60, device="rog_ally_x", **k):
    return {"at": at, "min": 20, "fps": fps, "low": 50, "w": 15, "fps_n": 40, "apu_n": 40, "ctx0": {"where": {"device": device}}, **k}


@test
def only_whole_sessions_are_whole():
    t = tokens()
    a = I.opened(I.launch_of(BOOT, 1), token=t)
    eq([I.whole(row(id=a)), I.whole(row(id=I.opened(a["launch"], a, True, t))), I.whole(row(id=I.opened(None, None, True, t))), I.whole(row())], [True, False, False, True])
    for bad in ({}, "x", {"part": True, "sid": None}, None, [], 7, {**a, "sid": ""}, {**a, "sid": 5}, {**a, "part": True}, {**a, "part": 0}, {**a, "part": 1.0}, {**a, "part": None}, {**a, "launch": 3},
                {**a, "launch": ""}, {**a, "doubt": ""}, *({k: v for k, v in a.items() if k != lost} for lost in a)):
        eq(I.whole(row(id=bad)), False, f"a damaged identity isn't an older record's, that has none: {bad}")
        eq(I.proving([row("2026-12-23 10:00", id=bad), row("2026-12-23 12:00", id=bad)]), [], str(bad))
    eq(I.proving([row("2026-12-23 10:00"), row("2026-12-23 12:00")]), [0, 1], "older ones, with none")
    for at in (None, "", "x", 5, "2026-13-40 10:00", "2026-12-23", {}, "2026-1-2 3:04"):
        eq([I.whole(row(at)), I.proving([row(at)])], [False, []], f"nor identity nor date: {at}")
    eq(I.proving([{"fps": 60}, {"fps": 50}]), [])
    eq([I.whole(row(id={"sid": "x", "launch": None, "part": n, "doubt": None})) for n in (1, 2)], [True, False], "a part is a part, though its doubt was lost")


@test
def a_session_in_parts_proves_nothing():
    t = tokens()
    a = I.opened(I.launch_of(BOOT, 1), token=t)
    b, c = I.opened(a["launch"], a, True, t), I.opened(I.launch_of(BOOT, 9), token=t)
    first, second, other = row("2026-12-23 10:00", id=a), row("2026-12-23 10:40", id=b), row("2026-12-23 12:00", id=c)
    eq(I.whole(first), True, "by itself it doesn't know")
    eq(I.proving([first, second, other]), [2])
    eq(I.proving([first, other]), [0, 1], "till the other part is there")
    old = {k: v for k, v in other.items() if k != "id"}
    eq(I.proving([old, other, first, second]), [1], "saved twice: once, and the one that says more")
    eq(I.proving([row(id=I.opened(None, None, True, t))]), [])
    eq(I.proving([other, {**other, "at": "2026-12-23 15:00", "fps": 40}]), [], "one name, two stories: neither")
    eq(I.proving([other, {**other, "fps": 60.2}, first]), [2])
    eq(len(I.proving([{k: v for k, v in other.items() if k != "low"}, other])), 1, "one that only says less is the same story")


@test
def records_of_one_session_are_one():
    t = tokens()
    a = I.opened(I.launch_of(BOOT, 1), token=t)
    b, c = I.opened(a["launch"], a, True, t), I.opened(I.launch_of(BOOT, 9), token=t)
    first, second, other = row("2026-12-23 10:00", id=a), row("2026-12-23 10:40", 58, id=b), row("2026-12-23 12:00", id=c)
    eq(I.observations([first, second, other]), [[0, 1], [2]], "two parts of one launch, though they ended apart")
    old = {k: v for k, v in first.items() if k != "id"}
    eq(I.observations([old, first]), [[0, 1]], "an older copy of it")
    eq(I.observations([old, {**old, "fps": 60.1, "ev": {"x": 1}}]), [[0, 1]], "a figure worked out again: no two end in one minute")
    eq(I.observations([old, row(device="steam_deck_lcd")]), [[0], [1]] if evidence.sid(old) != evidence.sid(row(device="steam_deck_lcd")) else [[0, 1]])
    eq(I.observations([old, row("2026-12-23 10:01")]), [[0], [1]])
    sample = {"sid": evidence.sid(old), "fps": 60, "perf": {}}  # evidence.json's
    eq(I.observations([sample, first]), [[0, 1]], "the copy kept as evidence")
    # one name leads to another
    x, y = row("2026-12-24 10:00", id={**a, "launch": None}), row("2026-12-24 11:00", id={"sid": "z", "launch": a["launch"]})
    eq(I.observations([x, other, y, first]), [[0, 2, 3], [1]])
    eq(I.observations([{"fps": 1}, {"fps": 1}, {"fps": 2}]), [[0, 1], [2]], "with nothing to go by, all it says")
    eq(I.observations([]), [])
    # the clock went back: two that end in the same minute can't be told apart, and nobody says they're two
    eq(I.observations([row(id={"sid": "p"}), row(id={"sid": "q"})]), [[0, 1]])


# ---------------------------------------------------------------- its graphics

BASE = {"Video/ShadowQuality": "3", "Video/ReflectionQuality": "2", "Video/ResolutionWidth": "1920", "Video/FSRMode": "Quality", "Video/FrameGeneration": "false", "Audio/MusicVolume": "70",
        "Video/WindowPosX": "10", "Other/Tweak": "1"}
MINE = {"Video/ShadowQuality"}


def rows(over=None, drop=(), game=(), more=()):
    vals = {**BASE, **(over or {})}
    return [{"file": "a.ini", "key": k, "name": k, "value": v, "mine": k in MINE, "game": k in game} for k, v in vals.items() if k not in drop] + list(more)


def of(*a, change=(), mirrors=None, **k):
    return I.graphics(rows(*a, **k), change, mirrors)


@test
def any_setting_that_matters_makes_it_another():
    ref = of()
    assert ref["print"] and ref["why"] is None, ref
    for k, v in {"Video/ShadowQuality": "2", "Video/ReflectionQuality": "1", "Video/ResolutionWidth": "1280", "Video/FSRMode": "Performance", "Video/FrameGeneration": "true"}.items():
        state, diff = I.compared(ref, of({k: v}))
        eq([state, len(diff)], ["other", 1], f"{k}, whoever writes it")
    for k, v in {"Audio/MusicVolume": "10", "Video/WindowPosX": "300"}.items():
        eq(I.compared(ref, of({k: v})), ("same", []), f"{k} has nothing to do with it")
    eq(I.compared(ref, of({"Other/Tweak": "2"})), (None, []), "nobody knows what it does: not the same, nor another")
    eq(I.compared(ref, of(more=[{"file": "a.ini", "key": "Audio/Enabled", "name": "Audio/Enabled", "value": "1"}]))[0], "same", "its section says it")
    big = [("1048576", "1048580"), ("2147483648", "2147480000"), ("0.1234567", "0.1234568")]
    eq([I.compared(of({"Video/ShadowQuality": x}), of({"Video/ShadowQuality": y}))[0] for x, y in big], ["other"] * 3, "to the last figure")
    pairs = [("1_0", "10", False), ("1" * 30, "1" * 29 + "2", False), ("-0.0", "0", True), ("0", "0.00", True), ("100", "1e2", True), ("1.50", "1.5", True), ("100", "1", False), ("10", "100", False)]
    eq([I._means(x) == I._means(y) for x, y, _ in pairs], [w for *_, w in pairs])
    lost = [{"file": "a.ini", "key": "Other/Odd", "name": "Other/Odd", "value": v} for v in (None, "None")]
    eq([I.compared(of(more=[lost[i]]), of(more=[lost[j]]))[0] for i, j in ((0, 0), (0, 1), (1, 1))], [None, None, "same"], "what nobody knows and can't be read either")
    for x in ("inf", "1e999", "nan", "-Infinity", "1e-999"):
        eq(I.compared(of({"Video/ShadowQuality": x}), of({"Video/ShadowQuality": x}))[0], "same", x)
    eq(I.compared(ref, of({"Video/ShadowQuality": 3})), ("same", []), "by what it says")
    eq(I.compared(of({"Video/ShadowQuality": "High"}), of({"Video/ShadowQuality": '"high"'}))[0], "same")
    eq([I.compared(of({"Video/ShadowQuality": a}), of({"Video/ShadowQuality": b}))[0] for a, b in (("true", "1"), ("0.5", "0.50"), ("0.5", "0.6"))], ["other", "same", "other"])
    text = str(ref)
    assert not any(x in text for x in ("Shadow", "1920", "a.ini", "Quality")), "no name nor value in it"


@test
def what_is_tried_counts_though_its_name_says_nothing():
    a, b = of(change=["Other/Tweak"]), of({"Other/Tweak": "2"}, change=["Other/Tweak"])
    eq(I.compared(a, b)[0], "other")
    eq(I.compared(of(), b)[0], None, "a session noted without it can't be its reference")
    eq(I.graphics(rows(drop=["Other/Tweak"]), ["Other/Tweak"])["why"], "unread", "nor one where it isn't")
    # and so do its mirrors, whichever of them it's asked by
    m, twin = {"Other/Tweak": ["Other/Copy"]}, [{"file": "a.ini", "key": "Other/Copy", "name": "Other/Copy", "value": "1"}]
    for asked in ("Other/Tweak", "Other/Copy"):
        x = I.graphics(rows(more=twin), [asked], m)
        eq([len(x["marks"]) - len(of()["marks"]), x["why"]], [2, None], asked)
        eq(I.graphics(rows({"Other/Tweak": "2"}, more=twin), [asked], m)["why"], "split", "two places that don't agree")


@test
def what_isnt_known_is_never_the_same():
    ref = of()
    for name, x in {"unread": of({"Video/ReflectionQuality": None}), "nothing": I.graphics([]), "twice": of(more=[{"file": "a.ini", "key": "Video/FSRMode", "name": "Video/FSRMode", "value": "Performance"}])}.items():
        eq([x["print"], x["why"], I.compared(ref, x)[0], I.compared(x, x)[0]], [None, name, None, None], name)
    eq(of(more=[{"file": "a.ini", "key": "Video/FSRMode", "name": "Video/FSRMode", "value": "quality"}])["why"], None, "the same twice")
    eq(of(more=[{"file": "b.ini", "key": "Video/FSRMode", "name": "Video/FSRMode", "value": "Performance"}])["why"], None, "another file's is another setting")
    m = {"Video/ShadowQuality": ["Video/ShadowCopy"]}
    two = [{"file": f, "key": k, "name": k, "value": v} for f, k, v in (("a.ini", "Video/ShadowCopy", "3"), ("b.ini", "Video/ShadowQuality", "1"), ("b.ini", "Video/ShadowCopy", "1"))]
    eq([of(more=two, mirrors=m)["why"], of(more=[*two[:2], {**two[2], "value": "2"}], mirrors=m)["why"]], [None, "split"], "each file's with its own mirror")
    eq(I.compared(ref, of(drop=["Video/FSRMode"]))[0], None, "not over the same settings")
    eq(I.compared(ref, {**of(), "v": 0})[0], None, "by other rules")
    eq([I.compared(ref, x)[0] for x in (None, {})], [None, None])
    # what the game sets by itself doesn't make it another; and if it's only known on one side, they can't be told
    g = ("Video/ReflectionQuality",)
    eq(I.compared(of(game=g), of({"Video/ReflectionQuality": "0"}, game=g))[0], "same")
    eq(I.compared(of(), of(game=g))[0], None)
    eq(I.compared(of(drop=g), of(game=g))[0], None, "nor if the other doesn't have it")
    # a setting that matters brings its mirror, though nobody's trying it and its name says nothing
    m = {"Video/ShadowQuality": ["Other/Copy"]}
    twin = lambda v: [{"file": "a.ini", "key": "Other/Copy", "name": "Other/Copy", "value": v}]
    eq([len(of(more=twin("3"), mirrors=m)["marks"]) - len(ref["marks"]), of(more=twin("1"), mirrors=m)["why"]], [1, "split"])


@test
def what_differs_has_to_be_the_change_and_nothing_else():
    m = {"Video/ShadowQuality": ["Video/ShadowCopy"]}
    twin = lambda v: [{"file": "a.ini", "key": "Video/ShadowCopy", "name": "Video/ShadowCopy", "value": v}]
    ch = ["Video/ShadowQuality"]

    def side(v, w=None, **over):
        return I.graphics(rows({"Video/ShadowQuality": v, **over}, more=twin(w or v)), ch, m)
    want = [{"file": "a.ini", "key": k, "from": "3", "to": "2"} for k in ("Video/ShadowQuality", "Video/ShadowCopy")]
    eq(I.is_the_change(side("3"), side("2"), want), (True, None))
    eq(I.is_the_change(side("3"), side(2), want), (True, None))
    eq(I.is_the_change(side("3"), side("2"), want[:1]), (False, "something_else"), "its mirror moved, and it wasn't said")
    eq(I.is_the_change(side("3"), side("2", **{"Video/ReflectionQuality": "1"}), want), (False, "something_else"))
    eq(I.is_the_change(side("3"), side("1"), want), (False, "not_as_proposed"))
    eq(I.is_the_change(side("2"), side("3"), want), (False, "not_as_proposed"), "the other way round")
    eq(I.is_the_change(side("3"), side("3"), want), (False, "not_as_proposed"))
    eq(I.is_the_change(side("3"), side("2", "3"), want), (None, "not_comparable"), "only one of its places")
    eq(I.is_the_change(side("3"), side("3"), []), (False, "no_change"))
    eq(I.is_the_change(None, side("2"), want), (None, "not_comparable"))
    g = [I.graphics([{**r, "game": r["key"] == "Video/ShadowQuality"} for r in rows({"Video/ShadowQuality": v})], ch) for v in "32"]
    eq(I.is_the_change(*g, want[:1]), (None, "the_games"), "the game sets it by itself: nothing to try")


@test
def names_that_matter():
    yes = "ShadowQuality ResolutionSizeX ScreenWidth sg.ResolutionQuality FSRMode FrameGeneration/Enabled XeSSFGMode FullscreenMode bUseVSync MotionBlur TextureQuality DynamicResolution setting.defaultres " \
          "r.ScreenPercentage r.Nanite r.Streaming.PoolSize setting.gpu_level setting.cpu_level setting.mem_level setting.csm_enabled r_multiSamples r_mode RayReconstruction UseDX12 " \
          "FieldOfView MaxDynamicDecals NPCCount FSRVersion DLSSVersion UpscalerVersion CompositionQuality AverageLuminanceQuality " \
          "LastUserConfirmedResolutionSizeX PlayerShadowQuality ScreenPositionQuality InputResolutionScale"
    no = "MusicVolume Language MouseSensitivity SubtitleSize HUDScale WindowPosX LastPlayed BenchmarkAverageFPS Audio/Enabled ParticleEffectsVolume PlayerName SaveVersion ConfigVersion SettingsFileVersion"
    eq([n for n in yes.split() if not I.matters(n)], [])
    eq([n for n in no.split() if I.matters(n) is not False], [])
    eq([I.matters(n) for n in ("Tweak", "Other/Enabled")], [None, None])
    both = "FogVolumeEnabled KeyLightShadows PowerSaveMode BatterySave ColorPrecision ColorDepth FogVolumeQuality LightVolumeResolution VolumeTextureQuality LastProbeUpdate FogVolume EnableLightVolume ShadowVolume " \
           "MonitorHz MonitorFrequency AdapterIndex GpuAdapter MonitorIndex MonitorName AdapterName LastAdapter LastGPU GPUVendorName DriverVersion DisplayName RefreshHz UI/MonitorHz " \
           "Save/AdapterIndex BenchmarkGPU MonitorVolume LastDeviceName LastFrameRate PlayerCount ColorSpace PlayerDrawDistance UI/LightProbe " \
           "DirectXVersion D3DVersion DXVersion OpenGLVersion RHIVersion FeatureLevelVersion LastAPIName Version EngineVersion"
    eq([n for n in both.split() if I.matters(n) is False], [], "words of two things: never told to have nothing to do")
    eq([I.compared(*(of(more=[{"file": "a.ini", "key": n, "name": n, "value": v}]) for v in "30"))[0] for n in both.split()].count("same"), 0)


@test
def todays_print_comes_out_the_same():
    """main.py's _gfx_now, the real one, on a made-up file: what's in the history goes on being comparable."""
    import test_device as T
    m, d = T.import_main(), Path(tempfile.mkdtemp())
    f = d / "settings.ini"
    f.write_text("[Video]\nShadowQuality=3\nReflectionQuality=High\nScale=0.50\nVSync=true\n")
    keys = ["Video/ShadowQuality", "Video/ReflectionQuality", "Video/Scale", "Video/VSync"]
    entries = [{"file": str(f), "format": "ini", "key": k, "value": "1"} for k in keys]
    olds = m._load_profile, m._files_there, m._expand, m._get_last
    m._load_profile = lambda a: {"capture": {"file": str(f), "format": "ini", "keys": keys}, "presets": {"calidad": {"files": entries}}}
    m._files_there, m._expand, m._get_last = (lambda *_: True), (lambda p, a: Path(p)), (lambda a: {})
    try:
        for n in (4, 1, 3):
            entries[:] = entries[:n]
            now = m._gfx_now(1, "calidad")
            read = [(e["file"], e["key"], m.GETTERS["ini"](f.read_text(), e["key"])) for e in entries]
            eq([now["state"], I.classic(read)], ["confirmed", now["print"]], str(n))
        entries[:] = [{**entries[0], "key": "Video/Gone"}]
        eq([m._gfx_now(1, "calidad").get("print"), I.classic([("x", "y", None)]), I.classic([])], [None, None, None])
    finally:
        m._load_profile, m._files_there, m._expand, m._get_last = olds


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
