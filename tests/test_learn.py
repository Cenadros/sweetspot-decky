"""Learning from sessions: python3 tests/test_learn.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import learn, optimal, performance  # noqa: E402

ok = fail = 0


def check(name, got, want):
    global ok, fail
    if got == want:
        ok += 1
    else:
        fail += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def C(fps, gpu, w, low=0.95, source="gamescope", **k):
    """A session of ten readings at 40 FPS of target, as smooth as low says."""
    perf = performance.judge([[fps, fps * low, 8, 240 + 30 * i, source, 0] for i in range(10)], 40)
    return learn.classify({"fps": fps, "gpu": gpu, "w": w, "perf": perf, **k}, 40, 12, 30)



check("missed, whole power limit", C(34, 95, 11.8), "power")
check("missed, GPU busy", C(34, 95, 8), "gpu")
check("far below", C(28, 98, 8), "gpu_far")
check("missed, GPU idle: not known", C(34, 50, 8), "unclear")
check("missed, at the limit but too hot for more", C(34, 95, 11.8, temp=95), "gpu")
check("nearly", C(37, 95, 11.8), "near")
check("stutters", C(40, 55, 7, low=0.5), "unstable")
check("stability unknown", C(40, 55, 7, source="panel"), "reached")
check("no GPU reading, held", C(40, None, 7), None)
check("no GPU reading, stutters", C(40, None, 7, low=0.5), "unstable")
check("spare", C(40, 55, 7), "spare")
check("settled band", C(40, 80, 9), "ok")
check("no target", learn.classify({"fps": 40, "gpu": 50}, None, 12, 30), None)
check("power at the device's top: GPU", learn.classify({"fps": 34, "gpu": 95, "w": 29.5}, 40, 30, 30), "gpu")

rows = [{"key": "shadows", "category": "shadows", "lowest": True, "highest": False},
        {"key": "crowd", "category": "detail", "lowest": False, "highest": False},
        {"key": "vsync", "category": "vsync", "lowest": True, "highest": False},
        {"key": "tex", "category": "textures", "lowest": False, "highest": True}]
ctx = {"limit": 12, "min_w": 7, "max_w": 30, "step_w": 2, "rows": rows, "fps_lower": 30}
D = lambda kinds, **kw: learn.decide(kinds, {**ctx, **kw})
check("one session: nothing", D(["gpu"]), None)
check("two disagree: nothing", D(["gpu", "spare"]), None)
check("power up", D(["power", "power"]), {"kind": "power", "watts": 14})
check("gpu: most expensive not at lowest", D(["gpu", "gpu"]), {"kind": "gfx", "key": "crowd", "steps": -1})
check("far twice: two steps", D(["gpu_far", "gpu_far"]), {"kind": "gfx", "key": "crowd", "steps": -2})
check("gpu and far agree, one step", D(["gpu", "gpu_far"]), {"kind": "gfx", "key": "crowd", "steps": -1})
low = [dict(r, lowest=True) for r in rows]
check("all lowest: power up", D(["gpu", "gpu"], rows=low), {"kind": "power", "watts": 14})
check("all lowest, top power: can't reach", D(["gpu", "gpu"], rows=low, limit=30), {"kind": "cant_reach", "fps": 30})
check("cause pending", D(["unclear", "unclear"]), {"kind": "cause_pending"})
for k in ("near", "unstable", "reached"):
    check(f"{k}: nothing to change, nothing to save", [D([k] * n, priority=p) for n in (1, 2, 3, 5)
                                                       for p in ("bateria", "equilibrado", "calidad")], [None] * 12)
BACK = {"kind": "power", "watts": 14, "undo_lower": True}
for a, b in (("near", "near"), ("unstable", "near"), ("unclear", "gpu"), ("power", "unstable")):
    check(f"{a}, {b} after fewer watts: back up", D([a, b], last_lowered=14), BACK)
check("back up without energy evidence", D(["near", "near"], last_lowered=14, power=False), BACK)
check("one bad session: not yet", D(["ok", "near"], last_lowered=14), None)
check("nothing lowered below this limit", D(["near", "near"], last_lowered=12), None)
check("the limit isn't known", D(["near", "near"], last_lowered=14, limit=None), None)
check("the latest spend goes back first", D(["near", "near"], last_lowered=14, last_raised="crowd", undo_first="watts"), BACK)
check("the latest spend goes back first (graphics)", D(["near", "near"], last_lowered=14, last_raised="crowd",
      undo_first="gfx"), {"kind": "gfx", "key": "crowd", "steps": -1, "undo_raise": True})
check("spare, at the lowest that held", D(["spare", "spare"], floor=12, priority="bateria"), None)
check("spare, one step only down to it", D(["spare", "spare"], floor=11, priority="bateria"), {"kind": "power", "watts": 11})
check("settled no longer", [learn.broke(x) for x in ([], ["near"], ["ok", "near"], ["near", "ok"], ["near", None, "gpu"],
      ["unstable", "unstable"], ["reached", "reached"])], [False, False, False, False, True, True, False])
check("spare: power down", D(["spare", "spare"]), {"kind": "power", "watts": 10})
check("spare at the lowest power: cheapest visible up", D(["spare", "spare"], limit=7),
      {"kind": "gfx", "key": "crowd", "steps": 1})
check("Balanced, spare: graphics up first", D(["spare", "spare"], priority="equilibrado"),
      {"kind": "gfx", "key": "crowd", "steps": 1})
check("Image at its ceiling: then fewer watts", D(["spare", "spare"], priority="calidad",
      rows=[dict(r, cap=True) for r in rows]), {"kind": "power", "watts": 10})
check("Battery, spare: watts first", D(["spare", "spare"], priority="bateria"), {"kind": "power", "watts": 10})
check("missed: the last raise goes back first", D(["gpu", "gpu"], priority="calidad", last_raised="shadows"),
      {"kind": "gfx", "key": "shadows", "steps": -1, "undo_raise": True})
check("missed on power: the raise goes back before more watts", D(["power", "power"], last_raised="crowd"),
      {"kind": "gfx", "key": "crowd", "steps": -1, "undo_raise": True})
check("Battery at the lowest watts: no graphics raise", D(["spare", "spare"], priority="bateria", limit=7), None)
check("settled", D(["ok", "ok", "ok"]), {"kind": "settled"})
check("ok twice: nothing", D(["ok", "ok"]), None)
check("check: one session", learn.check_step(33.5, [33.0]), None)
check("check: no gain", learn.check_step(33.5, [33.4, 33.9]), "fail")
check("check: under 6 %", learn.check_step(40, [42, 42.2]), "fail")
check("check: 6 % or more", learn.check_step(40, [42.4, 42.4]), "pass")
check("check: last two only", learn.check_step(40, [30, 43, 43]), "pass")

# U2: without energy evidence the watts stay, and "can't reach" isn't said while more watts might reach it
low = [{"key": "shadows", "category": "shadows", "lowest": True, "highest": True}]
PW = {"limit": 15, "min_w": 7, "max_w": 30, "step_w": 1, "rows": low, "fps_lower": 37}
check("no energy evidence: spare keeps the watts", learn.decide(["spare", "spare"], {**PW, "power": False,
      "priority": "bateria"}), None)
check("energy evidence: spare lowers them", learn.decide(["spare", "spare"], {**PW, "priority": "bateria"}),
      {"kind": "power", "watts": 14})
check("no energy evidence: GPU at its lowest waits", learn.decide(["gpu", "gpu"], {**PW, "power": False}), None)
check("no energy evidence: power-limited waits", learn.decide(["power", "power"], {**PW, "power": False}), None)
check("at the device's top: can't reach", learn.decide(["gpu", "gpu"], {**PW, "limit": 30, "power": False}),
      {"kind": "cant_reach", "fps": 37})

S = {"kind": "scale", "order": ["0", "1", "2", "3"], "source": "presets"}
check("scale down", optimal.shift(S, 2, -1), 1)
check("scale floor", optimal.shift(S, 0, -1), 0)
check("scale text", optimal.shift(S, "3", -2), "1")
check("toggle off", optimal.shift({"kind": "toggle"}, "True", -1), "False")
check("toggle stays", optimal.shift({"kind": "toggle"}, "False", -1), "False")
check("words up", optimal.shift({"kind": "words"}, "Low", 1), "Medium")
check("words never below Low", optimal.shift({"kind": "words"}, "Low", -1), "Low")
check("unknown value", optimal.shift(S, "9", -1), None)

print(f"{ok}/{ok + fail} passed")
sys.exit(1 if fail else 0)
