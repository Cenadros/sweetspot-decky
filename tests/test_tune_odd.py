"""An entry of tune.json that's one, and has something in it of a shape nobody here keeps: it's no evidence of anything. The game's panel opens all the same, nothing's estimated from it, whatever else was learned goes on
counting, and reading it doesn't touch the file. Made-up games.  Usage: python3 tests/test_tune_odd.py"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origin_bench import m  # noqa: E402
from test_origin_real import B, GOAL, SPARE, eq, game, go  # noqa: E402

TESTS = []
W = 16  # watts of the odd entry
GOOD = {"watts": 22, "gfx": {"a": "1"}, "at": 5}
AS = ["1", GOAL, 60]


def test(f):
    TESTS.append(f)
    return f


# {what: it}: over an entry that's right but for it
ODD = {
    "lowered": [1, True, "x", {"a": 1}, ["x"], [None], [{}], [float("nan")], [10 ** 400]],
    "gfx": [["x"], 1, True, "x", {"a": ["x"]}, {"a": {"b": 1}}],
    "unspent": [True, 1, "x", ["x"], {"was": 5}, {"was": ["x"]}, {"as": 7, "was": {}}, {"as": ["1"], "was": {}}, {"as": AS, "was": {"watts": "x"}}, {"as": AS, "was": {"gfx": ["x"]}},
                {"as": AS, "was": {"lowered": 1}}, {"as": AS, "was": {"raised": 1}}],
    "raised": [1, True, "x", {"a": 1}, [["x"]], [1]],
    "mirrors": [1, ["x"], "x", {"a": 1}, {"a": "xy"}, {"a": [["x"]]}],
    "new": [True, 1, "watts", {"watts": 1}, [["x"]], [1]],
    "watts": ["x", True, ["x"], {"a": 1}, float("nan"), float("inf"), 10 ** 400],
    "votes": [1, True, "x", {"a": 1}, [1], ["x"]],
    "check": [1, True, "x", ["x"], {"after": [60]}, {"key": "a", "after": 1}, {"key": "a", "after": ["x"]}, {"key": "a", "also": 1}, {"key": "a", "base": "x"}, {"key": "a", "target": "x"}, {"key": ["a"]}],
    "note": [1, True, "x", ["x"]],
    "cpu_limited": [1, True, "x", ["x"]],
    "floor": ["x", True, ["x"], {"a": 1}],
    "no_raise": [1, True, "x", [["x"]]],
    "dir": [1, ["x"], {"a": 1}],
    "spent": [1, ["x"], {"a": 1}],
}
CASES = [(k, x) for k, xs in ODD.items() for x in xs]


def key(a, fps=60):
    return m._tune_key(GOAL, fps, m._tune_ctx(a, GOAL))


def keep(a, entries):
    d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
    m.TUNE_FILE.write_text(json.dumps({**d, str(a): entries}))


def entry(k, x):
    return {"watts": W, "new": ["watts"], "dir": "down", "gfx": {"a": "2"}, k: x}


def each(f):
    """All of them, and what went wrong with each"""
    bad = []
    for k, x in CASES:
        try:
            f(k, x)
        except Exception as e:  # noqa: BLE001
            bad.append(f"{k}={str(x)[:40]}: {type(e).__name__} {str(e)[:120]}")
    assert not bad, f"{len(bad)} of {len(CASES)}: " + " | ".join(bad[:6])


def read_only(f):
    had = m.TUNE_FILE.read_bytes(), sorted(x.name for x in m.TUNE_FILE.parent.iterdir())
    out = f()
    eq((m.TUNE_FILE.read_bytes(), sorted(x.name for x in m.TUNE_FILE.parent.iterdir())), had, "the file's as it was")
    return out


@test
def as_it_was_seen():
    """The very ones it was seen with: at 60 FPS, and at 45, where it's estimated"""
    a, bad = game(), []
    for more in ({"lowered": 1}, {"gfx": ["x"]}, {"unspent": True}, {"raised": 1}):
        for new in (True, ["watts"]):
            keep(a, {key(a): {"new": new, "watts": W, **more}})
            for fps in (60, 45):
                try:
                    eq(read_only(lambda: m._tune_get(a, GOAL, fps)), {})
                except Exception as e:  # noqa: BLE001
                    bad.append((more, new, fps, f"{type(e).__name__} {e}"[:90]))
    assert not bad, bad


@test
def its_read_and_isnt_evidence():
    """At its own target, below it, and in another place: as if it weren't there, with the limits that can't be here too (raw)"""
    a = game()

    def one(k, x):
        keep(a, {key(a): entry(k, x)})
        elsewhere = [m._here()["screen"], [640, 360], True]
        for raw in (False, True):
            eq([read_only(lambda: m._tune_get(a, GOAL, fps, ctx, raw)) for fps, ctx in ((60, None), (45, None), (60, elsewhere))], [{}, {}, {}], raw)
    each(one)


@test
def the_ones_from_before():
    """The same in one learned by the FPS stop alone, at its own and below"""
    a = game()

    def one(k, x):
        for stop in (60, 90):
            keep(a, {f"{GOAL}@{stop}": entry(k, x)})
            eq([read_only(lambda: m._tune_get(a, GOAL, fps)) for fps in (60, 45)], [{}, {}], stop)
    each(one)


@test
def whats_right_goes_on_counting():
    """With a good one next to it, it's the good one that's read and estimated from: just as with the odd one gone"""
    a, me, up = game(), None, None
    me, up = key(a), key(a, 90)

    def one(k, x):
        for odd_at, good_at in ((me, up), (up, me)):
            keep(a, {good_at: GOOD})
            want = [m._tune_get(a, GOAL, fps) for fps in (45, 60, 90)]
            assert any(w.get("watts") for w in want), want
            keep(a, {odd_at: entry(k, x), good_at: GOOD})
            eq([read_only(lambda: m._tune_get(a, GOAL, fps)) for fps in (45, 60, 90)], want)
    each(one)


@test
def the_panel_opens():
    """What get_game and get_optimal tell, whichever it is, and nothing of it in there"""
    a = game()
    keep(a, {})
    p = m.Plugin()
    want = B.run(p.get_game(a))["tune"]

    def one(k, x):
        keep(a, {key(a): entry(k, x)})
        got = read_only(lambda: (B.run(p.get_game(a)), B.run(p.get_optimal(a, GOAL))))
        eq(got[0]["tune"], want)
        assert got[1] is not None
    each(one)


@test
def it_learns_all_the_same():
    """A session's learned from as if there were nothing there, and what there was is kept whole first; the other entries stay as they were"""
    clean = game()
    go(clean, SPARE)
    go(clean, SPARE)

    def said(a):
        return {k: v for k, v in m._load_tune()[str(a)][key(a)].items() if k in ("watts", "new", "dir", "lowered", "gfx", "raised")}
    want = said(clean)
    assert want.get("watts"), want
    bad = []
    for k, xs in ODD.items():
        a = game()
        other = {"calidad@=60|x|?|?": entry(k, xs[0]), "odd": 5}
        keep(a, {key(a): entry(k, xs[0]), **other})
        had, before = json.loads(m.TUNE_FILE.read_text())[str(a)], set(m.TUNE_FILE.parent.glob("tune.json.damaged-*"))
        try:
            go(a, SPARE)
            go(a, SPARE)
            eq(said(a), want)
            now = json.loads(m.TUNE_FILE.read_text())[str(a)]
            eq({n: now.get(n) for n in other}, other)
            new = set(m.TUNE_FILE.parent.glob("tune.json.damaged-*")) - before
            eq([json.loads(x.read_text())[str(a)] for x in new], [had], "kept once, whole")
        except Exception as e:  # noqa: BLE001
            bad.append(f"{k}: {type(e).__name__} {str(e)[:200]}")
    assert not bad, bad


@test
def a_key_that_isnt_a_number():
    a = game()
    good, tail = key(a), key(a).partition("|")[2]
    for fps in ("²", "9" * 5000, "x", ""):
        keep(a, {f"{GOAL}@={fps}|{tail}": GOOD, good: GOOD})
        eq(m._tune_get(a, GOAL, 45).get("inherited"), "fps", fps[:5])


@test
def whats_right_is_read_as_ever():
    """All that's kept, by this version or by one before, and what's empty or isn't there: none of it is taken for odd"""
    a = game()
    full = {"watts": W, "gfx": {"a": "1", "b": 2, "c": 0.5, "d": True, "e": None}, "raised": ["a"], "mirrors": {"a": ["b"], "c": None}, "lowered": [18, 20.5], "spent": "watts", "dir": "down", "new": ["watts"],
            "unspent": {"as": [*AS, None, {"x": 1}], "was": {"watts": 18, "gfx": {"a": "0"}, "raised": [], "lowered": [20]}}, "votes": [{"kind": "ok", "fps": 60, "as": None}], "note": {"kind": "x"},
            "cpu_limited": {"label": "x"}, "check": {"key": "a", "also": ["b"], "before": None, "base": 50.5, "target": 60, "limit": None, "after": [51, None]}, "floor": 12, "no_raise": ["a"], "settled": True,
            "settled_as": ["x"], "build": "1", "checked": True, "at": 5, "a_newer_one": {"x": [1]}}
    keep(a, {key(a): full})
    eq(m._ours(json.loads(json.dumps({"x": full}))), {"x": full})
    eq(m._tune_get(a, GOAL, 60).get("watts"), W)
    for k in full:
        for x in ("gone", None, [], {}, False, "", 0):  # (nothing in it: as if it weren't there)
            e = copy.deepcopy(full)
            e.pop(k) if x == "gone" else e.update({k: x})
            keep(a, {key(a): e})
            got = m._tune_get(a, GOAL, 60)
            assert not got.get("watts") if k == "watts" else got.get("watts") == W, (k, x, got)
            m._tune_get(a, GOAL, 45), m._tune_get(a, GOAL, 45, raw=True)


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
