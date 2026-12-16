"""Checking that the game keeps the graphics SweetSpot wrote (advisor/keeper.py) and the automatic profile's
number-scale rule. Plain script (no pytest needed):  python3 tests/test_keeper.py
"""
import os
import sys
import tempfile
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "py_modules"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixtures  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="sweetspot-keeper-"))
os.environ["SWEETSPOT_SYSROOT"] = str(fixtures.build("rog_ally_x", TMP / "rog_ally_x"))

from advisor import autoprofile, keeper  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def same(a, b):
    a, b = str(a).strip().strip('"'), str(b).strip().strip('"')
    if a == b:
        return True
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return a.lower() == b.lower()


CHANGES = [{"file": "f.ini", "format": "ini", "key": k, "value": v, "label": k}
           for k, v in (("Shadows", 1), ("Textures", 1), ("Fps", "45.000000"), ("Blur", "False"))]


@test
def compare_by_meaning():
    now = {"Shadows": "1", "Textures": "2", "Fps": "45", "Blur": None}
    rows = keeper.compare(CHANGES, lambda c: now[c["key"]], same)
    kept = {r["key"]: r["kept"] for r in rows}
    assert kept == {"Shadows": True, "Textures": False, "Fps": True, "Blur": False}, kept


@test
def compare_survives_a_failing_reader():
    def read(c):
        raise ValueError("broken file")
    rows = keeper.compare(CHANGES[:1], read, same)
    assert rows[0]["now"] is None and not rows[0]["kept"]


@test
def classify_by_timing():
    rows = [{"key": k, "kept": k == "A"} for k in ("A", "B", "C", "D", "E")]
    t0 = 1000.0
    first = {"B": "pre", "C": t0 + 10, "D": t0 + 240}  # E: changed on exit (never seen while running)
    s = keeper.classify(rows, first, t0)
    got = {k: [r["key"] for r in v] for k, v in s.items()}
    assert got == {"kept": ["A"], "outside": ["B"], "game": ["C"], "menu": ["D", "E"]}, got


@test
def classify_without_session_start_blames_nobody_but_the_menu():
    rows = [{"key": "A", "kept": False}]
    assert [r["key"] for r in keeper.classify(rows, {"A": 5.0}, None)["menu"]] == ["A"]


@test
def spider_man_case_menu_change_four_minutes_in():
    """Dec 15: the player rewrote 5 settings in the menu 4 minutes after launch: not the game's doing."""
    rows = [{"key": k, "kept": False} for k in ("CrowdDetail", "TextureQuality")]
    s = keeper.classify(rows, {"CrowdDetail": 258.0, "TextureQuality": 258.0}, 0.0)
    assert not s["game"] and len(s["menu"]) == 2


@test
def confidence_levels():
    assert keeper.confidence(None) == "estimated"
    assert keeper.confidence({"presets": {}}, "equilibrado") == "estimated"
    assert keeper.confidence({"presets": {"equilibrado": {"captured_at": "x"}}}, "equilibrado") == "learned"
    assert keeper.confidence({"checked": {"device": "steam_deck"}, "presets": {}}, "equilibrado") == "checked"


@test
def seen_values_and_range():
    seen = {}
    assert keeper.remember_seen(seen, {"Q": "dword:00000002", "W": "Low"})
    assert not keeper.remember_seen(seen, {"Q": "dword:00000002"})
    assert keeper.known_range(seen, "Q") is None  # one value: no range yet
    keeper.remember_seen(seen, {"Q": "dword:00000000"})
    assert keeper.known_range(seen, "Q") == (0, 2)
    assert keeper.known_range(seen, "W") is None
    for i in range(30):
        keeper.remember_seen(seen, {"N": str(i)})
    assert len(seen["N"]) == keeper.SEEN_MAX


SPEC = {"file": "f.ini", "format": "ini", "keys": ["ShadowQuality", "TextureQuality", "MotionBlur", "VSync"]}
BASE = {"ShadowQuality": "3", "TextureQuality": "2", "MotionBlur": "1", "VSync": "1"}


@test
def autoprofile_leaves_unknown_number_scales_alone():
    files, _ = autoprofile.build(SPEC, BASE, "equilibrado")
    keys = {f["key"] for f in files}
    assert "ShadowQuality" not in keys and "TextureQuality" not in keys, keys
    assert {"MotionBlur", "VSync"} <= keys, keys  # on/off toggles are still set


@test
def autoprofile_never_guesses_a_number_scale_direction():
    """The range seen doesn't say whether 0 is Low or High (0 is the best quality in some games)."""
    files, _ = autoprofile.build(SPEC, BASE, "bateria", {"ShadowQuality": ["3", "0"]})
    assert "ShadowQuality" not in {f["key"] for f in files}


@test
def autoprofile_uses_a_scale_learned_from_the_games_presets():
    """Once the game's own Low and High are known, a bare number gets its optimal value (shadows lowest on Battery,
    textures at the game's High)."""
    from advisor import optimal
    snaps = {"Low": {"ShadowQuality": "0", "TextureQuality": "0"}, "High": {"ShadowQuality": "2", "TextureQuality": "2"}}
    files, settings = autoprofile.build(SPEC, BASE, "bateria", {}, optimal.scale_from_presets(snaps))
    vals = {f["key"]: f["value"] for f in files}
    assert vals.get("ShadowQuality") in (0, "0"), vals
    assert vals.get("TextureQuality") in (2, "2"), vals


@test
def fine_tuning_puts_the_games_preset_on_custom():
    """With learned scales, the game's own preset is written as its Custom value (if seen), never lowered to Low:
    the game would expand Low over the fine-tuned settings at launch."""
    from advisor import optimal
    spec = {**SPEC, "keys": SPEC["keys"] + ["GraphicsPreset"]}
    base = {**BASE, "GraphicsPreset": "High"}
    snaps = {"Low": {"ShadowQuality": "0"}, "High": {"ShadowQuality": "2"}}
    sc = optimal.scale_from_presets(snaps)
    files, _ = autoprofile.build(spec, base, "bateria", {"GraphicsPreset": ["High", "Custom"]}, sc)
    assert {f["key"]: f["value"] for f in files}.get("GraphicsPreset") == "Custom"
    files, _ = autoprofile.build(spec, base, "bateria", {"GraphicsPreset": ["High"]}, sc)
    assert "GraphicsPreset" not in {f["key"] for f in files}



@test
def learned_booleans_are_written_as_words():
    """A True/False setting learned from presets is written True/False, never 0/1 (Unity's bool.Parse fails)."""
    from advisor import optimal
    spec = {"file": "f.ini", "format": "ini", "keys": ["DynamicShadows"]}
    sc = optimal.scale_from_presets({"Low": {"DynamicShadows": "False"}, "High": {"DynamicShadows": "True"}})
    files, _ = autoprofile.build(spec, {"DynamicShadows": "True"}, "bateria", {}, sc)
    assert {f["key"]: f["value"] for f in files}["DynamicShadows"] == "False"


@test
def a_quality_level_setting_is_not_the_preset():
    from advisor import optimal
    spec = {"file": "f.ini", "format": "ini", "keys": ["ShadowQualityLevel"]}
    sc = optimal.scale_from_presets({"Low": {"ShadowQualityLevel": "0"}, "High": {"ShadowQualityLevel": "2"}})
    files, _ = autoprofile.build(spec, {"ShadowQualityLevel": "2"}, "bateria", {"ShadowQualityLevel": ["Custom"]}, sc)
    assert {f["key"]: f["value"] for f in files}.get("ShadowQualityLevel") in (0, "0")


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
