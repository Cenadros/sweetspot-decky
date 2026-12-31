"""The diagnosis (advisor/diagnostics.py, plan block 08), from made-up facts, with marks where something private would be. Pure.
Usage: python3 tests/test_diagnostics.py"""
import ast
import copy
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import capabilities as C, device, diagnostics as D, evidence, performance, trial  # noqa: E402
from test_gains import TOP, play  # noqa: E402

TESTS = []
MARK = "ZQXprivado"
PRIVATE = {"path": f"/home/{MARK}/.steam/steamapps/common/{MARK}.exe", "name": f"{MARK} Remastered™", "user": f"{MARK}@example.org", "id": f"7656119{MARK}", "args": f"PROTON_LOG=1 %command% --token={MARK}", "scene": f"el puerto de {MARK}",
           "note": f"{MARK}\n\"}}],\"x\":\"", "at": "2026-12-23 10:00"}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def sessions(n=6, **k):
    out = play(TOP, n, {}, base=62, **k)
    for i, r in enumerate(out):
        r.update(at=f"2026-12-{1 + i // 1440:02d} {i // 60 % 24:02d}:{i % 60:02d}", low=55 + i % 3, gpu=80 + i % 5, sid=f"s{i}")
    return out


def game(state="applied"):
    return {"state": {"code": state, "tone": "ok"}, "caps": {"graphics": C.cap("ready"), "power": C.cap("external", "panel_owns", None, "panel"), "fps_limit": C.fps_limit(False), "measure": C.measures({"fps": True, "gpu": False})}}


def facts(**k):
    return {"plugin": "0.1.6", "device": "rog_ally_x", "games": [game(), game("optimized")], "sessions": sessions(), **k}


def handed(f):
    d = D.build(f)
    eq(D.valid(d), True)
    t = D.text(d)
    assert t is not None and len(t.encode()) <= D.MAX_BYTES and t.isascii(), len(t or "")
    eq(json.loads(t), d)
    return d, t


def strings(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from strings(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from strings(v)
    elif isinstance(x, str):
        yield x


@test
def lows_the_verdict_could_not_use_are_not_counted():
    """The same readings as noted by the plugin, judged by performance.py: 60 FPS every 10 s, with six bad lows the minute after waking up."""
    def noted(source="gamescope", low=54, bad=54, slept=0, guided=True, before=True):
        fps = [[60, bad if 420 <= t < 480 else low, 8, t, source, slept if t >= 420 else 0] for t in range(240, 840, 10)]
        win = trial.window([x[:4] for x in fps] if before else fps, [], 240, 840)  # (windows were saved before with every reading)
        own = {"low": evidence._first(win, 10)["low"], "win": win, "trial": {"id": "t", "n": 1}} if guided else {"low": performance.tenth([x["low"] for x in performance.readings(fps)[0]])}
        return [{**r, "target": 60, "fps": 60, **own, "perf": performance.judge(fps, 60)} for r in sessions()]
    for what, rows, low, n, p50 in (("awake", noted(), 54, 6, 90), ("slept", noted(bad=12, slept=120), 12, 0, None), ("slept, a new window", noted(bad=12, slept=120, before=False), 54, 0, None),
                                    ("slept, nothing to be seen", noted(slept=120), 54, 0, None), ("awake, a new window", noted(before=False), 54, 6, 90), ("bad and awake, a new window", noted(bad=12, before=False), 12, 6, 20),
                                    ("bad, and awake", noted(bad=12), 12, 6, 20),
                                    ("Power Control's", noted("panel", 12, 12), 12, 0, None), ("not guided, slept", noted(bad=12, slept=120, guided=False), 54, 6, 90),
                                    ("not guided, Power Control's", noted("panel", 12, 12, guided=False), 12, 0, None)):
        was = json.dumps(rows)
        eq([r["low"] for r in rows], [low] * 6, what)
        eq([evidence.lows(D._short(r)) for r in rows], [evidence.lows(r) for r in rows], what + ": Measure and the diagnosis go by the same")
        d, _ = handed(facts(sessions=rows))
        m = d["metrics"]
        eq([m["low_of_target_pct"]["n"], m["low_of_target_pct"]["p50"], m["fps_of_target_pct"]["n"], m["fps_of_target_pct"]["p50"]], [n, p50, 6, 100], what)
        eq([d["left_out"], json.dumps(rows)], [handed(facts())[0]["left_out"], was], what + ": nothing else is told of it, and the record is as it was")
    old = [{k: v for k, v in r.items() if k != "perf"} for r in sessions()]
    eq(handed(facts(sessions=old))[0]["metrics"]["low_of_target_pct"]["n"], 6, "from before the verdict: as always")


@test
def what_it_says():
    d, _ = handed(facts())
    eq([d["schema"], d["v"], d["plugin"], d["device"]], ["sweetspot.diagnostics", 2, [0, 1, 6], "rog_ally_x"])
    eq([d["games"]["total"], {k: v for k, v in d["games"]["states"].items() if v}], [2, {"applied": 1, "optimized": 1}])
    eq([{k: v for k, v in d["games"]["can"]["power"][x].items() if v} for x in ("status", "reason")], [{"external": 2}, {"panel_owns": 2}])
    eq([{k: v for k, v in d["games"]["can"]["gpu"][x].items() if v} for x in ("status", "reason")], [{"unavailable": 2}, {"no_sensor": 2}])
    eq([d["sessions"]["total"], {k: v for k, v in d["sessions"]["verdicts"].items() if v}, sum(d["sessions"]["no_proof"].values())], [6, {"met": 6}, 0])
    eq(d["metrics"]["fps_of_target_pct"], {"n": 6, "p25": 103, "p50": 103, "p75": 104})
    eq([d["metrics"]["apu_w"], d["metrics"]["battery_pct_h"]["n"]], [{"n": 6, "p25": 15, "p50": 15, "p75": 15}, 0])
    eq(d["left_out"], {"unknown_codes": 0, "damaged": 0, "too_many": 0, "out_of_range": 0, "unsure_owner": 0})
    eq([{k: v for k, v in D.build(facts(unsure_owner=x))["left_out"].items() if v} for x in (7, 10 ** 9, -1, True, "7", None)],
       [{"unsure_owner": 7}, {"unsure_owner": D.MAX_COUNT}, {"damaged": 1}, {"damaged": 1}, {"damaged": 1}, {}])
    eq([{k: v for k, v in D.build(facts(more_games=x))["left_out"].items() if v} for x in (7, 10 ** 9, -1, True, "7", None)],
       [{"too_many": 7}, {"too_many": D.MAX_COUNT}, {"damaged": 1}, {"damaged": 1}, {"damaged": 1}, {}])
    eq(D.build(facts(more_games=7, games=[game()] * (D.MAX_ROWS + 2)))["left_out"]["too_many"], 9)
    before = facts()
    keep = copy.deepcopy(before)
    D.build(before)
    eq(before, keep)
    eq(D.build(facts()), D.build(facts()), "the same facts, the same document")


@test
def why_sessions_prove_nothing_is_counted_by_its_code():
    rows = sessions(8)
    rows[0].update(mixed=True)
    rows[1].update(w=None)
    rows[2].update(varied=["watts", "goal"])
    rows[3].update(perf={"state": "below", "reasons": ["median", "changed:gfx"]})
    rows[4]["ctx0"] = rows[4]["ctx1"] = {**rows[4]["ctx0"], "power": {"source": "steam", "limit": 15, "auto": True}}
    s = handed(facts(sessions=[*rows, rows[5], {**rows[6], "fps": 1}]))[0]["sessions"]
    eq([s["total"], {k: v for k, v in s["no_proof"].items() if v}], [8, {"mixed": 1, "no_watts": 1, "changed": 1, "auto_tdp": 1, "same_name_two_stories": 1}], "one saved twice is one")
    eq([{k: v for k, v in s["changed"].items() if v}, {k: v for k, v in s["verdict_reasons"].items() if v}], [{"goal": 1, "power": 1}, {"median": 1, "changed": 1}])


@test
def the_figures_are_of_what_the_game_drew():
    for change, why in ((lambda r: r.update(fps=118, low=110, ctx0={**r["ctx0"], "fg": "on"}, ctx1={**r["ctx1"], "fg": "on"}, perf={"state": "unknown", "reasons": ["fg_on"]}), "fg_on"), (lambda r: r.update(mixed=True), "mixed"), (lambda r: r.update(min=1, bat=1), "short"),
                        (lambda r: r.update(warm=True), "few_samples")):
        rows = sessions()
        for r in rows:
            change(r)
        d, _ = handed(facts(sessions=rows))
        eq([d["metrics"][k]["n"] for k in ("fps_of_target_pct", "low_of_target_pct")] + [d["sessions"]["no_proof"][why]], [0, 0, 6], why)
        eq([d["metrics"]["battery_pct_h"]["n"], d["left_out"]["unknown_codes"], d["sessions"]["verdict_reasons"]["fg_on"]], [0, 0, 6 if why == "fg_on" else 0], why)
    rows = sessions()
    for r in rows:
        r.update(min=20, bat=10)
    eq(handed(facts(sessions=rows))[0]["metrics"]["battery_pct_h"], {"n": 6, "p25": 30, "p50": 30, "p75": 30}, "10 % in 20 minutes")
    eq(handed(facts(sessions=[{**r, "apu_n": 3} for r in rows]))[0]["metrics"]["apu_w"]["n"], 0, "with too few readings they're no watts")
    # one thing that changed, noted at both ends and while it was played, is one
    odd = [{**r, "varied": ["watts", "steam_watts", "panel"]} for r in rows]
    eq(handed(facts(sessions=odd))[0]["sessions"]["changed"]["power"], 6)
    eq(D._codes(["a:1", "a:2", "b"]), ["a", "b"])


@test
def as_main_has_them():
    """The game's state and its measures in the very shape the plugin makes them."""
    caps = {"graphics": C.graphics({"found": None}), "power": C.power({"backend": None}, False), "fps_limit": C.fps_limit(True), "measure": C.measures(None)}
    d, _ = handed(facts(games=[{"state": C.evaluate(caps), "caps": caps}]))
    eq([sum(d["games"]["states"].values()), d["left_out"]["unknown_codes"]], [1, 0])
    eq([d["games"]["can"][k]["reason"][why] for k, why in (("power", "no_backend"), ("fps_limit", "shortcut"), ("fps", "no_session_yet"))], [1, 1, 1])


@test
def nothing_private_goes_out():
    """A mark in every place something private may come in: as a value, as a key, as a code, and inside a list."""
    clean = facts()
    base = handed(clean)[1]
    for what, p in PRIVATE.items():
        f = copy.deepcopy(clean)
        f.update({what: p, p: what, "steam_id": p, "launch_options": p})
        for g in f["games"]:
            g.update({"name": p, "appid": p, "path": p, p: p})
            for c in (*(g["caps"][k] for k in C.COMPONENTS), *g["caps"]["measure"].values(), g["state"], g["caps"], g["caps"]["measure"]):
                c.update({"source": p, "next": p, p: p})
        for r in f["sessions"]:
            r.update({"tool": p, "launch": p, "preset": p, "appid": p, p: p, "trial": {"scene": p}, "ev": {"note": p}, "situ": p})
        d, t = handed(f)
        eq([t, MARK in t], [base, False], f"{what}: where it's of no use it isn't even looked at")
    # and where something of ours should be: left out, counted, and never told what it was
    spots = [("plugin",), ("device",), ("games", 0, "state"), ("games", 0, "caps", "graphics", "status"), ("games", 0, "caps", "power", "reason"), ("games", 0, "state", "code"), ("games", 0, "caps", "measure", "fps", "reason"), ("sessions", 0, "perf", "state"),
             ("sessions", 0, "perf", "reasons"), ("sessions", 0, "varied"), ("sessions", 0, "at"), ("sessions", 0, "sid"), ("sessions", 0, "build"), ("sessions", 0, "fps"), ("sessions", 0, "target"), ("sessions", 0, "w"), ("sessions", 0, "ctx0"),
             ("games",), ("sessions",), ("games", 0), ("sessions", 0), ("games", 0, "caps"), ("games", 0, "caps", "measure")]
    for spot in spots:
        for p in PRIVATE.values():
            for v in (p, [p], {p: p}, [[p]], {"status": p, "reason": p, "state": p, "code": p}):
                f = copy.deepcopy(clean)
                x = f
                for k in spot[:-1]:
                    x = x[k]
                x[spot[-1]] = v
                t = handed(f)[1]
                assert MARK not in t and p not in t, (spot, v)
    eq(D.build(facts(device=PRIVATE["name"]))["left_out"]["unknown_codes"], 1)
    # a number that says who it is isn't a version
    for v in ("76561198000000000.1.2", "1234.0.0", "0.1", "0.1.6-dev", "0.1.6\n", " 0.1.6", "0.1.6.2", "a.b.c"):
        eq([D.build(facts(plugin=v))[k] for k in ("plugin", "left_out")], [None, {"unknown_codes": 1, "damaged": 0, "too_many": 0, "out_of_range": 0, "unsure_owner": 0}], v)


@test
def every_word_of_it_is_one_of_ours():
    f = facts()
    for r in f["sessions"]:
        r["perf"] = {**r["perf"], "reasons": [MARK, "median"]}
    d, t = handed(f)
    ours = {D.SCHEMA, *D.DEVICES, *C.STATES, *C.STATUSES, *C.COMPONENTS, *C.METRICS, *performance.STATES, *D.CAP_REASONS, *D.SESSION_REASONS, *D.CHANGES, *D.VERDICT_REASONS, *D.METRICS, *D.PERCENTILES,
            "schema", "v", "plugin", "device", "games", "sessions", "metrics", "left_out", "total", "states", "can", "status", "reason", "verdicts", "verdict_reasons", "no_proof", "changed", "n", "unknown_codes", "damaged", "too_many", "out_of_range", "unsure_owner"}
    eq(set(strings(d)) - ours, set())
    assert all(re.fullmatch(r"[a-z0-9_.]{1,32}", s) for s in strings(d)), "codes, and not sentences"
    eq(re.findall(r"\d{4}-\d\d-\d\d|\d\d:\d\d", t), [], "nor dates")
    # with few sessions a middle value would be one of theirs
    for n in range(8):
        m = D.build(facts(sessions=sessions(8)[:n]))["metrics"]["fps_of_target_pct"]
        eq([m["n"], m["p50"] is None], [n, n < D.ENOUGH])


@test
def the_lists_have_the_codes_the_plugin_gives():
    """Each one written in its module, so a new one is noticed here instead of being lost."""
    src = {n: (ROOT / "py_modules" / "advisor" / f"{n}.py").read_text() for n in ("capabilities", "evidence", "performance")}
    eq(set(re.findall(r'cap\("[a-z_]+", "([a-z_]+)"', src["capabilities"])) - set(D.CAP_REASONS), set())
    body = src["evidence"][src["evidence"].index("def fps_ok"):src["evidence"].index("def graphics_ok")]
    eq(set(re.findall(r'return False, "([a-z_]+)', body)) - set(D.SESSION_REASONS), set())
    body = src["performance"][src["performance"].index("def judge"):src["performance"].index("def cause")]
    body += src["evidence"][src["evidence"].index("def generated"):src["evidence"].index("def fps_ok")]
    eq(set(re.findall(r'"(fg_[a-z]+)"', body)), {"fg_on", "fg_ambiguous"})
    eq({"fg_on", "fg_ambiguous"} - set(D.VERDICT_REASONS), set(), "evidence.perf_block's, that judge() takes as its own")
    said = set(re.findall(r'append\("([a-z_]+)"\)', body)) | set(re.findall(r'\["([a-z_]+)"\]', body)) - {"low", "at", "source", "fps", "state", "reasons", "poor", "stable"}
    eq(said - set(D.VERDICT_REASONS), set())
    eq(set(D.DEVICES), {*device.KNOWN, "generic"})
    eq({k for k in evidence.SAME_KEYS} - set(D.CHANGES), set())


@test
def its_size_has_an_end():
    """The most it can say, and far more of everything than it looks at."""
    full = D.build({})

    def fill(x):
        for k, v in x.items():
            if isinstance(v, dict):
                fill(v)
            elif type(v) is int and k != "v":
                x[k] = D.MAX_COUNT
    fill(full)
    for k, (lo, hi, grain) in D.METRICS.items():
        full["metrics"][k].update(p25=hi - grain, p50=hi - grain, p75=hi - grain)
    full.update(plugin=[999, 999, 999], device=max(D.DEVICES, key=len))
    eq(D.valid(full), True)
    size = len(D.text(full).encode())
    assert size <= D.MAX_BYTES * 0.8, f"{size}: there's room for a few more codes, and it's told before it isn't"
    t0 = time.monotonic()
    many = facts(games=[game() for _ in range(5000)], sessions=[{**r, "sid": i, "at": f"2026-{1 + i // 40000 % 12:02d}-{1 + i // 1440 % 28:02d} {i // 60 % 24:02d}:{i % 60:02d}"} for i, r in enumerate(sessions(1) * 3000)])
    d, t = handed(many)
    eq([d["games"]["total"], d["sessions"]["total"], d["left_out"]["too_many"]], [D.MAX_ROWS, D.MAX_ROWS, 6000])
    assert len(t) <= size and time.monotonic() - t0 < 20
    late = [{**r, "sid": f"n{i}", "at": f"2026-01-{1 + i // 1440:02d} {i // 60 % 24:02d}:{i % 60:02d}", "gpu": 10 if i < 1000 else 90} for i, r in enumerate(sessions(1) * 2000)]
    eq(D.build(facts(sessions=late))["metrics"]["gpu_pct"]["p25"], 90, "the last ones")
    # what's inside each isn't copied however big it is
    fat = facts()
    fat["sessions"][0].update(tool="x" * 10 ** 6, perf={**fat["sessions"][0]["perf"], "reasons": ["median"] * 10 ** 5})
    d, t = handed(fat)
    eq([len(t) <= size, d["sessions"]["verdict_reasons"]["median"]], [True, 1], "nor is one of its reasons counted as many times as it's written")
    old, D.MAX_BYTES = D.MAX_BYTES, 100
    try:
        eq(D.text(d), None, "and one that didn't fit isn't handed over, nor cut")
    finally:
        D.MAX_BYTES = old


@test
def damaged_facts_break_nothing():
    odd = [None, 0, -1, "x", [], {}, [1], {"a": 1}, True, float("nan"), float("inf"), 10 ** 400, "\x00", "٣.١.٤", b"x"]
    for v in odd:
        handed(v)
        for k in ("plugin", "device", "games", "sessions"):
            handed(facts(**{k: v}))
            handed(facts(**{k: [v, v]}))
    f = facts()

    def paths(x, p=()):
        for k, v in x.items() if isinstance(x, dict) else enumerate(x):
            yield (*p, k)
            if isinstance(v, (dict, list)) and v:
                yield from paths(v, (*p, k))
    one = {**f, "games": f["games"][:1], "sessions": f["sessions"][:1]}
    for p in paths(one):
        for v in odd:
            g = copy.deepcopy(one)
            x = g
            for k in p[:-1]:
                x = x[k]
            x[p[-1]] = v
            d, _ = handed(g)
            assert d["games"]["total"] <= 1 and d["sessions"]["total"] <= 1, (p, v)
    for g in ({**game(), "state": "applied"}, {**game(), "caps": [1]}, {**game(), "caps": {**game()["caps"], "measure": "x"}}, {**game(), "caps": {**game()["caps"], "power": "ready"}}):
        eq([handed(facts(games=[g]))[0]["left_out"]["damaged"], handed(facts(games=[{}, {"state": None, "caps": None}]))[0]["left_out"]["damaged"]], [1, 0])
    eq(handed("x")[0]["left_out"]["damaged"], 1)
    # what isn't looked at isn't read, however deep or big it is; where it is, it's one damaged
    deep = 1
    for _ in range(3000):
        deep = [deep]
    for k in ("junk", "tool", "ev"):
        d, _ = handed(facts(sessions=[{**r, k: deep} for r in sessions()]))
        eq([d["sessions"]["total"], d["left_out"]["damaged"]], [6, 0], k)
        d, _ = handed(facts(sessions=[{**r, "ctx0": {**r["ctx0"], k: deep}} for r in sessions()]))
        eq([d["sessions"]["total"], d["left_out"]["damaged"]], [6, 0], k)
    for k in ("goal", "trial", "id", "build", "perf", "fps"):
        d, _ = handed(facts(sessions=[*sessions(), {**sessions(1)[0], "at": "2026-11-01 10:00", k: deep}]))
        assert d["sessions"]["total"] >= 6, k
    # the good ones are told all the same
    d, _ = handed(facts(sessions=[*sessions(), {"ctx0": "x"}, None, 3, {"varied": -1, "ctx0": {"goal": "x"}, "ctx1": {"goal": "x"}, "min": 30, "fps": 60, "target": 60, "w": 15, "apu_n": 40}]))
    eq([d["metrics"]["fps_of_target_pct"]["n"], d["left_out"]["damaged"]], [6, 3])
    d, _ = handed(facts(sessions=[{**r, "temp": 900, "gpu": -5} for r in sessions()]))
    eq([d["metrics"]["temp_c"]["n"], d["metrics"]["gpu_pct"]["n"], d["left_out"]["out_of_range"]], [0, 0, 12])


@test
def only_this_schema_is_handed_over():
    d = D.build(facts())

    def paths(x, p=()):
        for k, v in x.items():
            yield (*p, k)
            if isinstance(v, dict):
                yield from paths(v, (*p, k))
    n = 0
    for p in list(paths(d)):
        for v in (MARK, [MARK], {MARK: 1}, {"n": MARK}, -1, 1.3, True, D.MAX_COUNT + 1, float("nan"), None, "GONE", "MORE"):
            x = copy.deepcopy(d)
            y = x
            for k in p[:-1]:
                y = y[k]
            if v == "GONE":
                del y[p[-1]]
            elif v == "MORE":
                y[MARK] = 1
            else:
                y[p[-1]] = v
            fine = v is None and p in (("plugin",), ("device",)) or v is None and len(p) == 3 and p[0] == "metrics" and d["metrics"][p[1]][p[2]] is None
            n += 1
            eq([D.valid(x), D.text(x) is None], [fine, not fine], f"{p} {v!r}")
    assert n > 1000, n
    for x in (None, [], "x", {}, 3, {**d, "v": 1}, {**d, "v": 3}, {**d, "schema": "other"}, {**d, "plugin": [0, 1]}, {**d, "plugin": [0, 1, "6"]}, {**d, "metrics": {**d["metrics"], "apu_w": {"n": 6, "p25": 15, "p50": 14, "p75": 16}}},
              {**d, "metrics": {**d["metrics"], "apu_w": {"n": 6, "p25": 15.3, "p50": 15.3, "p75": 15.3}}}, {**d, "metrics": {**d["metrics"], "apu_w": {"n": 2, "p25": 15, "p50": 15, "p75": 15}}}, {**d, "metrics": {**d["metrics"], "gpu_pct": {"n": 6, "p25": 1, "p50": 2, "p75": 101}}}):
        eq([D.valid(x), D.text(x)], [False, None], str(x)[:80])


@test
def random_facts_with_marks_never_let_one_out():
    rnd = random.Random(9)
    words = [*PRIVATE.values(), MARK, "median", "ready", "met", "applied", "no_sensor", "changed:gfx", f"changed:{MARK}", f"median:{MARK}"]

    def any_(depth=0):
        kind = rnd.random()
        if depth > 3 or kind < 0.5:
            return rnd.choice([rnd.choice(words), rnd.randint(-5, 200), None, rnd.random() * 100])
        if kind < 0.7:
            return [any_(depth + 1) for _ in range(rnd.randint(0, 4))]
        return {rnd.choice([*words, "state", "code", "caps", "graphics", "status", "reason", "perf", "reasons", "ctx0", "ctx1", "fps", "target", "min", "w", "at", "sid", "measure", "fps_n"]): any_(depth + 1) for _ in range(rnd.randint(0, 6))}
    for _ in range(1500):
        f = {"plugin": any_(), "device": any_(), "games": [any_() for _ in range(3)], "sessions": [rnd.choice([any_(), {**sessions(1)[0], rnd.choice(["perf", "varied", "goal", "build", "fps"]): any_()}]) for _ in range(6)], MARK: any_()}
        t = handed(f)[1]
        assert MARK not in t and "/home" not in t and "%command%" not in t, t


@test
def only_the_preview_calls_it_and_it_writes_nothing():
    src = (ROOT / "py_modules" / "advisor" / "diagnostics.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"json", "re", "capabilities", "device", "evidence", "identity", "performance"})
    called = {n.func.id if isinstance(n.func, ast.Name) else n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))}
    eq(called & {"open", "detect", "read_text", "write_text", "write", "print", "read_dmi"}, set())
    assert not any("diagnostics" in p.read_text() for p in (ROOT / "py_modules" / "advisor").glob("*.py") if p.name != "diagnostics.py")
    who = {f.name for f in ast.walk(ast.parse((ROOT / "main.py").read_text())) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
           for n in ast.walk(f) if isinstance(n, ast.Name) and n.id == "diagnostics"}
    eq(who, {"diagnosis_preview", "look", "_diagnosis_facts"})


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
