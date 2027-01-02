"""Device detection, sensors, per-device resolutions/FPS and the Ally X byte-identical texts.

Plain script (no pytest needed):  python3 tests/test_device.py
Every test runs against fake sysroots (tests/fixtures.py); nothing on the real machine is read or written.
"""
import asyncio
import os
import shutil
import sys
import tempfile
import traceback
import types
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# SWEETSPOT_PLUGIN_DIR: run an unpacked package instead of the clone (tests/test_package.py: the zip as installed)
PLUGIN = Path(os.environ.get("SWEETSPOT_PLUGIN_DIR") or REPO)
sys.path.insert(0, str(PLUGIN / "py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="sweetspot-tests-"))
ROOTS = {name: fixtures.build(name, TMP / name) for name in fixtures.DEVICES}
# Default sysroot for anything that doesn't pass one explicitly (module import, main.py): the Ally X
os.environ["SWEETSPOT_SYSROOT"] = str(ROOTS["rog_ally_x"])

from advisor import autoprofile, device, engines, i18n, research, sensors  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden"
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


# ------------------------------------------------------------------ detection

EXPECTED = {
    # id, screen, max_hz, res_low, tdp_backend, apu, known
    "rog_ally_x": ("rog_ally_x", [1920, 1080], 120, [1280, 720], "asus-armoury", "amd", True),
    "steam_deck_lcd": ("steam_deck_lcd", [1280, 800], 60, [1280, 800], "steam", "amd", True),
    "steam_deck_oled": ("steam_deck_oled", [1280, 800], 90, [1280, 800], "steam", "amd", True),
    "legion_go": ("legion_go", [2560, 1600], 144, [1920, 1200], "lenovo", "amd", True),
    "msi_claw": ("msi_claw", [1920, 1080], 120, [1280, 720], None, "intel", True),
    "unknown": ("generic", [1920, 1200], 60, [1280, 800], None, "amd", False),
}


@test
def detect_all_fixtures():
    for name, (did, screen, hz, low, backend, apu, known) in EXPECTED.items():
        d = device.detect(ROOTS[name])
        got = (d["id"], d["screen"], d["max_hz"], d["res_low"], d["tdp_backend"], d["apu"], d["known"])
        eq(got, (did, screen, hz, low, backend, apu, known), name)
        eq(d["res_native"], d["screen"], f"{name} res_native")
        assert d["name"], name
    eq(device.detect(ROOTS["rog_ally_x"])["name"], "ROG Ally X")
    eq(device.detect(ROOTS["unknown"])["name"], "AYANEO 2S", "unknown name skips 'Default string'")


@test
def detect_uses_env_sysroot_and_caches():
    device.clear_cache()
    eq(device.detect()["id"], "rog_ally_x", "default root from SWEETSPOT_SYSROOT")
    a = device.detect()
    a["screen"][0] = 1  # callers get copies
    eq(device.detect()["screen"], [1920, 1080], "cache not mutated")


@test
def match_dmi_variants():
    asus = "ASUSTeK COMPUTER INC."
    eq(device.match({"sys_vendor": asus, "product_name": "ROG Ally RC71L_RC71L", "board_name": "RC71L"}), "rog_ally")
    eq(device.match({"sys_vendor": asus, "product_name": "ROG Ally X RC72LA_RC72LA", "board_name": "RC72LA"}),
       "rog_ally_x")
    eq(device.match({"sys_vendor": asus, "product_name": "ROG Zephyrus G14", "board_name": "GA403UV"}), None)
    for p in ("83L3", "83N6", "83Q2", "83Q3"):
        eq(device.match({"sys_vendor": "LENOVO", "product_name": p}), "legion_go_s", p)
    eq(device.match({"sys_vendor": "LENOVO", "product_name": "83E1"}), "legion_go")
    eq(device.match({"sys_vendor": "LENOVO", "product_name": "21CB"}), None, "a ThinkPad")
    eq(device.match({"sys_vendor": "Micro-Star International Co., Ltd.", "product_name": "Claw 8 AI+ A2VM"}),
       "msi_claw")
    eq(device.match({"sys_vendor": "Micro-Star International Co., Ltd.", "product_name": "Modern 14"}), None)
    eq(device.match({"sys_vendor": "Valve", "product_name": "Galileo"}), "steam_deck_oled")


@test
def generic_screen_fallback_and_low_res():
    empty = TMP / "empty"
    (empty / "sys/class/dmi/id").mkdir(parents=True, exist_ok=True)
    d = device.detect(empty)
    eq((d["id"], d["screen"], d["res_low"], d["max_hz"], d["known"]), ("generic", [1920, 1080], [1280, 720], 60, False))
    eq(device.low_res((1920, 1080)), (1280, 720))
    eq(device.low_res((1920, 1200)), (1280, 800))
    eq(device.low_res((1280, 800)), (864, 540))
    for native in ((1280, 800), (2560, 1600), (2560, 1440), (1920, 1080)):
        w, h = device.low_res(native)
        assert w % 2 == 0 and h % 2 == 0 and h < native[1], (native, w, h)
        assert abs(w / h - 1.6) < 1e-9 or abs(w / h - 16 / 9) < 1e-9, (native, w, h)


# ------------------------------------------------------------------ sensors

SENSORS = {
    # battery dir, full_wh, now_wh, power_w, pct, status, apu W, temp °C
    "rog_ally_x": ("BAT0", 68.064, 68.064, 0.0, 100, "Full", 5.818, 38.375),
    "steam_deck_lcd": ("BAT1", 5.0 * 7.7, 2.5 * 7.7, 8.0, 50, "Discharging", 9.0, 55.0),
    "steam_deck_oled": ("BAT1", 6.0 * 7.7, 6.0 * 7.7, 0.0, 100, "Full", 7.5, 51.0),
    "legion_go": ("BAT0", 47.0, 23.5, 15.0, 50, "Discharging", 14.0, 70.125),
    "msi_claw": ("BAT1", 51.0, 40.0, 20.0, 78, "Discharging", None, 66.0),
    "unknown": ("sbs-battery", 50.0, 25.0, 10.0, 50, "Discharging", 12.0, 57.0),
}


def close(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-6)


@test
def sensors_per_device():
    for name, (bat, full, now, power, pct, status, watts, temp) in SENSORS.items():
        r = ROOTS[name]
        eq(sensors.battery_dir(r).name, bat, f"{name} battery")
        b = sensors.battery(r)
        assert close(b["full_wh"], full) and close(b["now_wh"], now), (name, b)
        assert close(b["power_w"], power), (name, b)
        eq((b["pct"], b["status"]), (pct, status), name)
        assert close(sensors.apu_watts(r), watts), (name, sensors.apu_watts(r))
        assert close(sensors.apu_temp(r), temp), (name, sensors.apu_temp(r))


@test
def ally_x_sensors_match_old_readers():
    """The pre-multi-device readers (BAT0, amdgpu power1_average, k10temp), run on the same tree."""
    r = ROOTS["rog_ally_x"]

    def old_watts():
        for h in (r / "sys/class/hwmon").glob("hwmon*"):
            if (h / "name").read_text().strip() == "amdgpu" and (h / "power1_average").exists():
                return int((h / "power1_average").read_text()) / 1e6

    def old_temp():
        for h in (r / "sys/class/hwmon").glob("hwmon*"):
            if (h / "name").read_text().strip() == "k10temp":
                return int((h / "temp1_input").read_text()) / 1000

    def old_battery():
        bat = r / "sys/class/power_supply/BAT0"

        def rd(name, div=1e6):
            try:
                return int((bat / name).read_text().strip()) / div
            except Exception:
                return None
        power = rd("power_now")
        return {"full_wh": rd("energy_full"), "now_wh": rd("energy_now"), "design_wh": rd("energy_full_design"),
                "power_w": power, "pct": rd("capacity", 1), "status": (bat / "status").read_text().strip()}
    eq(sensors.apu_watts(r), old_watts(), "watts")
    eq(sensors.apu_temp(r), old_temp(), "temp")
    eq(sensors.battery(r), old_battery(), "battery")


@test
def no_battery():
    empty = TMP / "nobat"
    (empty / "sys/class/power_supply").mkdir(parents=True, exist_ok=True)
    b = sensors.battery(empty)
    eq((b["full_wh"], b["pct"], b["status"]), (None, None, "Unknown"))
    eq(sensors.apu_watts(empty), None)
    eq(sensors.apu_temp(empty), None)


@test
def plugged_in_or_not_or_not_known():
    def at(name, **supplies):
        root = TMP / f"plug-{name}"
        for n, files in supplies.items():
            d = root / "sys/class/power_supply" / n
            d.mkdir(parents=True)
            for k, v in files.items():
                if v is None:
                    (d / k).mkdir()  # there, and can't be read
                else:
                    (d / k).write_text(v + "\n")
        (root / "sys/class/power_supply").mkdir(parents=True, exist_ok=True)
        return [sensors.plugged(s, root) for s in ("Discharging", "Charging", "Full", "Not charging", "Unknown", "", "odd")]
    said, bat = [False, True, True, True], {"type": "Battery", "status": "x"}
    for name, sup, rest in (("bat", {"BAT0": bat}, None), ("ac_on", {"BAT0": bat, "AC": {"type": "Mains", "online": "1"}}, True),
                            ("ac_off", {"BAT0": bat, "AC": {"type": "Mains", "online": "0"}}, False),
                            ("ac_unread", {"BAT0": bat, "AC": {"type": "Mains", "online": None}}, None),
                            ("bat_unread", {"BAT0": {"type": None}}, None), ("desktop", {}, True), ("desktop_ac", {"AC": {"type": "Mains", "online": "1"}}, True),
                            ("mouse", {"hid": {"type": "Battery", "scope": "Device"}}, True)):
        eq(at(name, **sup), said + [rest] * 3, name)
    eq(sensors.plugged("Unknown", TMP / "nowhere"), None, "no list of supplies at all")


# ------------------------------------------------------------------ resolutions, FPS, texts

OLD_UNREAL_ES = {
    "bateria": "Unreal: todo en Bajo (texturas Medio), 720p y 40 FPS para alargar la batería.",
    "equilibrado": "Unreal: calidad Media, texturas Alto, 1080p con resolución interna al 67 % y 60 FPS.",
    "rendimiento": "Unreal: Bajo (texturas Alto), 720p y sin límite de FPS para máxima fluidez.",
    "calidad": "Unreal: calidad Alta (sombras e iluminación en Medio), 1080p y 45 FPS.",
}
OLD_UNREAL_EN = {
    "bateria": "Unreal: everything Low (textures Medium), 720p and 40 FPS to stretch battery life.",
    "equilibrado": "Unreal: Medium quality, textures High, 1080p with 67% internal resolution and 60 FPS.",
    "rendimiento": "Unreal: Low (textures High), 720p and no FPS limit for maximum smoothness.",
    "calidad": "Unreal: High quality (shadows and lighting Medium), 1080p and 45 FPS.",
}
OLD_AUTO_SUMMARY = {
    "bateria": "Perfil automático: calidades al mínimo, 720p y 40 FPS.",
    "rendimiento": "Perfil automático: calidades al mínimo y 720p para sacar el máximo de FPS.",
    "equilibrado": "Perfil automático: calidades bajas-medias, 1080p y 60 FPS.",
    "calidad": "Perfil automático: tus calidades originales a 1080p y 45 FPS.",
}
OLD_RES = {"bateria": (1280, 720), "rendimiento": (1280, 720), "equilibrado": (1920, 1080), "calidad": (1920, 1080)}


def configure(name):
    dev = device.detect(ROOTS[name])
    engines.configure(dev)
    autoprofile.configure(dev)
    return dev


@test
def ally_x_resolutions_and_texts_unchanged():
    configure("rog_ally_x")
    eq(autoprofile.PRESET_RES, OLD_RES, "PRESET_RES")
    eq(autoprofile.PRESET_SUMMARY, OLD_AUTO_SUMMARY, "PRESET_SUMMARY")
    eq({k: v["res"] for k, v in engines.UE_PRESETS.items()}, OLD_RES, "UE res")
    eq({k: v["summary"] for k, v in engines.UE_PRESETS.items()}, OLD_UNREAL_ES, "UE summary")
    try:
        for lang, old in (("es", OLD_UNREAL_ES), ("en", OLD_UNREAL_EN)):
            i18n.set_lang(lang)
            for k, s in old.items():
                eq(i18n.tr(f"summary.unreal.{k}", **engines.res_vars()), s, f"{lang} {k}")
    finally:
        i18n.set_lang("es")


@test
def other_devices_resolutions():
    cases = {"steam_deck_lcd": ((1280, 800), (1280, 800), "800p"), "legion_go": ((1920, 1200), (2560, 1600), "1600p"),
             "unknown": ((1280, 800), (1920, 1200), "1200p")}
    try:
        for name, (low, native, hp) in cases.items():
            configure(name)
            eq(autoprofile.PRESET_RES["bateria"], low, name)
            eq(autoprofile.PRESET_RES["calidad"], native, name)
            eq(engines.UE_PRESETS["rendimiento"]["res"], low, name)
            eq(engines.UE_PRESETS["equilibrado"]["res"], native, name)
            assert hp in i18n.tr("summary.unreal.calidad", **engines.res_vars()), name
            # The automatic profile writes the device's resolution
            spec = {"format": "ini", "file": "x.ini", "keys": ["S/ResolutionWidth", "S/ResolutionHeight"]}
            _, settings = autoprofile.build(spec, {"S/ResolutionWidth": "1920", "S/ResolutionHeight": "1080"}, "bateria")
            eq(settings.get("Resolución"), f"{low[0]}×{low[1]}", name)
    finally:
        configure("rog_ally_x")


@test
def fps_choices_filtered_by_refresh():
    choices = [30, 40, 45, 60, 90]
    eq(device.fps_choices(choices, device.detect(ROOTS["rog_ally_x"])), choices)
    eq(device.fps_choices(choices, device.detect(ROOTS["steam_deck_lcd"])), [30, 40, 45, 60])
    eq(device.fps_choices(choices, device.detect(ROOTS["steam_deck_oled"])), choices)
    eq(device.fps_choices(choices, device.detect(ROOTS["unknown"])), [30, 40, 45, 60])


SAMPLES = {
    "research_prompt_ally_x.txt": ("Test Game", "Unreal Engine", "ini",
                                   {"/Script/Engine.GameUserSettings/ResolutionSizeX": "1920",
                                    "ScalabilityGroups/sg.ShadowQuality": "3",
                                    "HKCU\\Software\\X|Quality_h123": "dword:00000002"}),
    "research_prompt_ally_x_noengine.txt": ("Juego ñ", None, "reg", {"a": "1"}),
}


@test
def research_prompt_ally_x_byte_identical():
    """Golden files were generated with the pre-multi-device research.py."""
    dev = device.detect(ROOTS["rog_ally_x"])
    for fname, args in SAMPLES.items():
        old = (GOLDEN / fname).read_bytes()
        eq(research.build_prompt(*args, dev=dev).encode("utf-8"), old, fname)
        eq(research.build_prompt(*args).encode("utf-8"), old, fname + " (default device)")


@test
def research_prompt_other_devices():
    p = research.build_prompt("G", None, "ini", {"a": "1"}, dev=device.detect(ROOTS["steam_deck_lcd"]))
    assert "Steam Deck LCD" in p and "1280x800 a 60 Hz" in p and "perfiles para la Steam Deck:" in p, p
    assert "60 FPS estables a 800p" in p and "(hasta 60 FPS si el juego lo permite)" in p, p
    assert "Ally X" not in p, p  # ("guías de Steam Deck/ROG Ally" is only a search hint)
    p = research.build_prompt("G", None, "ini", {"a": "1"}, dev=device.detect(ROOTS["unknown"]))
    assert "perfiles para esta consola:" in p and "1920x1200" in p, p


@test
def bundled_profiles_marked_for_ally_x():
    import json
    files = sorted((REPO / "profiles").glob("*.json"))
    assert files
    for f in files:
        eq(json.loads(f.read_text(encoding="utf-8")).get("device"), "rog_ally_x", f.name)


@test
def research_profile_stamped_with_device():
    spec = {"file": "x.ini", "format": "ini", "keys": ["S/a"]}
    data = {"presets": {"bateria": {"summary": "s", "target_fps": 40, "tdp_w": 10,
                                    "changes": [{"key": "S/a", "value": "1", "label": "A"}]}}}
    prof, _ = research.to_profile(1, "G", spec, {"S/a": "0"}, data)
    eq(prof["device"], "rog_ally_x")


# ------------------------------------------------------------------ main.py with a stub decky

def import_main():
    if "main" in sys.modules:
        return sys.modules["main"]
    home = TMP / "home"
    stub = types.ModuleType("decky")

    class Log:
        def __getattr__(self, _):
            return lambda *a, **k: None
    stub.logger = Log()
    plugin = PLUGIN
    stub.DECKY_PLUGIN_DIR = str(plugin)
    for k in ("SETTINGS", "RUNTIME", "LOG"):
        d = TMP / "decky" / k.lower()
        d.mkdir(parents=True, exist_ok=True)
        setattr(stub, f"DECKY_PLUGIN_{k}_DIR", str(d))
    home.mkdir(exist_ok=True)
    stub.DECKY_USER_HOME = str(home)
    stub.DECKY_USER = "deck"

    async def emit(*a, **k):
        pass
    stub.emit = emit
    sys.modules["decky"] = stub
    sys.path.insert(0, str(plugin))
    import main
    import advisor
    for mod in (main, advisor):  # the backend and every module it imports come from the same place
        assert Path(mod.__file__).resolve().is_relative_to(plugin.resolve()), mod.__file__
    return main


@test
def main_sensors_and_get_device():
    main = import_main()
    eq(main._TDP_HELPER, None, "no root helper when not root")
    eq(main._tdp_backend(), "asus-armoury", "boot-time detection by path (Ally X sysroot)")
    eq(main._battery(), sensors.battery(ROOTS["rog_ally_x"]))
    eq(main._apu_watts(), 5.818)
    eq(main._apu_temp(), 38.375)
    dev = asyncio.run(main.Plugin().get_device())
    eq(dev["id"], "rog_ally_x")
    eq(dev["max_hz"], 120)


@test
def saved_key_list_with_statistics():
    """A game detected by an earlier version still lists Metro's st_* keys: neither shown nor written."""
    main = import_main()
    cfg = {"r_vsync": "on", "st_particles": "off", "st_physics": "off"}
    spec = {"format": "kv", "file": "user.cfg", "keys": list(cfg)}
    old = main._load_profile, main._read_values
    main._load_profile, main._read_values = lambda a: {"capture": spec}, lambda a, sp: dict(cfg)
    try:
        table = main._optimal_table(1, "equilibrado", learned=False)
    finally:
        main._load_profile, main._read_values = old
    eq([r["key"] for r in table["rows"]], ["r_vsync"], "rows")
    eq(main._tune_entry(spec, "st_particles", "on"), None, "learned by an earlier version")
    eq(main._tune_entry(spec, "r_vsync", "off")["key"], "r_vsync")


@test
def tdp_range_and_defaults_per_device():
    ally, deck = device.detect(ROOTS["rog_ally_x"]), device.detect(ROOTS["steam_deck_lcd"])
    eq(ally["tdp_range"], [8, 30], "ally range")
    eq(ally["tdp_defaults"], {"bateria": 12, "equilibrado": 18, "rendimiento": 25, "calidad": 22}, "ally defaults")
    eq(deck["tdp_range"], [3, 15], "deck range")
    eq(device.detect(ROOTS["steam_deck_oled"])["tdp_range"], [3, 15], "oled range")
    assert all(3 <= w <= 15 for w in deck["tdp_defaults"].values()), deck["tdp_defaults"]
    eq(device.detect(ROOTS["unknown"])["tdp_range"], [8, 30], "unknown range")
    eq([device.clamp_tdp(w, deck) for w in (2, 7, 16, 25)], [3, 7, 15, 15], "deck clamp")
    eq(device.clamp_tdp(None, deck), None, "None")
    p = research.build_prompt("G", None, "ini", {"a": "1"}, dev=deck)
    assert '"tdp_w" entre 3 y 15;' in p, p


@test
def other_device_profile_fitted_to_this_one():
    main = import_main()
    old = os.environ["SWEETSPOT_SYSROOT"]
    prof = lambda: {"device": "rog_ally_x", "presets": {  # noqa: E731
        "bateria": {"tdp_w": 7, "target_fps": 60}, "rendimiento": {"tdp_w": 25, "target_fps": 120},
        "calidad": {"tdp_w": None, "target_fps": 45}}}
    try:
        os.environ["SWEETSPOT_SYSROOT"] = str(ROOTS["steam_deck_lcd"])
        d = prof()
        main._fit_device(d)
        eq({k: (v["tdp_w"], v["target_fps"]) for k, v in d["presets"].items()},
           {"bateria": (7, 60), "rendimiento": (15, 60), "calidad": (None, 45)}, "deck")
        os.environ["SWEETSPOT_SYSROOT"] = str(ROOTS["rog_ally_x"])
        d = prof()
        main._fit_device(d)
        eq(d, prof(), "same device: untouched (Ally X profiles may go below the 8 W research floor)")
    finally:
        os.environ["SWEETSPOT_SYSROOT"] = old


@test
def limits_chosen_with_the_game_closed_count_as_set():
    """Optimize with the game closed: the new watts and FPS wait in steam_pending until the game opens. The panel
    (and so the launch notice) must see them as set, not Steam's older values."""
    main = import_main()
    appid = 990001
    main.NATIVE_TDP.parent.mkdir(parents=True, exist_ok=True)
    main.NATIVE_TDP.write_text('{"%d": 8}' % appid)
    main._set_last(appid, steam={"watts": 3, "fps": 30}, steam_pending={"watts": 8, "fps": 40}, fps_cap=40)
    eq(main._steam_or_saved(appid, "steamos-manager"), 8, "pending watts")
    eq(main._fps_now(appid), 40, "pending fps")
    main._set_last(appid, steam_pending={"fps": 40, "enable": True})
    eq(main._steam_or_saved(appid, "steamos-manager"), 3, "only FPS pending: the watts Steam holds")
    main.NATIVE_TDP.write_text("{}")
    main._set_last(appid, steam_pending={"watts": 8})
    eq(main._steam_or_saved(appid, "steamos-manager"), None, "no limit of SweetSpot's: none")
    main.NATIVE_TDP.write_text('{"%d": 8}' % appid)
    main._set_last(appid, steam_pending={}, steam={"watts": 8, "fps": 40})
    eq(main._steam_or_saved(appid, "steamos-manager"), 8, "written")
    eq(main._steam_or_saved(appid, "helper"), 8, "SweetSpot's helper: the saved one")



@test
def first_graphics_step_down_is_checked():
    """USER_JOURNEY.md, "Learning from sessions": the first graphics step down must raise the FPS 6 % at the same
    target and power limit, or bring them to the target, or it is undone and noted as no help (Galactic Racer)."""
    main = import_main()
    ck = lambda: {"key": "sg.ShadowQuality", "also": ["Mirror"], "before": "1", "steps": -1, "base": 33.5,
                  "target": 60, "limit": 30, "label": "Shadows", "from": "Medium", "to": "Low", "after": []}
    rec = lambda fps, **kw: {"fps": fps, "target": 60, "limit": 30, **kw}
    gt = {"gfx": {"sg.ShadowQuality": "0", "Mirror": "0"}, "check": ck()}
    eq(main._check_session(gt, gt["check"], rec(33.4, limit=25)), None, "another power limit: doesn't count")
    eq(gt["check"]["after"], [], "not counted")
    gt["new"] = ["sg.ShadowQuality"]
    eq(main._check_session(gt, gt["check"], rec(33.4)), None, "step not applied yet: doesn't count")
    gt.pop("new")
    eq(main._check_session(gt, gt["check"], rec(33.4)), None, "one session: wait")
    ch = main._check_session(gt, gt["check"], rec(33.9), 45, "calidad")
    eq(ch and ch["kind"], "cause_pending", "no gain: it didn't help, and why isn't known")
    eq(gt["gfx"], {"sg.ShadowQuality": "1", "Mirror": "1"}, "the step undone, its mirror too")
    eq((gt["new"], gt["dir"], "check" in gt), (["sg.ShadowQuality"], "undo", False), "a new recommendation")
    eq((gt["note"]["kind"], gt["note"]["via"], gt["note"]["goal"]), ("cause_pending", "check", "calidad"), "note")
    gt = {"gfx": {"sg.ShadowQuality": "0"}, "check": ck()}
    main._check_session(gt, gt["check"], rec(36.0))
    eq(main._check_session(gt, gt["check"], rec(35.8)), None, "+7 %: it helped")
    eq((gt.get("checked"), "check" in gt, gt["gfx"]), (True, False, {"sg.ShadowQuality": "0"}), "kept, checked")
    gt = {"gfx": {"sg.ShadowQuality": "0"}, "check": {**ck(), "base": 57.5}}
    main._check_session(gt, gt["check"], rec(60.0))
    main._check_session(gt, gt["check"], rec(20.0, mixed=True))
    eq(gt["check"]["after"], [60.0], "a session that says nothing doesn't count")
    eq(main._check_session(gt, gt["check"], rec(59.8)), None, "57.5 → 60: under 6 %, but it got there")
    eq((gt.get("checked"), gt["gfx"]), (True, {"sg.ShadowQuality": "0"}), "kept")



@test
def fps_target_per_game_and_stops():
    """USER_JOURNEY.md v9: one FPS target per game, learning kept per priority @ FPS stop, a new stop starts from the
    nearest learned stop above, watts scaled from the priority's Automatic FPS, lower offers on the ladder."""
    main = import_main()
    eq([main._fps_stop(x) for x in (20, 30, 31, 47, 50, 60, 61, 120)], [30, 30, 40, 60, 60, 60, 90, 120], "stops")
    eq([main._fps_lower(x) for x in (60, 50, 45, 40, 30, 25)], [45, 45, 40, 30, None, None], "lower offers")
    eq(main._scale_watts(25, 60, 50), 22, "Ally: 8 + 17 × 50/60, rounded")
    eq(main._scale_watts(25, 60, 20), 14, "never below the scaled floor")
    eq(main._scale_watts(12, 40, 120), 20, "kept in range")
    main.TUNE_FILE.write_text(main.json.dumps({"7": {"equilibrado": {"watts": 20, "gfx": {"a": "1"}},
                                                     "rendimiento": {"watts": 25}}}))
    main._screen_now, main._plugged_now = lambda: "own", lambda: False  # (not this machine's)
    d = main._load_tune()["7"]
    eq(sorted(d), ["bateria@40", "equilibrado@60"], "old goal keys move to their old stop; Performance is Battery")
    main.TUNE_FILE.write_text(main.json.dumps({"7": {"equilibrado@60": {"watts": 20, "gfx": {"a": "1"}},
                                                     "equilibrado@40": {"cpu_limited": {"label": "x"}}}}))
    main._set_last(7, fps_target=50)
    eq(main._game_fps(7, "equilibrado"), 50, "the player's number")
    got = main._tune_get(7, "equilibrado")
    eq((got.get("gfx"), got.get("watts"), "cpu_limited" in got, got.get("inherited")), ({"a": "1"}, 20, False, "before"),
       "50 was kept with 60 before block 03: as it was being used, an estimate; what was found at 40 says nothing of it")
    main._set_last(7, fps_target=45)
    got = main._tune_get(7, "equilibrado")
    eq((got.get("gfx"), got.get("watts"), bool(got.get("cpu_limited"))), ({"a": "1"}, 16, False),
       "45 starts from 60's graphics and scaled watts, and from nothing found out elsewhere")
    eq(got.get("lowered"), None, "nothing was lowered there")
    main.TUNE_FILE.write_text(main.json.dumps({"8": {"equilibrado@60": {"watts": 20, "lowered": [25]}}}))
    got = main._tune_get(8, "equilibrado", 45)
    eq((got["watts"], got["spent"], got["lowered"][0] > got["watts"]), (16, "watts", True), "inherited with its way back")
    main.TUNE_FILE.write_text(main.json.dumps({"8": {"equilibrado@60": {"watts": 13, "lowered": [17, 15]}}}))
    got = main._tune_get(8, "equilibrado", 40)
    eq((got["watts"], got["lowered"]), (12, [14]), "15 and 13 round to the same watts at 40: a step up all the same")
    main.TUNE_FILE.write_text(main.json.dumps({"7": {"equilibrado@60": {"watts": 20, "gfx": {"a": "1"}},
                                                     "equilibrado@40": {"cpu_limited": {"label": "x"}}}}))
    main._update_tune(7, "equilibrado", lambda gt: gt.update(settled=True))
    eq(main._load_tune()["7"]["equilibrado@=45|own|?|bat"].get("gfx"), {"a": "1"}, "a new stop starts from what it inherits")
    main._set_last(7, fps_target=None, targets={"calidad": 50}, goal_key="calidad")
    eq(main._game_fps(7, "calidad"), 50, "an old per-goal target becomes the game's")
    eq((main._game_fps(7, "bateria"), main._get_last(7).get("targets")), (50, {}), "once, for every priority")
    main._set_last(7, fps_target=None)
    eq(main._game_fps(7, "bateria"), 40, "Automatic FPS: the priority's")
    main.TUNE_FILE.write_text(main.json.dumps({"7": {"bateria@40": {"cpu_limited": {"label": "x"}, "build": "1"},
                                                     "bateria@60": {"build": "2"}, "bateria@x": {}}}))
    eq(main._tune_get(7, "bateria", 60).get("cpu_limited"), None, "a mark found at 40 isn't 60's")
    # 46 and 60 share nothing but an estimate
    main.TUNE_FILE.write_text("{}")
    main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=20, settled=True, votes=[{"kind": "ok"}], cpu_limited={"label": "x"}), 60)
    got = main._tune_get(9, "equilibrado", 46)
    eq(got, {"inherited": "fps", "watts": main._scale_watts(20, 60, 46)}, "an estimate and no more")
    main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=17), 46)
    eq([main._tune_get(9, "equilibrado", x).get("watts") for x in (46, 60)], [17, 20], "each its own")
    # from before block 03: what was learned from 46 to 60 was one. Used by each of them, until it learns its own, and no more
    kept = main.TUNE_FILE.read_text()
    old = {"watts": 14, "raised": ["a"], "gfx": {"a": "2"}, "settled": True, "cpu_limited": {"label": "x"}, "floor": 14, "votes": [{"kind": "ok"}],
           "check": {"key": "a", "target": 46}}
    main.TUNE_FILE.write_text(main.json.dumps({"9": {"equilibrado@60": old}}))
    want = {"inherited": "before", "watts": 14, "raised": ["a"], "gfx": {"a": "2"}}
    eq([main._tune_get(9, "equilibrado", x) for x in (46, 60)], [want, want], "no mark, check nor vote of the other's")
    main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=18), 60)
    eq([main._tune_get(9, "equilibrado", x).get("watts") for x in (46, 60)], [14, 18], "60 learning its own changes nothing at 46")
    eq(main.json.loads(main.TUNE_FILE.read_text())["9"]["equilibrado@60"], old, "and an older SweetSpot finds what it left")
    # one still on offer: it goes on being so where it was offered; elsewhere, what there was before it
    offer = {"watts": 13, "new": ["watts"], "dir": "down", "lowered": [15], "spent": "watts",
             "unspent": {"as": ["1", "equilibrado", 46, 46, False, "steam", 15, "confirmed", "abc", None], "was": {"watts": 15}}}
    main.TUNE_FILE.write_text(main.json.dumps({"9": {"equilibrado@60": offer}}))
    eq([main._tune_get(9, "equilibrado", x) for x in (46, 60)], [{"inherited": "before", **offer}, {"inherited": "before", "watts": 15}])
    # an older SweetSpot in between: it reads and writes its own, and doesn't lose these; back here, both are as they were
    main.TUNE_FILE.write_text(main.json.dumps({"9": {"equilibrado@60": old}}))
    main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=18), 46)
    d = main.json.loads(main.TUNE_FILE.read_text())
    d["9"]["equilibrado@60"]["watts"] = 11  # what it learned meanwhile
    main.TUNE_FILE.write_text(main.json.dumps(d))
    eq([main._tune_get(9, "equilibrado", x).get("watts") for x in (46, 60)], [18, 11])
    # one with nothing in it (b02 left it after any session that changed nothing) hides nothing learned above
    main.TUNE_FILE.write_text(main.json.dumps({"9": {"equilibrado@60": {"votes": [], "build": "1"}}}))
    main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=20), 60)
    eq(main._tune_get(9, "equilibrado", 46), {"inherited": "fps", "watts": main._scale_watts(20, 60, 46)})
    # elsewhere: the likest place first, and never the margin spent there nor what was only offered
    tune = lambda c, **k: main._update_tune(9, "equilibrado", lambda gt: gt.update(k), 60, c)  # noqa: E731
    main.TUNE_FILE.write_text("{}")
    hd, low = [1920, 1080], [1280, 720]
    tune(["external", hd, True], watts=25)
    tune(["own", low, False], watts=13, lowered=[17, 15], gfx={"a": "3", "b": "1"}, raised=["a"], floor=11)
    get = lambda *c: main._tune_get(9, "equilibrado", 60, list(c))  # noqa: E731
    eq(get("own", hd, True), {"inherited": "context", "watts": 17, "gfx": {"b": "1"}}, "the same screen")
    eq(get("external", hd, False), {"inherited": "context", "watts": 25})
    # two keys of one option: both were raised, none comes along
    tune(["own", low, True], watts=19, gfx={"a": "3", "a2": "3", "b": "2"}, raised=["a"], mirrors={"a": ["a2"]})
    eq(get("own", hd, True), {"inherited": "context", "watts": 19, "gfx": {"b": "2"}})
    # played there and nothing learned: what's noted is kept and the estimate goes on following the likest place
    tune(["own", hd, True], votes=[{"kind": "ok"}], place=[main.device.detect()["id"], "own", hd])
    eq({k: get("own", hd, True).get(k) for k in ("inherited", "watts", "votes")}, {"inherited": "context", "watts": 19, "votes": [{"kind": "ok"}]})
    tune(["own", hd, False], watts=13, new=["watts"], lowered=[15], unspent={"as": [], "was": {"watts": 15}})
    eq({k: get("own", hd, True).get(k) for k in ("inherited", "watts", "gfx", "votes")}, {"inherited": "context", "watts": 15, "gfx": None, "votes": [{"kind": "ok"}]},
       "the same resolution too")
    eq(get("external", low, True)["watts"], 25, "one that's only an estimate is nobody's source")
    tune(["own", hd, True], settled=True)
    eq([get("own", hd, True).get(k) for k in ("inherited", "watts", "settled")], [None, 15, True], "settled there: its own from now on")
    # an offer from before block 03, for a game with no limit of its own
    now_ = ["1", "calidad", 60, 60, False, "steam", 15, "confirmed", "abc", None]
    ctx_ = {"goal": "calidad", "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "plugged": False, "watts_on": 15,
            "power": {"source": "steam", "limit": None, "pending": False}, "gfx": {"state": "confirmed", "print": "abc"},
            "where": {"device": "generic", "screen": "own", "size": None}}
    r_ = {"build": "1", "target": 60, "perf": {"state": "below"}, "ctx0": ctx_, "ctx1": ctx_}
    gt_ = {"new": ["a"], "dir": "up", "gfx": {"a": "3"}, "unspent": {"as": [None, *now_[1:4], None, *now_[5:]], "was": {}}}
    eq((main._withdraw_spend(gt_, r_), gt_.get("gfx")), (True, None), "taken back when it doesn't hold")
    eq(get("own", hd, False)["watts"], 13, "its own")
    main.TUNE_FILE.write_text(kept)
    # learned on another console
    main._update_tune(9, "equilibrado", lambda gt: gt.update(place=["another", "own", None]), 60)
    eq([main._tune_get(9, "equilibrado", x).get("watts") for x in (46, 60)], [17, None])
    # a damaged file is kept whole and learning goes on; one that can't be read now is never written over
    main.TUNE_FILE.write_text('{"9": {"equil')
    eq(main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=15) or "done", 60), "done")
    aside = list(main.TUNE_FILE.parent.glob("tune.json.damaged-*"))
    eq([x.read_text() for x in aside], ['{"9": {"equil'])
    for x in aside:
        x.unlink()
    whole, real = main.TUNE_FILE.read_bytes(), main.Path.read_text

    def no(self, *a, **k):
        if self == main.TUNE_FILE:
            raise PermissionError(13, "made up")
        return real(self, *a, **k)
    main.Path.read_text = no
    try:
        eq(main._update_tune(9, "equilibrado", lambda gt: gt.update(watts=9), 60), None)
    finally:
        main.Path.read_text = real
    eq(main.TUNE_FILE.read_bytes(), whole, "as it was")
    lcd = {"refresh_min": 40, "max_hz": 60}
    eq([main._even_refresh(x, lcd) for x in (47, 25, 30, 35, 20)], [47, 50, 30 * 2, None, 40], "LCD refresh")
    eq(main._even_refresh(40, {"refresh_min": 45, "max_hz": 90}), 80, "OLED: 40 FPS at 80 Hz")


@test
def the_battery_warning_goes_by_figures_that_are_one():
    """0 % is a charge like any other; one there isn't, or that can't be, says nothing, nor do hours out of watts or energy that aren't any."""
    main = import_main()
    low = {"status": "Discharging", "now_wh": 0.2, "power_w": 10, "pct": 5}
    none = (None, float("nan"), float("inf"), float("-inf"), "5", True)

    def warns(ses=None, el=300, **k):
        return [(w["kind"], w["title"]) for w in main._live_warnings({} if ses is None else ses, el, None, None, {**low, **k})]
    for pct in (0, 0.4, 1, 19, 20, 20.0):
        eq(warns(pct=pct), [("bat", main.tr("warn.bat.title", pct=round(pct)))], f"{pct} %")
    for pct in (20.1, 21, 100, -1, -0.1, 100.1, 255, *none):
        eq(warns(pct=pct), [], f"{pct} %")
    for k in ("power_w", "now_wh"):
        for v in (0, 0.0, -0.1, -10, 10 ** 400, *none):
            eq(warns(**{k: v}), [], f"{k}: {v}")
        bare = {x: v for x, v in low.items() if x != k}
        eq(main._live_warnings({}, 300, None, None, bare), [], f"no {k}")
    eq(warns(now_wh=-0.2, power_w=-10), [], "neither is one, though they'd give minutes")
    eq(warns(power_w=5e-324), [], "nor hours without an end")
    eq(main._live_warnings({}, 300, None, None, {}), [], "no battery")
    eq(main._live_warnings({}, 300, None, None, {x: v for x, v in low.items() if x != "pct"}), [], "no charge")
    for status in ("Charging", "Full", "Not charging", "Unknown", None):
        eq(warns(status=status, pct=0), [], str(status))
    eq((warns(el=179, pct=0), len(warns(el=180, pct=0))), ([], 1), "from the third minute, as ever")
    ses = {}
    eq([warns(ses, **k) for k in ({"pct": -1}, {"pct": None}, {"power_w": -10}, {"now_wh": float("nan")})], [[]] * 4)
    eq(ses["warned"], [], "what says nothing doesn't use up the session's one")
    eq([len(warns(ses, pct=p)) for p in (0, 0, 5)], [1, 0, 0], "once a session")
    eq(main._live_warnings({}, 300, None, None, {**low, "pct": 0})[0]["body"], main.tr("warn.bat.body", left="1 min"), "0.2 Wh at 10 W")


@test
def live_fps_warning_kept_for_the_panel():
    main = import_main()
    bat = {"status": "Charging"}
    ses = {"target": 60}
    for f in (52, 50, 51, 49, 52, 51):
        out = main._live_warnings(ses, 600, f, 70, bat)
    eq([w["kind"] for w in out], ["fps"], "warned once, at the 6th sample")
    eq(ses["live_warn"], {"kind": "fps", "avg": 50.8, "target": 60, "fps": 45, "near": None}, "offers the stop below that it reaches")
    eq(main._live_warnings(ses, 630, 50, 70, bat), [], "once per session")
    ses = {"target": 60}
    for f in (29, 28, 27, 29, 28, 29):
        main._live_warnings(ses, 600, f, 70, bat)
    eq(ses["live_warn"]["fps"], None, "nothing to lower to below 30")
    ses = {"target": 40}
    for f in (31, 32, 33, 31, 32, 33):
        main._live_warnings(ses, 600, f, 70, bat)
    eq(ses["live_warn"]["fps"], 30, "40 → 30")
    for f, near in ((59.8, 60), (57, 60), (56.9, None), (60, None)):
        ses = {"target": 90}
        for _ in range(6):
            main._live_warnings(ses, 600, f, 70, bat)
        eq(ses["live_warn"]["near"], near, f"{f} FPS: the stop it only just misses")
        eq(ses["live_warn"]["fps"], 60 if f == 60 else 45, f"{f} FPS: the stop it does reach")
    ses = {"target": 60}
    for _ in range(6):
        main._live_warnings(ses, 600, 29.5, 70, bat)
    eq((ses["live_warn"]["near"], ses["live_warn"]["fps"]), (None, None), "29.5: no lower stop to explain")
    ses = {"target": 120, "cap": 60}
    for f in (60,) * 6:
        out = main._live_warnings(ses, 600, f, 70, bat)
    eq(out, [], "capped below the target: no FPS warning")
    ses = {"target": 60}
    for el in (180, 200, 210, 220, 230, 239):
        out = main._live_warnings(ses, el, 20, 70, bat)
    eq((out, ses.get("live_fps")), ([], None), "the warm-up is loading, not the game running badly")


@test
def what_the_live_warning_offers_goes_by_an_average():
    """Six readings at 40, or four at 30 and two at 60: the same offer. With "near" none of them may have been near that stop. And it's the average of when it was noticed: it stays,
    however the game goes on (how it's told: tests/frontend/panel_state.test.ts)"""
    main = import_main()
    for readings, avg, near, offer in (((30, 30, 30, 30, 60, 60), 40.0, None, 40), ((40,) * 6, 40.0, None, 40), ((37, 37, 37, 37, 60, 60), 44.7, 45, 40),
                                       ((44.951,) * 6, 45.0, 45, 40), ((44.97,) * 6, 45.0, 45, 40), ((45,) * 6, 45.0, None, 45)):  # (kept as 45 and near it: just under)
        ses = {"target": 60}
        for i, f in enumerate(readings):
            main._live_warnings(ses, 600 + 30 * i, f, 70, {})
        was = {"kind": "fps", "avg": avg, "target": 60, "fps": offer, "near": near}
        eq(ses["live_warn"], was, str(readings))
        for i in range(6):
            main._live_warnings(ses, 780 + 30 * i, 60, 70, {})
        eq(ses["live_warn"], was, f"{readings}, and then at 60")


@test
def with_no_stop_under_it_the_live_warning_offers_nothing():
    """20 of 30, by six readings at 20, or four at 12 and two at 36: there's no lower target"""
    main = import_main()
    for readings in ((12, 12, 12, 12, 36, 36), (20,) * 6):
        ses = {"target": 30}
        for i, f in enumerate(readings):
            main._live_warnings(ses, 600 + 30 * i, f, 70, {})
        eq(ses["live_warn"], {"kind": "fps", "avg": 20.0, "target": 30, "fps": None, "near": None}, str(readings))


@test
def the_live_fps_warning_takes_six_readings_in_a_row():
    """What was read before the console slept, or before the player left the game, isn't how it's running now.
    Nor is what was read with another FPS target or limit."""
    main = import_main()
    clock = {"played": 0.0, "asleep": 0.0}
    fake = types.SimpleNamespace(**{k: getattr(main.time, k) for k in dir(main.time) if not k.startswith("_")})
    fake.monotonic, fake.clock_gettime = lambda: clock["played"], lambda _: clock["played"] + clock["asleep"]
    now = {"target": 60, "cap": None}
    old = main.time, main._fps_now, main._game_fps, main._apu_temp, main._battery
    main.time, main._fps_now, main._game_fps, main._apu_temp, main._battery = fake, lambda a: now["cap"], lambda a, g: now["target"], lambda: 70, lambda: {"status": "Charging"}

    def play(*steps, start=600, target=60, cap=None):
        """steps: a reading (None: it couldn't be taken, or the player left meanwhile), {"away": looks at which the game wasn't on
        screen}, {"sleep": seconds}, or the "target" and "cap" from then on. As the panel does: 30 s, a reading of 4, and nothing is asked while it isn't on screen.
        → (at which of its readings it warned, the session)"""
        clock.update(played=float(start), asleep=0.0)
        now.update(target=target, cap=cap)
        p, warned, n = main.Plugin(), [], 0
        ses = {"target": target, "preset": "equilibrado", "m0": 0.0, "boot0": 0.0, "fps": []}
        p._sessions = {9: ses}
        for x in steps:
            if isinstance(x, dict):
                clock["played"] += 30 * x.get("away", 0)
                clock["asleep"] += x.get("sleep", 0)
                now.update({k: v for k, v in x.items() if k in now})
                continue
            clock["played"] += 34
            n += 1
            if x:
                asyncio.run(p.add_fps(9, x, x, 8, "gamescope"))
            warned += [n for w in asyncio.run(p.live_check(9, x)) if w["kind"] == "fps"]
        return warned, ses

    try:
        bad, hour = [50] * 5, {"sleep": 3600}
        eq(play(*bad, 50)[0], [6], "six in a row")
        for what, gone in (("asleep", [hour]), ("out of the game at one look", [{"away": 1}]), ("out for long", [{"away": 40}]),
                           ("left while it was being read", [None]), ("out, and asleep", [{"away": 2}, hour])):
            n = len([x for x in gone if x is None])
            eq(play(*bad, *gone, 50, 60, 60, 60, 60, 60, 60, 60)[0], [], f"{what}: one bad reading back isn't six")
            eq(play(*bad, *gone, *[60] * 9)[0], [], f"{what}: and it runs well")
            # and it does warn of what's so from then on: with six of its own, after the minute since it woke up if it slept
            eq(play(*bad, *gone, *[50] * 9)[0], [5 + n + (2 if hour in gone else 0) + 6], f"{what}: six bad ones back")
        eq(play(*[50] * 3, hour, *[50] * 3, hour, *[50] * 3)[0], [], "never six between one sleep and the next")
        eq(play(*bad, {"sleep": 3}, 50)[0], [6], "clocks a little apart aren't a sleep")
        eq(play(hour, *[50] * 12, start=100)[0], [10], "slept while it was loading: the fifth is the first past the warm-up")
        # the session keeps every reading, before and after, for its own verdict
        ses = play(*bad, hour, *bad)[1]
        eq([(x[0], x[5]) for x in ses["fps"]], [(50, 0)] * 5 + [(50, 3600)] * 5)
        # five at 40, as it was told to run; from then on it's asked for 60
        for what, was, then in (("target", {"target": 40}, {"target": 60}), ("limit off", {"cap": 40}, {"cap": None}), ("limit raised", {"cap": 40}, {"cap": 60}),
                                ("both", {"target": 40, "cap": 40}, {"target": 60, "cap": None})):
            eq(play(*[40] * 5, then, *[60] * 9, **was)[0], [], f"{what}: it runs at what it's asked for now")
            eq(play(*[40] * 5, then, *[50] * 5, **was)[0], [], f"{what}: five aren't six")
            warned, ses = play(*[40] * 5, then, *[50] * 20, **was)
            eq((warned, ses["live_warn"]["avg"]), ([5 + 6], 50), f"{what}: six bad ones, the first one after it counted, and it's said once")
            eq(play(*[40] * 5, then, None, *[50] * 6, **was)[0], [5 + 1 + 6], f"{what}: seen with no reading to go with it")
            eq(play(*[40] * 5, **was)[0] + play(*[40] * 20, **was)[0], [], f"{what}: with no change it's fine")
        eq(play(*[50] * 6, {"target": 90}, *[50] * 12)[0], [6], "once a session, whatever's changed after")
        eq(play(*[50] * 3, {"target": 60, "cap": None}, *[50] * 3)[0], [6], "set again to what it was: no change")
    finally:
        main.time, main._fps_now, main._game_fps, main._apu_temp, main._battery = old


@test
def a_reader_that_failed_isnt_a_reading_without_fps():
    """The reader's process is made up. One that ended badly, or said nothing, is an error, for the panel to go to the other reader; what it
    says with nothing on screen, or too little, is an answer, and goes as it came."""
    main = import_main()
    import json
    import subprocess
    real, now = subprocess.run, {}

    def run(cmd, **k):
        assert cmd[2] == str(main.FPSPROBE), cmd
        if isinstance(now["out"], Exception):
            raise now["out"]
        return subprocess.CompletedProcess(cmd, now["code"], now["out"], b"made up")

    def said(out, code=0):
        now.update(out=out, code=code)
        return asyncio.run(main.Plugin().sample_fps(9, 4))

    good = {"fps": 60.0, "low": 55.0, "frames": 240, "windows": [60.0] * 8}
    subprocess.run = run
    try:
        for out in (b"", b"\n", json.dumps(good).encode(), b'{"windows": []}', b"{"):
            for code in (1, 120, -9):
                r = said(out, code)
                assert r.get("error") and "windows" not in r, (out, code, r)
        for out in (b"", b"\n", b"{", b"\xff", subprocess.TimeoutExpired("made up", 12), OSError("made up")):
            r = said(out)
            assert r.get("error") and "windows" not in r, (out, r)
        for r in (good, {"fps": None, "low": None, "frames": 0, "windows": []}, {**good, "windows": [60.0] * 3}, {"error": "made up"}):
            eq(said(json.dumps(r).encode()), r, "as it came")
        said(b"", 1)
        eq(said(json.dumps(good).encode()), good, "the next one's own")
    finally:
        subprocess.run = real


@test
def the_live_card_goes_with_the_target_it_was_about():
    """Warned at 60, played at 40 for a while and back to 60: what it offered then isn't offered again."""
    main = import_main()
    now = {"target": 60, "cap": None}
    names = ("_fps_now", "_game_fps", "_apu_temp", "_battery", "_steam_or_saved")
    old = {k: getattr(main, k) for k in names}
    main._fps_now, main._game_fps, main._apu_temp = lambda a: now["cap"], lambda a, g: now["target"], lambda: 70
    main._battery, main._steam_or_saved = lambda: {"status": "Charging"}, lambda a, b: 15
    try:
        p = main.Plugin()
        ses = {"target": 60, "preset": "equilibrado", "m0": main.time.monotonic() - 600, "fps": []}
        p._sessions = {9: ses}

        def play(fps, n=6, **k):
            now.update(k)
            return [w["kind"] for _ in range(n) for w in asyncio.run(p.live_check(9, fps))]
        card = lambda: (p._live_info(9) or {}).get("fps")  # noqa: E731
        eq((play(40), card()), (["fps"], 40), "it's under 60: it offers 40")
        eq((play(40, cap=45), card()), ([], 40), "another limit, the same target: it's still about this one")
        eq((play(40, 1, target=40, cap=None), card()), ([], None), "another target")
        eq((play(40), card()), ([], None))
        eq((play(60, 1, target=60), card()), ([], None), "back at 60, and it gets there: nothing old is offered")
        eq((play(60), card()), ([], None))
        eq((play(40), card(), ses["warned"]), ([], None, ["fps"]), "and it was said already this session: not again")
    finally:
        for k, v in old.items():
            setattr(main, k, v)


@test
def heat_that_couldnt_be_shown_is_looked_at_again():
    """The panel had another game on screen as the warning arrived: it's said once back if it's still so, and the FPS one never again."""
    main = import_main()
    now = {"temp": main.LIVE_TEMP_C, "pct": main.LIVE_BAT_PCT}
    names = ("_fps_now", "_game_fps", "_apu_temp", "_battery")
    old = {k: getattr(main, k) for k in names}
    main._fps_now, main._game_fps, main._apu_temp = lambda a: None, lambda a, g: 60, lambda: now["temp"]
    main._battery = lambda: {"status": "Discharging", "power_w": 20, "now_wh": 10, "pct": now["pct"]}
    try:
        def begin():
            now.update(temp=main.LIVE_TEMP_C, pct=main.LIVE_BAT_PCT)
            p = main.Plugin()
            p._sessions = {9: {"target": 60, "preset": "equilibrado", "m0": main.time.monotonic() - 600, "fps": []}}
            look = lambda *unsaid: [w["kind"] for w in asyncio.run(p.live_check(9, 40, *unsaid))]  # noqa: E731
            eq([look() for _ in range(7)], [["bat"], [], [], ["temp"], [], ["fps"], []], "each one once, as ever")
            return p, look
        p, look = begin()
        eq([look([]), look(None), look(["made up", "fps"])], [[], [], []], "the FPS one isn't said again: the panel keeps it")
        eq([look(["temp"]), look([]), look(["bat"]), look()], [["temp"], [], ["bat"], []], "still hot: at once, and once")
        p, look = begin()
        now.update(temp=main.LIVE_TEMP_C - 1, pct=main.LIVE_BAT_PCT + 1)
        eq(look(["temp", "bat"]), [], "no longer so: nothing old is said")
        now.update(temp=main.LIVE_TEMP_C)
        eq([look([]) for _ in range(main.LIVE_TEMP_N)], [[]] * (main.LIVE_TEMP_N - 1) + [["temp"]], "hot again: with as many readings as ever")
        eq(asyncio.run(p.live_check(8, 40, ["temp"])), [], "a game without a session")
        p, look = begin()  # opened again, and something of the session before still comes with its first look
        p._sessions = {9: {"target": 60, "preset": "equilibrado", "m0": main.time.monotonic() - 600, "fps": []}}
        now.update(pct=main.LIVE_BAT_PCT + 1)
        eq([look(["temp", "bat"])] + [look([]) for _ in range(main.LIVE_TEMP_N)], [[]] * (main.LIVE_TEMP_N - 1) + [["temp"], []], "the new one warns by its own readings, once")
    finally:
        for k, v in old.items():
            setattr(main, k, v)


@test
def heat_warns_of_checks_in_a_row_only():
    """Four of them: one that couldn't be read, one that's missing in between or the console asleep, and it's counted again, from that very reading on."""
    main = import_main()
    hot, n, gap = main.LIVE_TEMP_C, main.LIVE_TEMP_N, main.performance.LIVE_GAP_S
    slept, old = {"s": 0.0}, (main._asleep, main._fps_now, main._game_fps, main._apu_temp, main._battery, main._played)
    main._asleep = lambda ses: slept["s"]

    def play(*steps, start=300, step=30, ses=None, fps=None, bat=None):
        """steps: a temperature, None (it can't be read), {"away": seconds more until the next check} or {"sleep": seconds}. → at which checks it warned of each"""
        slept["s"], el, k, out = 0.0, start - step, 0, {}
        ses = {"target": 60} if ses is None else ses
        for x in steps:
            if isinstance(x, dict):
                el, slept["s"] = el + x.get("away", 0), slept["s"] + x.get("sleep", 0)
                continue
            el, k = el + step, k + 1
            for w in main._live_warnings(ses, el, fps, x, bat or {}):
                out.setdefault(w["kind"], []).append(k)
        return out

    try:
        # in a row
        eq(play(*[hot] * 12), {"temp": [n]}, "the fourth, and once a session")
        eq(play(*[hot] * n, step=gap - 1), {"temp": [n]}, "far apart, but none missing")
        eq(play(*[hot] * (n - 1)), {}, "three aren't four")
        eq(play(*[hot] * (n - 1), hot - 1, *[hot] * n), {"temp": [n + n]}, "a cool one in between, as ever")
        eq(play(*[hot] * n, {"sleep": main.performance.SLEEP_JUMP_S - 1}), {"temp": [n]})
        eq(play(hot, hot, {"sleep": main.performance.SLEEP_JUMP_S - 1}, hot, hot), {"temp": [n]}, "clocks a little apart aren't a sleep")
        eq(play(*[hot] * 12, start=0), {"temp": [6 + n]}, "loading doesn't count, as ever")
        # broken, wherever it's broken: what was before doesn't count, and the first one after does
        for what, broken, lost in (("couldn't be read", [None], 1), ("couldn't be read for long", [None] * 5, 5), ("one missing", [{"away": gap - 30}], 0), ("away for long", [{"away": 570}], 0),
                                   ("asleep", [{"sleep": 300}], 0), ("asleep a moment", [{"sleep": main.performance.SLEEP_JUMP_S}], 0), ("asleep and not read", [{"sleep": 300}, None], 1),
                                   ("away and asleep", [{"away": 570, "sleep": 300}], 0)):
            for before in range(1, n):
                eq(play(*[hot] * before, *broken, *[hot] * (n - 1)), {}, f"{what}, after {before}: three since")
                eq(play(*[hot] * before, *broken, *[hot] * 9), {"temp": [before + lost + n]}, f"{what}, after {before}: the fourth since")
                eq(play(*[hot] * before, *broken, hot, *broken, *[hot] * n), {"temp": [before + lost + 1 + lost + n]}, f"{what}, after {before}: twice")
            eq(play(*[hot] * n, *broken, *[hot] * 9), {"temp": [n]}, f"{what}, once said: not again")
        eq(play(*[hot] * (n - 1), None, *[hot] * n, step=gap // 3), {"temp": [n + n]}, "one that couldn't be read breaks it on its own, with the ones around it close together")
        # the others go as they went
        low = {"status": "Discharging", "power_w": 20, "now_wh": 10, "pct": main.LIVE_BAT_PCT}
        eq(play(*[None] * 12, start=600, fps=40, bat=low), {"bat": [1], "fps": [main.performance.LIVE_READINGS]}, "no temperature: the FPS and battery ones don't mind")
        eq(play(None, hot, None, hot, None, *[hot] * 5, start=600, fps=40, bat=low), {"bat": [1], "fps": [main.performance.LIVE_READINGS], "temp": [5 + n]})

        # one that couldn't be shown: at once if it's still so at the next check, and by its own four if there's been a break since. Never lost
        at, now = {"el": 600}, {"temp": hot}
        main._fps_now, main._game_fps, main._apu_temp, main._battery, main._played = lambda a: None, lambda a, g: 60, lambda: now["temp"], lambda: {}, lambda ses: at["el"]

        def look(after, *unsaid):
            at["el"] += after
            return [w["kind"] for w in asyncio.run(p.live_check(9, None, *unsaid))]
        for after, temps, then in ((30, [hot] * 5, [1]), (gap, [hot] * 6, [n]), (900, [hot] * 6, [n]), (30, [None] + [hot] * 6, [1 + n]), (900, [hot - 1] * 6, [])):
            p, at["el"], now["temp"], slept["s"] = main.Plugin(), 600, hot, 0.0
            p._sessions = {9: {"target": 60, "preset": "equilibrado", "m0": 0.0, "fps": []}}
            eq([look(30) for _ in range(n)], [[]] * (n - 1) + [["temp"]])
            said = []
            for k, x in enumerate(temps):
                now["temp"] = x
                said += [k + 1] * len(look(after if k == 0 else 30, *([["temp"]] if k == 0 else [])))
            eq(said, then, f"unsaid, {after} s later, {temps}")
    finally:
        main._asleep, main._fps_now, main._game_fps, main._apu_temp, main._battery, main._played = old


@test
def a_target_changed_between_two_looks_is_seen():
    """The panel, or the slider, knows of another target before the next reading: back at the first, nothing from before is left."""
    main = import_main()
    a, auto = 9, 60
    names = ("_fps_now", "_auto_fps", "_apu_temp", "_battery", "_steam_or_saved")
    old = {k: getattr(main, k) for k in names}
    main._fps_now, main._auto_fps, main._apu_temp = lambda _: None, lambda _, g: (auto, "priority"), lambda: 70
    main._battery, main._steam_or_saved = lambda: {"status": "Charging"}, lambda a, b: 15
    p = main.Plugin()
    put = lambda t: main._set_last(a, fps_target=t)  # noqa: E731  (by another way than the slider: only who looks knows)
    turn = lambda t: asyncio.run(p.set_fps_target(a, t))  # noqa: E731
    card = lambda: (p._live_info(a) or {}).get("fps")  # noqa: E731

    def play(fps, n=6):
        return [w["kind"] for _ in range(n) for w in asyncio.run(p.live_check(a, fps))]

    def begin(target=60):
        put(target)
        p._sessions = {a: {"target": 60, "preset": "equilibrado", "m0": main.time.monotonic() - 600, "fps": []}}
        return p._sessions[a]
    try:
        for there, back in ((40, 60), (40, None)):  # (None: Automatic, that is 60 here)
            for how, change, look in (("the panel looked", put, True), ("the slider", turn, False), ("both", turn, True)):
                ses, what = begin(), f"{how}, {there} and {back}"
                eq((play(40), card()), (["fps"], 40), what)
                change(there)
                if look:
                    eq(card(), None, what)
                eq(ses["target"], 60, f"{what}: what the session's own verdict goes by isn't touched")
                change(back)
                eq(card(), None, f"{what}: nothing old is offered")
                eq((play(60), card(), ses["warned"]), ([], None, ["fps"]), f"{what}: nor once it's read again")
                eq((play(40), card()), ([], None), f"{what}: and it was said already")
                # with five and no card yet, those from before don't count
                if change is turn:
                    ses = begin()
                    eq(play(40, 5), [])
                    change(there)
                    change(back)
                    eq((play(40, 5), play(40, 1), card()), ([], ["fps"], 40), f"{what}: six of its own")
        # the same number, however it's said, is no change
        for first, same in ((60, 60), (60, None), (None, 60), (None, None)):
            ses = begin(first)
            eq(play(40, 5), [])
            turn(same)
            eq((play(40, 1), card()), (["fps"], 40), f"{first} → {same}: the five count")
            turn(same)
            eq(card(), 40, f"{first} → {same}: and its card stays")
        p._sessions = {}
        eq((turn(40), main._fps_user(a)), (True, 40), "with no game open it's saved all the same")
        begin()
        play(60, 1)
        main._auto_fps = None  # can't be worked out
        eq((turn(None), main._fps_user(a)), (True, None), "nor does a warning keep a target from being saved")
    finally:
        put(None)
        for k, v in old.items():
            setattr(main, k, v)


@test
def a_limit_changed_between_two_looks_is_seen():
    """The session notes another FPS limit, and the one before again, between two readings: those from before don't count."""
    main = import_main()
    a = 9
    cap = {"now": None}
    names = ("_fps_now", "_game_fps", "_apu_temp", "_battery", "_steam_or_saved")
    old = {k: getattr(main, k) for k in names}
    main._fps_now, main._game_fps, main._apu_temp = lambda _: cap["now"], lambda _, g: 60, lambda: 70
    main._battery, main._steam_or_saved = lambda: {"status": "Charging"}, lambda a, b: 15
    p = main.Plugin()
    card = lambda: (p._live_info(a) or {}).get("fps")  # noqa: E731

    def note(*limits):
        for x in limits:
            p._note_ctx(a, fps_limit=x)

    def play(fps, n=6):
        return [w["kind"] for _ in range(n) for w in asyncio.run(p.live_check(a, fps))]

    def begin(limit, known=True):
        cap["now"] = limit or None
        p._sessions = {a: {"target": 60, "preset": "equilibrado", "m0": main.time.monotonic() - 600, "fps": []}}
        if known:
            note(limit)
        return p._sessions[a]
    try:
        for limit in (60, 0):  # (0: none)
            what = f"{limit} → 40 → {limit}"
            ses = begin(limit)
            eq(play(40, 5), [], what)
            note(40, limit)
            eq((play(60, 1), ses["varied"], ses["seen"]["fps_limit"]), ([], ["fps_limit"], limit), f"{what}: one at 60 isn't a dip, and the session still knows it changed")
            eq((play(40, 4), play(40, 1)), ([], ["fps"]), f"{what}: it does warn of what's so from then on, that one and five more")
            # the first one after it counts
            begin(limit)
            play(40, 5)
            note(40, limit)
            eq((play(40, 5), play(40, 1), card()), ([], ["fps"], 40), f"{what}: six of its own")
            # the card is about the target, that's the same, and it's said once
            note(40, limit)
            eq((card(), play(40), p._sessions[a]["warned"]), (40, [], ["fps"]), what)
            # the same said again, or not known, is no change
            for same in ((limit,), (limit, limit), (None,), (None, limit, None)):
                ses = begin(limit)
                play(40, 5)
                note(*same)
                eq((play(40, 1), ses.get("varied")), (["fps"], None), f"{limit}, then {same}: the five count")
        # Steam's word of a limit that a reading had already gone by: it isn't another change
        begin(60)
        play(40, 2)
        cap["now"] = 90
        play(40, 5)
        note(90)
        eq(play(40, 1), ["fps"], "told late: the five with it count")
        # nothing was known of it: the first value is only noted
        ses = begin(0, known=False)
        play(40, 5)
        note(60)
        eq((play(40, 1), ses.get("varied")), (["fps"], None), "a first value")
        ses = begin(60)
        play(40, 5)
        for w in (15, 17, 15):
            p._note_ctx(a, watts=w)
        eq((play(40, 1), ses["varied"]), (["fps"], ["watts"]), "another power limit is none of its business")
        # no limit, whether it's said as 0 or as nothing
        begin(0)
        play(40, 3)
        cap["now"] = 0
        play(40, 2)
        cap["now"] = None
        eq(play(40, 1), ["fps"], "0 and none are the same")
        # the game's own profile turned off by the player, and whatever limit everybody's has, for a while
        ses = begin(0)
        play(40, 5)
        eq(asyncio.run(p.steam_written(a, '{"player": true, "off": true, "own": false, "profile": true}')), True)
        eq((play(60, 1), "fps_limit" in ses["varied"]), ([], True), "Steam's shared profile")
        p._sessions = {}
        note(40)  # no game open: nothing to note
    finally:
        for k, v in old.items():
            setattr(main, k, v)


@test
def measure_tab_groups_by_priority_and_fps():
    main = import_main()
    auto = main._goal_fps("equilibrado")
    lst = [
        {"preset": "equilibrado", "min": 10, "fps": 60, "w": 26, "at": "2026-12-17 22:37", "target": auto, "bat": 8},
        {"preset": "equilibrado", "min": 10, "fps": 45, "w": 28, "at": "2026-12-15 09:30"},  # old: no target
        {"preset": "equilibrado", "min": 20, "fps": 40, "w": 20, "at": "2026-12-16 10:00", "target": 40},
        {"preset": "bateria", "min": 10, "fps": 40, "w": 12, "at": "2026-12-16 11:00", "target": 40},
        {"preset": "rendimiento", "min": 10, "fps": 50, "w": 12, "at": "2026-12-14 11:00", "target": 40},
    ]
    g = main._session_group(lst, "equilibrado", auto)
    eq((g["n"], g["min"], g["fps"], g["w"]), (2, 20, 52.5, 27.0), "same priority and FPS, minutes-weighted")
    eq([r["at"][:10] for r in g["rows"]], ["2026-12-15", "2026-12-17"], "oldest first")
    eq(g["pct_h"], 48.0, "8 % in 10 min on battery: 48 %/h, about 2 h on a full charge")
    eq(main._session_group(lst, "bateria", 40)["n"], 2, "Performance sessions count as Battery")
    eq(main._session_group(lst, "calidad", 60)["n"], 0)
    ses = {"fps": [[50, 40, 4, 100], [58, 47, 4, 300], [60, 50, 4, 330], [59, 48, 4, 360]], "apu_s": 52.0, "apu_n": 2, "t_max": 82.4}
    st = main._live_stats(ses)
    eq((st["fps"], st["low"], st["w"], st["tmax"]), (59, 47, 26.0, 82), "warm-up samples left out")


@test
def the_list_of_untouched_settings():
    main = import_main()
    cfg = {"Raytracing": '"0"', "Shadows": "High", "ShadowQuality": "2", "[A]/FogQuality": "1", "ViewDistance": "3"}
    spec = {"format": "kv", "file": "a.txt", "keys": list(cfg)}
    prof = {"capture": spec, "presets": {"equilibrado": {"files": [{"key": "Raytracing", "value": "0"}]}}}
    old = main._load_profile, main._read_values, main._learn_plan
    main._load_profile, main._read_values = lambda a: prof, lambda a, sp: dict(cfg)
    try:
        t = main._optimal_table(1, "equilibrado", learned=False)
        labels = [u["label"] for u in t["untouched"]]
        eq(len(set(labels)), len(labels), "no repeated names")
        eq("Trazado de rayos" in labels, False, "the profile sets it: it is in the table")
        eq(set(labels) & {r["label"] for r in t["rows"]}, set(), "not in the table and the list")
        eq("Distancia de visión" in labels, True)
        main._learn_plan = lambda a: {"ok": False}
        eq(main._graphics_manual(1, prof), False, "it has something to write")
        eq(main._graphics_manual(1, {"capture": spec, "presets": {"calidad": {}}}), True)
        eq(main._graphics_manual(1, {"presets": {}}), False, "settings not found yet")
        main._learn_plan = lambda a: {"ok": True, "words": ["Low"]}
        eq(main._graphics_manual(1, {"capture": spec}), False, "can be learned")
    finally:
        main._load_profile, main._read_values, main._learn_plan = old


@test
def writers_keep_the_files_quotes():
    """Diablo IV writes Key "1": a bare 1 is dropped and the game puts its own default back."""
    main = import_main()
    eq(main._set_kv('LowFX "0"\nFSR2 "3"\n', "LowFX", "1"), 'LowFX "1"\nFSR2 "3"\n', "quoted")
    eq(main._set_kv('LowFX "0"\n', "LowFX", '"1"'), 'LowFX "1"\n', "already quoted")
    eq(main._set_kv('LowFX 0\n', "LowFX", '"1"'), 'LowFX "1"\n', "repairs a bare value")
    eq(main._set_kv("A '1'\n", "A", '"2"'), 'A "2"\n', "no nested quotes")
    eq(main._set_kv("r_vsync off\n", "r_vsync", "on"), "r_vsync on\n", "unquoted stays unquoted")
    eq(main._set_kv('K "10"  \n', "K", "2"), 'K "2"   \n', "fixed width")
    eq(main._set_ini('[G]\nA="1"\nB=1\n', "G/A", "2"), '[G]\nA="2"\nB=1\n', "ini quoted")
    eq(main._set_ini('[G]\nA="1"\nB=1\n', "G/B", "2"), '[G]\nA="1"\nB=2\n', "ini unquoted")


@test
def a_generated_profile_never_hides_a_checked_one():
    import json
    main = import_main()
    bundled, own = TMP / "bundled", TMP / "own"
    old = main.PROFILES_DIR, main.USER_PROFILES_DIR
    main.PROFILES_DIR, main.USER_PROFILES_DIR = bundled, own
    files = {"calidad": {"files": [{"key": "A", "value": "1"}]}}

    def put(d, **kw):
        d.mkdir(exist_ok=True)
        (d / "7.json").write_text(json.dumps({"presets": files, "adapter_verified": True, **kw}))
        return None

    try:
        put(bundled, mapping_verified="menu")
        put(own, research={"by": "x"})
        eq(main._read_profile_file(7)["_source"], "incluido", "generated over checked")
        put(bundled, menu_check="menu")
        eq(main._read_profile_file(7)["_source"], "incluido", "checked in the menu, older field")
        put(own)
        eq(main._read_profile_file(7)["_source"], "usuario", "the player's own profile still wins")
        put(own, research={"by": "x"})
        put(bundled)
        eq(main._read_profile_file(7)["_source"], "usuario", "bundled not checked")
        put(bundled, mapping_verified="menu", presets={"calidad": {}})
        eq(main._read_profile_file(7)["_source"], "usuario", "bundled without settings")
    finally:
        main.PROFILES_DIR, main.USER_PROFILES_DIR = old


def run():
    failed = 0
    for fn in TESTS:
        try:
            fn()
            print(f"ok    {fn.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {fn.__name__}")
            traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
