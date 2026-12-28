"""The diagnosis' preview (docs/design/b08/DIAGNOSTICS.md) through the backend's own call: what it says of made-up games played by the backend's own steps, that
it says nothing private, that it only reads, and its size. Everything's in a folder of this run's own (tests/test_session_ids.py). Usage: python3 tests/test_diagnosis_preview.py"""
import asyncio
import contextlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402

m, eq = B.m, B.eq
D = m.diagnostics
ROOT = Path(__file__).resolve().parent.parent
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def asked(p=None) -> dict:
    """What the panel is given, and the document in it."""
    r = asyncio.run((p or m.Plugin()).diagnosis_preview())
    eq([set(r), r["ok"]], [{"ok", "text"}, True])
    assert r["text"].isascii() and len(r["text"]) <= D.MAX_BYTES, len(r["text"])
    d = json.loads(r["text"])
    eq([D.valid(d), D.text(d) == r["text"]], [True, True])
    return d


def on_disk() -> dict:
    return {str(f): (f.lstat().st_mtime_ns, f.lstat().st_ino, f.read_bytes() if f.is_file() else None) for f in B.OWN.rglob("*")}


@contextlib.contextmanager
def for_now(o, name, v):
    old = getattr(o, name)
    setattr(o, name, v)
    try:
        yield old
    finally:
        setattr(o, name, old)


def shortcut(n: int) -> int:
    """A program that isn't of Steam, with something of its own kept and nothing noted of whose it is."""
    a = m.STEAM_SHORTCUT_MIN + n
    m.APPLIED_DIR.mkdir(parents=True, exist_ok=True)
    m._last_file(a).write_text(json.dumps({"preset": B.GOAL, "launch": "TOKEN=ZQXsecret %command%"}))
    return a


@test
def nothing_played_yet():
    d = asked()
    eq([d["games"]["total"], d["sessions"]["total"], {x["n"] for x in d["metrics"].values()}, sum(d["left_out"].values())], [0, 0, {0}, 0])


@test
def what_was_played_and_nothing_of_whose():
    a, b, c = B.game(), B.game(), shortcut(77)
    asyncio.run(m.Plugin().get_game(a))  # (looked at in the panel; the other one never was)
    for g, n in ((a, 6), (b, 1)):
        for i in range(n):
            B.LAUNCH[g] = g * 100 + i  # (each time it's opened)
            asyncio.run(B.play(B.plugin(), g))
    was = on_disk()

    def no(*x, **k):
        raise AssertionError("it writes")
    with for_now(m, "_write_atomic", no), for_now(m, "_write_own", no), for_now(m, "_change_last", no), for_now(m, "_install_note", lambda g, **k: real(g) if not k else no()) as real:
        d = asked()
    now = on_disk()
    eq({k for k in {*was, *now} if was.get(k) != now.get(k)}, set(), "not a file more, less nor changed")
    eq([d["device"], d["games"]["total"], sum(d["games"]["states"].values()), d["sessions"]["total"], sum(d["left_out"].values())], ["rog_ally_x", 3, 3, 7, 0])
    eq([d["metrics"]["apu_w"]["n"], d["metrics"]["apu_w"]["p50"], d["metrics"]["minutes"]["p50"]], [7, 9, 12])
    text = D.text(d)
    kept = m.SESSIONS.read_text()
    for mark in (str(a), str(b), str(c), f"Game{a}", "ZQX", "somebody", "a.ini", "ShadowQuality", str(B.OWN), "2026-", *re.findall(r'"sid": "(\w+)"', kept)):
        assert mark not in text, mark
    assert re.findall(r'"sid": "(\w+)"', kept)
    # as many words as the schema has, and no others
    eq(set(re.findall(r'"([^"]*)"', text)) - set(re.findall(r'"([^"]*)"', D.text(D.build({"device": "rog_ally_x"})))), set())


@test
def what_looking_notes_isnt_noted_here():
    """Looking at a game writes its original values, a target kept the old way, where its folders are and whose a shortcut is. Not here; and in the panel, after, it does as ever."""
    a, c = B.game(adapter_verified=False), shortcut(78)
    m._last_file(a).write_text(json.dumps({"targets": {B.GOAL: 45}, "goal_key": B.GOAL}))
    exe = m.HOME / "Games/Made up/run.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("x")
    who = {"program": str(exe), "real": str(exe), "picks": "", "unsure": ""}

    def all_of_it():
        m._load_profile(a), m._game_fps(a, B.GOAL), m._baseline(a, {"file": "{user}/Docs/a.ini", "format": "ini", "keys": [B.S]}), m._target_ok(a, B.file_of(a)), m._other_program(c), m._set_aside_discovery(a, "x")
        m._game_eval(a, None, False, light=True)
    with for_now(m, "_who", lambda g: dict(who) if g == c else real(g)) as real:
        was = on_disk()
        with for_now(m, "_game_ids", lambda every: (all_of_it(), kept(every))[1]) as kept:
            asked()
        now = on_disk()
        eq({k for k in {*was, *now} if was.get(k) != now.get(k)}, set())
        all_of_it()
    eq([bool((m._get_last(a) or {}).get("targets")), m._game_fps(a, B.GOAL), (m.DISCOVERED_DIR / f"{a}.baseline.json").exists(), (m._install_note(c) or {}).get("real")], [False, 45, True, str(exe)], "the panel does")
    m._last_file(a).unlink(), m._last_file(c).unlink()
    shutil.rmtree(m.DISCOVERED_DIR)
    m.DISCOVERED_DIR.mkdir()


@test
def a_damaged_note_stays_where_it_is():
    a, was = B.game(), m.INSTALLS.read_text() if m.INSTALLS.exists() else None
    m._last_file(a).write_text(json.dumps({"goal_key": B.GOAL}))
    m.INSTALLS.parent.mkdir(parents=True, exist_ok=True)
    m.INSTALLS.write_text("{not whole")
    with for_now(m, "BAD_S", 0):
        before = on_disk()
        asked()
        eq(on_disk() == before, True)
    m.INSTALLS.unlink() if was is None else m.INSTALLS.write_text(was)
    m._last_file(a).unlink()


@test
def one_that_cant_be_looked_at_doesnt_take_the_rest():
    with for_now(m, "_game_eval", lambda a, *x, **k: 1 / 0 if a % 2 else real(a, *x, **k)) as real:
        d = asked()
    n = len(m._game_ids(m._sessions_all()))
    assert d["left_out"]["damaged"] >= 1 and d["games"]["total"] + d["left_out"]["damaged"] == n, d
    with for_now(m, "_get_last", lambda a: None), for_now(m, "_load_profile", lambda a: 1 / 0):
        eq(asked()["left_out"]["damaged"], n, "nor its profile")


@test
def many_games_and_sessions():
    """The last sessions of all the games together, and an end to its size."""
    kept = m._sessions_all()
    row = next(r for rs in kept.values() for r in rs)
    row = {k: v for k, v in row.items() if k not in ("id", "sid")}
    old = [{**row, "sid": f"old{i}", "at": f"2025-01-{1 + i // 1000:02d} {i // 60 % 24:02d}:{i % 60:02d}", "min": 7} for i in range(1200)]
    new = [{**row, "sid": f"new{i}", "at": f"2026-06-{1 + i // 1000:02d} {i // 60 % 24:02d}:{i % 60:02d}", "min": 30} for i in range(1000)]
    many = {str(5000 + i): [] for i in range(1100)}
    with for_now(m, "_sessions_all", lambda: {**many, "4001": new, "4002": old, "4003": "damaged"}), for_now(m, "_load_profile", lambda a: {"presets": {}}):
        d = asked()
    assert d["left_out"]["too_many"] >= 1203, d["left_out"]  # (103 games and 1200 sessions, one of them damaged)
    eq([d["games"]["total"], d["sessions"]["total"], d["metrics"]["minutes"]["p25"], d["metrics"]["minutes"]["n"]], [1000, 1000, 30, 1000])


@test
def asked_twice_is_once_and_a_failure_says_nothing():
    async def go():
        n = []
        p = m.Plugin()
        with for_now(m, "_diagnosis_facts", lambda *a: (n.append(1), m.time.sleep(0.05), real(*a))[-1]) as real:
            a, b = await asyncio.gather(p.diagnosis_preview(), p.diagnosis_preview())
            eq([a == b, a["ok"], len(n)], [True, True, 1])
            eq("_diagnosing" in p.__dict__, False, "nor in memory")
            await p.diagnosis_preview()
            eq(len(n), 2, "it isn't kept: asked again, it looks again")
        said = []

        def bad(*a):
            raise OSError("/home/ZQXsecret/x")
        with for_now(m, "_diagnosis_facts", bad), for_now(m.decky.logger, "error", lambda x, *a: said.append(x)):
            eq(await p.diagnosis_preview(), {"ok": False})
        eq(said, ["Diagnosis: OSError"])
        with for_now(m.diagnostics, "text", lambda d: None):
            eq(await p.diagnosis_preview(), {"ok": False}, "one that isn't valid isn't handed over")
        eq((await p.diagnosis_preview())["ok"], True, "and it can be asked again")
    asyncio.run(go())


@test
def the_panels_example_is_what_it_makes():
    """tests/frontend/diagnosis.test.ts goes by it. --write: it's written again."""
    import test_diagnostics as T
    f = ROOT / "tests/frontend/fixtures/diagnosis.json"
    now = json.dumps({"text": D.text(D.build(T.facts())), "empty": D.text(D.build({"plugin": "0.1.6", "device": "generic"})), "states": m.capabilities.STATES, "statuses": m.capabilities.STATUSES, "verdicts": m.performance.STATES,
                      "parts": [*m.capabilities.COMPONENTS, *m.capabilities.METRICS], "figures": list(D.METRICS), "consoles": {k: v["name"] for k, v in m.device.KNOWN.items()}}, indent=1) + "\n"
    if "--write" in sys.argv:
        f.write_text(now)
    eq(f.read_text(), now)


@test
def only_the_button_asks_for_it():
    who = [p.name for p in (ROOT / "src").rglob("*.ts*") if "diagnosis_preview" in p.read_text()]
    eq(who, ["diagnosisui.tsx"])
    ui = "".join((ROOT / "src" / n).read_text() for n in ("diagnosisui.tsx", "diagnosis.ts"))
    assert not re.search(r"fetch\(|clipboard|localStorage|sendBeacon|XMLHttp|Navigate|console\.|toaster", ui)
    eq(len(re.findall(r"\.press\(\)", ui)), 1)


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at, type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
