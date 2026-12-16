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
def autoprofile_lowers_a_number_scale_once_its_range_was_seen():
    seen = {"ShadowQuality": ["3", "0"]}
    files, _ = autoprofile.build(SPEC, BASE, "equilibrado", seen)
    vals = {f["key"]: f["value"] for f in files}
    assert vals.get("ShadowQuality") == "1", vals  # lowest seen + 1 for Balanced
    assert "TextureQuality" not in vals
    files, _ = autoprofile.build(SPEC, BASE, "bateria", {"ShadowQuality": ["3", "1"]})
    assert {f["key"]: f["value"] for f in files}["ShadowQuality"] == "1"  # never below the lowest seen
    files, _ = autoprofile.build(SPEC, BASE, "calidad", seen)
    assert {f["key"]: f["value"] for f in files}["ShadowQuality"] == "3"  # Quality keeps the original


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
