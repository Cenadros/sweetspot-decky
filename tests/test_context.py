"""What a verification is tied to (plan block 03), one dimension at a time: two sessions alike but for that one mustn't
confirm each other. Pure: made-up records, no files, no games, no processes. Usage: python3 tests/test_context.py
GAPS: what the code still lets through, known and said. One that closes makes its test fail until it's taken off the list:
nothing here is green by being ignored. (Device, screen, resolution and unknown builds were on it before block 03.)
A resolution nobody can read is told from every known one, and goes with others that aren't known either: most games'
files don't say it, and asking for it would leave them with nothing ever verified."""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import evidence as E  # noqa: E402

CTX = {"goal": "bateria", "target": 46, "fps_limit": {"value": 46, "source": "confirmed"}, "plugged": False,
       "power": {"source": "steam", "limit": 15, "pending": False}, "watts_on": 15,
       "gfx": {"state": "confirmed", "print": "abc", "at_goal": True},
       "where": {"device": "ally-x", "screen": "own", "size": [1920, 1080]}, "version": "1"}
BASE = {"min": 12, "fps": 46, "low": 45, "fps_n": 12, "w": 12.0, "apu_n": 40, "target": 46, "at": "2026-12-21 10:00",
        "build": "1", "ctx0": CTX, "ctx1": CTX}


def at(**k):
    return {**CTX["where"], **k}


def ses(build="1", **ctx):
    r = copy.deepcopy(BASE)
    r["build"] = build
    for c in ("ctx0", "ctx1"):
        r[c].update(copy.deepcopy({"version": build, **ctx}))
    r["target"] = r["ctx0"]["target"]
    return r


# dimension: (the other session, whether it changes what their energy is compared on: the limit itself is what's compared)
DIMENSIONS = {
    "build": (ses(build="2"), True),
    "priority": (ses(goal="calidad"), True),
    "exact FPS": (ses(target=60, fps_limit={"value": 60, "source": "confirmed"}), True),
    "FPS limit": (ses(fps_limit={"value": 60, "source": "confirmed"}), True),
    "plugged in": (ses(plugged=True), True),
    "power backend": (ses(power={"source": "helper", "limit": 15, "pending": False}), True),
    "power limit": (ses(power={"source": "steam", "limit": 17, "pending": False}), False),
    "graphics": (ses(gfx={"state": "confirmed", "print": "xyz", "at_goal": True}), True),
    "device": (ses(where=at(device="deck-lcd")), True),
    "screen": (ses(where=at(screen="external")), True),
    "resolution": (ses(where=at(size=[1280, 720])), True),
    "resolution known or not": (ses(where=at(size=None)), True),
    "a shortcut's program": (ses(build=None, version="p1"), True),
}
UNKNOWN = {
    "charger": ses(plugged=None),
    "charger, for a moment": {**ses(), "lost": ["plugged"]},
    "charger, at the close": {**ses(), "ctx1": {**ses()["ctx1"], "plugged": None}},
    "screen, for a moment": {**ses(), "lost": ["screen"]},
    "version, at the close": {**ses(), "ctx1": {**ses()["ctx1"], "version": None}},
    "updated under it": {**ses(), "ctx1": {**ses()["ctx1"], "version": "2"}},
    "updated before it was looked at": {**ses("2"), "build": "1"},
    "version, at its launch": {**ses(), "v0": None},
    "a shortcut's program replaced before it was looked at": {**ses(None, version="p2"), "v0": "p1"},
    "a shortcut's program replaced under it": {**ses(None, version="p1"), "ctx1": {**ses(None, version="p2")["ctx1"]}},
    "build": ses(build=None),
    "graphics": ses(gfx={"state": "unknown", "print": None}),
    "power limit": ses(power={"source": "steam", "limit": None, "pending": False}, watts_on=None),
    "device": ses(where=at(device=None)),
    "screen": ses(where=at(screen=None)),
    "place (recorded before block 03)": ses(where=None),
}
GAPS = set()


def main():
    a, seen, bad = ses(), set(), []
    if E.same_config(a) is None or E.same_config(a) != E.same_config(ses()) or not E.compare(a, ses())["comparable"]:
        bad.append("two identical sessions don't confirm each other: the rest would prove nothing")
    for k, (b, energy) in DIMENSIONS.items():
        if E.same_config(a) == E.same_config(b):
            seen.add(("changes", k))
        if energy and E.compare(a, b)["comparable"]:
            seen.add(("energy", k))
    for k, u in UNKNOWN.items():  # not known isn't the same as equal, not even to another one not known
        if E.same_config(u) is not None:
            seen.add(("unknown", k))
    bad += [f"lets through: {x}" for x in sorted(seen - GAPS)] + [f"closed, take it off GAPS: {x}" for x in sorted(GAPS - seen)]
    for x in bad:
        print("FAIL ", x)
    n = 1 + len(DIMENSIONS) + sum(e for _, e in DIMENSIONS.values()) + len(UNKNOWN)
    print(f"{n - len(bad)}/{n} passed, {len(GAPS)} known gaps")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
