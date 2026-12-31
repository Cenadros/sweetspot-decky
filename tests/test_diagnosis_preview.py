"""The diagnosis' preview (docs/design/b08/DIAGNOSTICS.md) through the backend's own call: what it says of made-up games played by the backend's own steps, that
it says nothing private, that it only reads, and its size. Everything's in a folder of this run's own (tests/test_session_ids.py). Usage: python3 tests/test_diagnosis_preview.py"""
import asyncio
import contextlib
import itertools
import json
import re
import shutil
import struct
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
    """What the panel is given, and the document in it. Nothing's remembered from before: as if the plugin had just started."""
    m._PROOFS_SEEN.clear()
    m.installs._parsed = (None, None, None)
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


PLACES = {}


def program(name: str) -> Path:
    exe = m.HOME / f"Games/{name}/{name}.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    if not exe.exists():
        exe.write_text(name)
    return exe


def anew(path: Path, data: bytes):
    """Written as another file in its place: with the same contents and size only its times would tell, and two writes may have the same ones. Those before are kept, so
    that none gets the inode of one there was."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.with_name(f"{path.name}.was-{len(list(path.parent.glob(path.name + '.was-*'))):04d}").hardlink_to(path)
    new = path.with_name(f"{path.name}.new")
    new.write_bytes(data)
    assert new.stat().st_ino not in {f.stat().st_ino for f in path.parent.glob(f"{path.name}.was-*")}
    new.replace(path)


def opens(accounts=("1",), **what):
    """shortcuts.vdf as Steam writes it: what each made-up shortcut opens now, (its program, its options). None: it's gone."""
    PLACES.update({int(k[1:]): v for k, v in what.items()})
    b = b"\0shortcuts\0"
    for i, (a, v) in enumerate(x for x in PLACES.items() if x[1]):
        exe, options = v if isinstance(v, tuple) else (v, "")
        b += b"\0%d\0\x02appid\0" % i + struct.pack("<I", a)
        for k, x in (("AppName", "Made up"), ("Exe", f'"{exe}"'), ("StartDir", ""), ("LaunchOptions", options)):
            b += b"\x01" + k.encode() + b"\0" + str(x).encode() + b"\0"
        b += b"\x08"
    for n in accounts:
        anew(m.STEAM / f"userdata/{n}/config/shortcuts.vdf", b + b"\x08\x08")


def row(i: int, w: float) -> dict:
    return {"sid": f"made-up-{w}-{i}", "at": f"2026-03-{1 + int(w) % 28:02d} {int(w) // 28:02d}:{i:02d}", "min": 20, "fps": 40, "low": 38, "target": 40, "w": w, "apu_n": 50, "preset": B.GOAL}


@contextlib.contextmanager
def shortcuts_only(**kept):
    """Those shortcuts and nothing else, as they're on disk when the plugin has just started: {id: (the APU watts its 6 sessions drew, whose it's noted to be)}."""
    was = {f: f.read_bytes() if f.exists() else None for f in (m.SESSIONS, m.INSTALLS, m.EVIDENCE)}
    PLACES.clear()
    ids = {int(k[1:]): v for k, v in kept.items()}
    for f in was:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.unlink(missing_ok=True)
    m.APPLIED_DIR.mkdir(parents=True, exist_ok=True)
    m.SESSIONS.write_text(json.dumps({str(a): [row(i, w) for i in range(6)] for a, (w, _) in ids.items()}))
    opens(**{f"a{a}": exe for a, (_, exe) in ids.items()})
    for a, (_, exe) in ids.items():
        m._last_file(a).write_text(json.dumps({"preset": B.GOAL, "goal_key": B.GOAL}))
        eq(m._other_program(a), False)  # (as at start: whose it is gets noted)
    m._PROOFS_SEEN.clear(), m._HANDS.clear()
    try:
        yield
    finally:
        for f, b in was.items():
            f.unlink(missing_ok=True) if b is None else f.write_bytes(b)
        for a in ids:
            m._last_file(a).unlink(missing_ok=True)
        for n in ("1", "2"):
            (m.STEAM / f"userdata/{n}/config/shortcuts.vdf").unlink(missing_ok=True)


def told(d: dict) -> list:
    """[games, sessions, its middle watts, what's left out for not knowing whose it is]"""
    return [d["games"]["total"], d["sessions"]["total"], d["metrics"]["apu_w"]["p50"], d["left_out"].get("unsure_owner")]


A, C = 3100400001, 3100400002


@test
def a_shortcut_that_opens_another_game_isnt_counted():
    """A's sessions drew 25 W and C's 5: with A opening another game, only C's are told, and nothing's put away nor noted. Then as it was, and as the panel sees to it."""
    alfa, bravo, other = program("Alfa"), program("Bravo"), program("Other")
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        eq(told(asked()), [2, 12, 25, 0], "each its own")
        cases = {"another program": dict(a3100400001=bravo), "gone": dict(a3100400001=None), "other options": dict(a3100400001=(alfa, "OTHER=1 %command%")),
                 "a program that isn't there": dict(a3100400001=alfa.parent / "nowhere.exe")}
        for why, now in cases.items():
            opens(**now)
            was, note = on_disk(), m.INSTALLS.read_text()
            d = asked()
            eq(told(d), [1, 6, 5, 7], why)
            eq([on_disk() == was, m.INSTALLS.read_text() == note, m._HANDS], [True, True, {}], f"{why}: nothing's written, moved nor given to the other one")
            opens(a3100400001=alfa)
            eq(told(asked()), [2, 12, 25, 0], f"{why}, and back")
        opens(a3100400001=bravo)
        asyncio.run(m.Plugin().get_game(A))  # the panel does settle it: Alfa's is put away, and Bravo has nothing yet
        eq(told(asked()), [2, 6, 5, 0], "nothing of Alfa's, and Bravo's own state")
        opens(a3100400001=alfa)
        asyncio.run(m.Plugin().get_game(A))
        eq(told(asked()), [2, 12, 25, 0], "and it's back whole")


@test
def one_whose_owner_cant_be_told_isnt_counted():
    alfa, other = program("Alfa"), program("Other")
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        m.INSTALLS.write_text(json.dumps({str(C): json.loads(m.INSTALLS.read_text())[str(C)]}))
        was = on_disk()
        eq([told(asked()), on_disk() == was], [[1, 6, 5, 7], True], "nobody's yet: an update from before it was noted, never looked at")
        m.INSTALLS.write_text("{not whole")
        with for_now(m, "BAD_S", 0):
            was = on_disk()
            eq([told(asked()), on_disk() == was], [[0, 0, None, 14], True], "the note itself")
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        f = m.STEAM / "userdata/1/config/shortcuts.vdf"
        f.write_bytes(f.read_bytes()[:-9])
        was = on_disk()
        eq([told(asked()), on_disk() == was], [[0, 0, None, 14], True], "Steam's file, half written")
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        opens(accounts=("2",), a3100400001=program("Bravo"))
        was = on_disk()
        eq([told(asked()), on_disk() == was], [[1, 6, 5, 7], True], "two accounts that disagree")
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        note = json.loads(m.INSTALLS.read_text())
        note[str(A)]["moving"] = {"from": m._tenant(note[str(A)]), "to": dict(note[str(A)]), "in": True}
        m.INSTALLS.write_text(json.dumps(note))
        was = on_disk()
        eq([told(asked()), on_disk() == was], [[1, 6, 5, 7], True], "a change of hands cut short")


@test
def a_shortcut_that_changes_while_its_read():
    alfa, bravo, other = program("Alfa"), program("Bravo"), program("Other")

    def during(what, times=1):
        """What's told when that happens as A's (its last ones) being looked at"""
        n = [0]

        def look(a, *x, **k):
            ev = real(a, *x, **k)
            if a == A and n[0] < times:
                n[0] += 1
                what(n[0])
            return ev
        with for_now(m, "_game_eval", look) as real:
            return told(asked()), n[0]

    def setting(exe):
        return lambda n: opens(a3100400001=exe)

    def settled(n):
        opens(a3100400001=bravo)
        with for_now(m, "_ONLY_LOOKING", type("Off", (), {"get": lambda s: False})()):
            m.Plugin()._settle_install(A)  # another call of the panel's saw to it meanwhile: 25 W are Alfa's, put away

    def there_and_back(n):
        opens(a3100400001=bravo), opens(a3100400001=alfa)
    for what, want in ((setting(bravo), [1, 6, 5, 7]), (there_and_back, [2, 12, 25, 0]), (settled, [2, 6, 5, 0])):
        with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
            eq(during(what), (want, 1))
    with shortcuts_only(a3100400001=(25, alfa), a3100400002=(5, other)):
        got, n = during(there_and_back, 99)
        eq([got, n], [[0, 0, None, 14], m.READ_TRIES], "Steam's file, that has them all, is written at every look: neither is told, nor looked at for ever")


@test
def sessions_under_no_games_id_arent_counted():
    with shortcuts_only(a3100400002=(5, program("Other"))):
        m.SESSIONS.write_text(json.dumps({**json.loads(m.SESSIONS.read_text()), "ZQX": [row(i, 25) for i in range(6)], "": "damaged"}))
        d = asked()
        eq([told(d), d["left_out"]["damaged"]], [[1, 6, 5, 7], 0])
        assert "ZQX" not in D.text(d)


@test
def nothing_of_whose_shortcut_it_is():
    """What's left out is only one more number, however many there are, and its size has the same end."""
    alfa, bravo = program("AlfaZQX"), program("BravoZQX")
    ids = {f"a{3100500000 + i}": (1 + i, alfa) for i in range(60)}
    with shortcuts_only(**ids):
        opens(**{k: (bravo, "TOKEN=ZQXsecret %command%") for k in ids})
        d = asked()
    eq(told(d), [0, 0, None, 60 * 7])
    text = D.text(d)
    for mark in ("ZQX", "Alfa", "Bravo", "made-up", "31005", str(B.OWN), "2026-"):
        assert mark not in text, mark
    eq(set(re.findall(r'"([^"]*)"', text)), set(re.findall(r'"([^"]*)"', D.text(D.build({"device": "rog_ally_x"})))))


@test
def nothing_played_yet():
    was = on_disk()
    d = asked()
    eq(on_disk() == was, True, "nor is a folder made")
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
    eq([d["device"], d["games"]["total"], sum(d["games"]["states"].values()), d["sessions"]["total"], sum(d["left_out"].values())], ["rog_ally_x", 2, 2, 7, 1], "nobody knows whose the shortcut's is")
    eq(d["left_out"]["unsure_owner"], 1)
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
    assert d["left_out"]["damaged"] >= 1 and d["games"]["total"] + d["left_out"]["damaged"] == n - d["left_out"]["unsure_owner"], d
    with for_now(m, "_get_last", lambda a: None), for_now(m, "_load_profile", lambda a: 1 / 0):
        eq(sum(asked()["left_out"].values()), n, "nor its profile")


@contextlib.contextmanager
def crowd(games: int, shortcuts: int = 0, last=lambda a: {"preset": B.GOAL}, held=lambda a: 1, sure=lambda a: True, look=lambda a: None):
    """That many made-up games and, after them (their ids are higher), shortcuts, with nothing on disk. Each is looked at → how many times, by its id."""
    ids = [*range(5000, 5000 + games), *(m.STEAM_SHORTCUT_MIN + i for i in range(shortcuts))]
    looks = {}

    def seen(a, *x, **k):
        looks[a] = looks.get(a, 0) + 1
        look(a)
        return ev
    ev = {"state": {"code": "applied"}, "caps": {}}
    with contextlib.ExitStack() as s:
        for name, f in (("_sessions_all", lambda: {}), ("_game_ids", lambda every: set(ids)), ("_get_last", last), ("_load_profile", lambda a: None), ("_game_eval", seen),
                        ("_held", lambda a: held(a) if a >= m.STEAM_SHORTCUT_MIN else None), ("_surely_its_own", lambda a: a < m.STEAM_SHORTCUT_MIN or sure(a))):
            s.enter_context(for_now(m, name, f))
        yield looks


def places(d: dict) -> list:
    """[games told, damaged, too many, of an uncertain owner]"""
    return [d["games"]["total"], *(d["left_out"][k] for k in ("damaged", "too_many", "unsure_owner"))]


@test
def a_place_that_is_left_is_the_next_ones():
    """1000 games fill the diagnosis: a shortcut after them that ends up not being told leaves its place to one that is, and it isn't taken for a damaged one."""
    def answers(*xs):
        it = iter(xs)
        return lambda a: next(it)
    n = D.MAX_ROWS
    for why, k, want in (
            ("its owner's sure, and it isn't once it's read again", {"held": answers(1, 2, 2, 2), "sure": answers(True, False)}, [n, 0, 0, 1]),
            ("not sure from the start", {"sure": lambda a: False}, [n, 0, 0, 1]),
            ("its own, with nothing to tell", {"last": lambda a: None if a >= m.STEAM_SHORTCUT_MIN else {"preset": B.GOAL}}, [n, 0, 0, 0]),
            ("its own, with something to tell once it's read again", {"held": answers(1, 2, 2, 2), "last": lambda a, first=[1]: None if a >= m.STEAM_SHORTCUT_MIN and first and first.pop() else {"preset": B.GOAL}}, [n, 0, 1, 0]),
            ("not sure, and it is once it's read again: the one looked at in its place isn't told", {"held": answers(1, 2, 2, 2), "sure": answers(False, True)}, [n, 0, 1, 0]),
            ("never the same", {"held": lambda a, i=itertools.count(): next(i)}, [n, 0, 0, 1])):
        with crowd(n, 1, **k):
            eq(places(asked()), want, why)
    with crowd(n + 3, 1, held=answers(1, 2, 2, 2), sure=answers(True, False)) as looks:
        eq(places(asked()), [n, 0, 3, 1], "and there are more")
        eq([max(looks), 5002 in looks, 5003 in looks, max(looks.values())], [m.STEAM_SHORTCUT_MIN, False, True, 1], "only the next one is looked at, and none twice")


@test
def a_damaged_one_is_damaged_and_no_more():
    """One that can't be looked at has its place: it isn't one too many, nor the other way round."""
    def bad(a):
        if a == 5002:
            raise ValueError("made up")
    n = D.MAX_ROWS
    with crowd(n + 2, 1, look=bad, sure=lambda a: False):
        eq(places(asked()), [n - 1, 1, 2, 1])
    with crowd(n + 2, 0, last=lambda a: bad(a) or {"preset": B.GOAL}) as looks:
        eq([places(asked()), 5002 in looks], [[n - 1, 1, 2, 0], False], "nor its notes")
    with crowd(n + 2, 0, look=lambda a: bad(a + 1)):
        eq(places(asked()), [n, 0, 2, 0], "one that isn't among the last ones isn't looked at")


@test
def places_are_filled_with_an_end():
    """Shortcuts that take each other's place and go one by one, or all at once: the games get to be told, and it doesn't go on for ever."""
    n, turn = 20, itertools.count()
    with for_now(D, "MAX_ROWS", n):
        with crowd(n, 3 * n, held=lambda a: next(turn)) as looks:
            eq(places(asked()), [n, 0, 0, 3 * n], "Steam's file, written at every look")
            assert max(looks.values()) <= m.READ_TRIES and sum(looks.values()) == (m.READ_TRIES + 1) * n, looks
        hands = {}

        def touched(a):
            if a >= m.STEAM_SHORTCUT_MIN:
                hands[a] = hands.get(a, 0) + 1
        with crowd(n, 9 * n, held=lambda a: hands.get(a, 0), look=touched) as looks:
            d = asked()
        eq([sum(looks.values()), max(looks.values()), d["games"]["total"], d["left_out"]["damaged"]], [(m.READ_TRIES + 1) * n, m.READ_TRIES, n, 0], "each changes as it's looked at")
        eq(d["games"]["total"] + d["left_out"]["too_many"] + d["left_out"]["unsure_owner"], 10 * n, "all are counted")
        hands.clear()
        with crowd(n, 9 * n, held=lambda a: hands.get(a, 0), look=lambda a: a % 7 and touched(a)) as looks:
            d = asked()
        eq([sum(k for a, k in looks.items() if a >= m.STEAM_SHORTCUT_MIN), max(looks.values()), d["games"]["total"], d["left_out"]["damaged"]], [m.READ_TRIES * n, m.READ_TRIES, n, 0], "some don't: the looks end halfway through")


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


class Asked:
    """What one diagnosis takes: how many times it looks at the screen and the charger, and reads and works out installs.json"""

    def __init__(self, screen=lambda n: "own", plugged=lambda n: False):
        self.n = dict.fromkeys(("screen", "plugged", "read", "worked"), 0)
        self.of = {"screen": screen, "plugged": plugged}

    def tell(self, k):
        self.n[k] += 1
        return self.of[k](self.n[k])

    @contextlib.contextmanager
    def __call__(self):
        me, real, said = self, m.json.loads, []

        class Installs(type(m.INSTALLS)):
            def read_text(self, *x, **k):
                me.n["read"] += 1
                said.append(super().read_text(*x, **k))
                return said[-1]

        def loads(x, *a, **k):
            me.n["worked"] += any(x is t for t in said)
            return real(x, *a, **k)
        self.n.update(dict.fromkeys(self.n, 0))
        with for_now(m, "_screen_now", lambda: me.tell("screen")), for_now(m, "_plugged_now", lambda b=None: me.tell("plugged")), for_now(m, "INSTALLS", Installs(m.INSTALLS)), for_now(m.json, "loads", loads):
            yield self.n


@contextlib.contextmanager
def played(n: int):
    """Only n Steam games, played twice each, with something noted of each in installs.json. Of every third one nothing's kept but its sessions"""
    ids = [B.game() for _ in range(n)]
    files = (m.SESSIONS, m.INSTALLS, m.EVIDENCE)
    was, lasts = {f: f.read_bytes() if f.exists() else None for f in files}, {a: m._last_file(a).read_bytes() for a in ids}
    m.EVIDENCE.unlink(missing_ok=True)
    m.SESSIONS.write_text(json.dumps({str(a): [row(i, 5 + k) for i in range(2)] for k, a in enumerate(ids)}))
    m.INSTALLS.write_text(json.dumps({str(a): {"native": False} for a in ids}))
    for a in ids[2::3]:
        m._last_file(a).unlink()
    try:
        with for_now(m, "_game_ids", lambda every: set(ids)):
            yield ids
    finally:
        for f, b in was.items():
            f.unlink(missing_ok=True) if b is None else f.write_bytes(b)
        for a, b in lasts.items():
            m._last_file(a).write_bytes(b)


@test
def installs_is_worked_out_once_and_the_sensors_looked_at_once():
    """The screen and the charger are looked at once for all of them, and installs.json, that has them all, is worked out once: it's read as many times as ever, so that a change is seen. Only that's counted: not what reading and comparing it takes"""
    reads = []
    for n in (1, 3, 9):
        with played(n), Asked()() as took:
            was = on_disk()
            d = asked()
            eq(on_disk() == was, True, "nothing's written")
        eq([d["games"]["total"], d["left_out"]["damaged"], took["screen"], took["plugged"], took["worked"]], [n, 0, 1, 1, 1], f"{n} games")
        reads.append(took["read"] / n)
    assert min(reads) >= 5, f"it's still read for each: {reads}"
    with for_now(m, "_game_ids", lambda every: set()), Asked()() as took:
        asked()
        eq([took["screen"], took["plugged"], took["worked"]], [0, 0, 0], "with no games there's nothing to look at it for")


@test
def nothing_of_it_is_left_for_the_next_one():
    with played(3) as ids, Asked(plugged=lambda n: n > 1)() as took:
        looks = []
        with for_now(m, "_game_eval", lambda a, *x, **k: (looks.append(dict(m._here())), real(a, *x, **k))[1]) as real:
            asked()
            eq([took["screen"], took["plugged"], took["worked"], m._HERE.get(), m._INSTALLS_SAID.get()], [1, 1, 1, None, None])
            m.INSTALLS.write_text(json.dumps({str(a): {"native": True} for a in ids}))
            asked()
        eq([took["screen"], took["plugged"], took["worked"]], [2, 2, 2], "asked again, it looks again")
        asked()
        eq([took["screen"], took["plugged"], took["worked"]], [3, 3, 3], "and also with everything as it was")
        eq([x["plugged"] for x in looks], [False] * 3 + [True] * 3, "all of one by the same look, and the next one by its own")
        m._install_note(ids[0]), m._install_note(ids[0])
        eq(took["worked"], 5, "and out of it everything's as ever")


@test
def a_look_that_goes_wrong_is_one_games():
    def once(n):
        if n == 1:
            raise OSError("made up")
        return "own"
    with played(4) as ids:
        for a in ids:
            m._last_file(a).write_text(json.dumps({"preset": B.GOAL, "goal_key": B.GOAL}))
        with Asked(screen=once)() as took:
            d = asked()
        eq([d["games"]["total"], d["left_out"]["damaged"], took["screen"], took["plugged"]], [3, 1, 2, 1], "the next one looks, and it's good for the rest")


@test
def what_is_noted_of_them_is_what_the_file_says():
    """Changed by somebody else as the second one's looked at, with the same size and the same time: it's seen. And what looking would note, that isn't written, isn't taken for noted by the next one"""
    with played(4) as ids, Asked()() as took:
        f = m.INSTALLS
        f.write_text(json.dumps({str(a): {"native": 1} for a in ids}))
        got, same, st = [], [], f.stat()

        def look(a, *x, **k):  # (what fails in here is only told as a damaged game: it's all compared outside)
            got.append([m._install_note(b).get("native") for b in ids])
            got.append([m._install_note(a, native=3)["native"], m._install_note(a).get("native"), m._noted(a).get("native")])
            if len(got) == 4:
                f.write_text(json.dumps({str(b): {"native": 2} for b in ids}))
                m.os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
                same.append([getattr(f.stat(), k) == getattr(st, k) for k in ("st_size", "st_mtime_ns", "st_ino")])
            return real(a, *x, **k)
        with for_now(m, "_game_eval", look) as real:
            d = asked()
        eq([got, same], [[x for n in (1, 1, 2, 2) for x in ([n] * 4, [3, n, n])], [[True] * 3]])
        eq([took["worked"], d["games"]["total"], d["left_out"]["damaged"]], [2, 4, 0])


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
                      "parts": [*m.capabilities.COMPONENTS, *m.capabilities.METRICS], "figures": list(D.METRICS), "cap_reasons": D.CAP_REASONS, "verdict_reasons": D.VERDICT_REASONS, "session_reasons": D.SESSION_REASONS, "changes": D.CHANGES, "left": D.LEFT,
                      "bounds": D.METRICS, "limits": [D.MAX_BYTES, D.MAX_COUNT, D.ENOUGH, D.V], "consoles": {k: v["name"] for k, v in m.device.KNOWN.items()}}, indent=1) + "\n"
    if "--write" in sys.argv:
        f.write_text(now)
    eq(f.read_text(), now)


@test
def only_the_button_asks_for_it():
    who = [p.name for p in (ROOT / "src").rglob("*.ts*") if "diagnosis_preview" in p.read_text()]
    eq(who, ["diagnosisui.tsx"])
    ui = "".join((ROOT / "src" / n).read_text() for n in ("diagnosisui.tsx", "diagnosis.ts"))
    assert not re.search(r"fetch\(|localStorage|sendBeacon|XMLHttp|WebSocket|Navigate|console\.|toaster|execCommand|readText|clipboard\.read|createObjectURL|download", ui)
    eq(re.findall(r"onClick=\{\(\) => (\w+)\.current\.press\(\)\}", ui), ["c", "a"])  # the copy and the preview, each from its own button
    eq([len(re.findall(p, ui)) for p in (r"\.press\(\)", r"\.writeText\(", r"callable<")], [2, 1, 1])  # and from nowhere else; the copy asks the backend for nothing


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
