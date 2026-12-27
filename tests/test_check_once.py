"""The look at a game's graphics as it's closed (Plugin._check_graphics), by two processes at once, or as it's restored or applied again: one application is counted once, and nothing older is written over what there is.
Real processes over made-up files, stopped at a given step (test_two_backends.py's bench): nothing goes by how long anything takes.
Plain script:  python3 tests/test_check_once.py"""
import errno
import json
import sys
import time
from pathlib import Path

import test_two_backends as T
from test_last_record import Holds, cant
from test_two_backends import FS, GOAL, Backend, Gate, eq, m, run, says_if_it_waits, stops_at

TESTS = []
ALIEN = {"of a newer version": {"x": [1, None, "é"]}}


def test(f):
    TESTS.append(f)
    return f


def last(a) -> dict:
    return m._get_last(a) or {}


def applied(a) -> dict:
    return json.loads(m._applied_file(a).read_text())


def raw(a) -> list:
    return [f.read_bytes() if f.exists() else None for f in (m._applied_file(a), m._last_file(a))]


def alien(a):
    """Something nobody here knows, in both records"""
    for f in (m._applied_file(a), m._last_file(a)):
        f.write_text(json.dumps({**json.loads(f.read_text()), **ALIEN}))


def optimize(a):
    assert run(m.Plugin().apply_graphics(a, GOAL))["ok"]


def game():
    """Optimized once, a while ago. → (id, its file, the setting that's to be reset)"""
    a, f = T.queued()
    optimize(a)
    alien(a)
    return a, f, m._compare_applied(a, applied(a))[0]["gkey"]


def resets(a, f, value=None):
    """The game writes its own as it opens: every setting that was written is as it was, or this one"""
    f.write_text(T.INI if value is None else value)


def looks(a, told=None, saw=True):
    """The game's closed, after having changed them right as it opened. saw: this process was there as it did"""
    p, rec = m.Plugin(), m._get_applied(a) or {}
    t0 = max(time.time(), (m._applied_when(rec) or 0) + 1)
    p._watch_graphics = lambda *x: None  # (what it saw is given)
    p._gfx = {a: {"t0": t0, "first": {r["key"]: t0 + 1 for r in m._compare_applied(a, rec) if not r["kept"]}, "times": {}}} if saw else {}

    async def emit(name, what, appid, d):
        if told is not None and what == "status":
            told.append(json.loads(d))
    real, m.decky.emit = m.decky.emit, emit
    try:
        return run(p._check_graphics(a))
    finally:
        m.decky.emit = real


def as_it_looks(a, meanwhile) -> tuple:
    """`meanwhile` is done by another process with the files compared, and nothing noted yet. → (what it answered, what it told)"""
    at, on = Gate(), Gate()

    def work(says):
        real, told = m._compare_applied, []

        def compared(*x):
            out = real(*x)
            if sys._getframe(1).f_code.co_name == "run":  # (the check's own, on its thread)
                at.open(), on.wait()
            return out
        m._compare_applied = compared
        says(looks(a, told), told)
    A = Backend(work)
    try:
        at.wait()
        out = Backend(lambda says: (meanwhile(), says("done"))).end()
        eq(out, [["done"]])
        on.open()
        return tuple(A.end()[0])
    finally:
        A.kill()
        at.close(), on.close()


# ---------------------------------------------------------------- one application

@test
def two_at_once_count_one():
    """Both compared before either noted it: it's one suspicion, and what's told is the same. Everything else in both records stays"""
    a, f, k = game()
    resets(a, f)
    kept = len([x for x in m._compare_applied(a, applied(a)) if x["kept"]])
    ok, told = as_it_looks(a, lambda: looks(a))
    now, rec = last(a), applied(a)
    eq([ok, now.get("game_sets"), k in now["game_suspects"], now["suspected_at"][k] == rec["at"], [x["game_dropped"] for x in told]], [True, None, True, True, [False]])
    eq([now["verified"], now["total"]], [kept, len(rec["changes"])])
    eq([now["preset"], *({x: d[x] for x in ALIEN} for d in (now, rec))], [GOAL, ALIEN, ALIEN])
    assert k in rec["known"]


@test
def two_that_note_at_once():
    """One has the turn and is to write: the other waits for it, and counts nothing again"""
    a, f, k = game()
    resets(a, f)
    at, on, there = (Gate() for _ in range(3))
    A, B = Backend(lambda says: (stops_at(m, "_write_own", at, on), says(looks(a)))), None
    try:
        at.wait()
        B = Backend(lambda says: (setattr(m, "LAST_WAIT_LOOP", T.WAIT), says_if_it_waits(there), says(looks(a))))  # (for as long as it takes here: how long it's really waited for is test_last_record's)
        there.wait(), on.open()
        eq([A.end(), B.end()], [[[True]], [[True]]])
    finally:
        for x in (A, B):
            if x:
                x.kill()
        for g in (at, on, there):
            g.close()
    eq([last(a).get("game_sets"), k in last(a)["game_suspects"]], [None, True])


@test
def one_after_another_with_another_value():
    """The game resets it to something else at the next session, with nothing written again: it's still one application"""
    a, f, k = game()
    resets(a, f)
    looks(a)
    key, now = k.split("::")[1].split("/")[-1], f.read_text()
    line = next(x for x in now.splitlines() if x.startswith(key + "="))
    resets(a, f, now.replace(line, f"{key}=77"))
    if m._compare_applied(a, applied(a))[0]["now"] is None:
        raise AssertionError("the value isn't read")
    looks(a)
    eq([last(a).get("game_sets"), k in last(a)["game_suspects"], applied(a)["known"][k]], [None, True, "77"])


# ---------------------------------------------------------------- another application

@test
def applied_again_it_is_the_games():
    """Reset after two applications, whether by two processes at once or by one: it's the game's own, counted once, and not written again"""
    for both in (False, True):
        a, f, k = game()
        resets(a, f)
        looks(a)
        first = last(a)["suspected_at"][k]
        optimize(a)
        alien(a)
        assert applied(a)["at"] != first
        resets(a, f)
        kept = len([x for x in m._compare_applied(a, applied(a)) if x["kept"]])
        if both:
            ok, told = as_it_looks(a, lambda: looks(a))  # noqa: B023
        else:
            told = []
            ok = looks(a, told)
        now = last(a)
        eq([ok, k in now["game_sets"], k in now["game_suspects"], k in now["suspected_at"], k in applied(a)["known"], told[0]["game_dropped"]], [True, True, False, False, False, True], both)
        eq([now["verified"], now["total"], {x: now[x] for x in ALIEN}], [kept, len(applied(a)["changes"]) - len(now["game_sets"]), ALIEN], both)
        eq([x for x in m._compare_applied(a, applied(a)) if not x["kept"]], [], both)


@test
def restored_and_applied_again():
    """What's suspected outlives a Restore, and the next Optimize is another application"""
    a, f, k = game()
    resets(a, f)
    looks(a)
    assert run(m.Plugin().restore_last(a))["ok"]
    optimize(a)
    resets(a, f)
    looks(a)
    eq(k in last(a)["game_sets"], True)


@test
def one_that_cant_be_told_is_never_the_second():
    """Rebuilt (at 0), with no `at`, or with one that isn't a time; and a suspicion from before it was noted where: it goes on being a suspicion, until two that can be told apart"""
    for bad in (0, None, "x", True, -1, "missing"):
        a, f, k = game()
        resets(a, f)
        looks(a)
        rec = {**applied(a), "at": bad, "known": {}, "migrated": True}
        if bad == "missing":
            del rec["at"]
        m._applied_file(a).write_text(json.dumps(rec))
        first = last(a)["suspected_at"][k]
        assert looks(a)
        eq([last(a).get("game_sets"), last(a)["suspected_at"][k]], [None, first], bad)
    # noted by an earlier version: which one it was isn't known
    a, f, k = game()
    m._set_last(a, game_suspects=[k])
    resets(a, f)
    looks(a)
    eq([last(a).get("game_sets"), last(a)["suspected_at"][k] == applied(a)["at"]], [None, True])
    optimize(a)
    resets(a, f)
    looks(a)
    eq(k in last(a)["game_sets"], True)


# ---------------------------------------------------------------- what there is by then

@test
def restored_as_it_was_checked():
    """The record that was taken away doesn't come back, nor what it had verified; and nobody's told"""
    a, f, _ = game()
    resets(a, f)

    def restore():
        assert run(m.Plugin().restore_last(a))["ok"]
        (m.APPLIED_DIR / "seen").write_text(json.dumps([None if x is None else x.decode() for x in raw(a)]))
    eq(as_it_looks(a, restore), (False, []))
    had = json.loads((m.APPLIED_DIR / "seen").read_text())
    eq([None if x is None else x.decode() for x in raw(a)], had)
    eq([m._applied_file(a).exists(), last(a).get("verified"), last(a).get("game_suspects")], [False, None, None])


@test
def applied_again_as_it_was_checked():
    """By another Optimize: its record and what's noted of the game are the new one's, byte by byte"""
    a, f, _ = game()
    resets(a, f)

    def again():
        optimize(a)
        (m.APPLIED_DIR / "seen").write_text(json.dumps([x.decode() for x in raw(a)]))
    old = applied(a)["at"]
    eq(as_it_looks(a, again), (False, []))
    eq([[x.decode() for x in raw(a)], applied(a)["at"] != old], [json.loads((m.APPLIED_DIR / "seen").read_text()), True])


@test
def another_one_with_the_same_time():
    """`at` is the same (0 in both, or the clock was put back) and what was applied isn't: another preset, other settings, or something nobody here knows. Nothing's written over it, nor told"""
    for at in ("same", 0):
        for name, change in (("preset", lambda r: r.update(preset="bateria")), ("a value", lambda r: r["changes"][0].update(value="1234")), ("fewer", lambda r: r["changes"].pop()), ("unknown", lambda r: r.update(later=1))):
            a, f, _ = game()
            if at == 0:
                m._applied_file(a).write_text(json.dumps({**applied(a), "at": 0, "migrated": True}))
            resets(a, f)

            def other():
                rec = applied(a)  # noqa: B023
                change(rec)  # noqa: B023
                m._applied_file(a).write_text(json.dumps(rec))  # noqa: B023
            its = raw(a)[1]
            rec = applied(a)
            change(rec)
            eq(as_it_looks(a, other), (False, []), (at, name))
            eq([applied(a), raw(a)[1]], [rec, its], (at, name))


@test
def what_another_look_noted_stays():
    """The same application, looked at later by another process that saw another value: what that one noted isn't written over with what this one had seen"""
    a, f, k = game()
    resets(a, f)

    def later():
        rec = applied(a)
        rec["known"] = {k: "77"}
        m._applied_file(a).write_text(json.dumps(rec))
    ok, _ = as_it_looks(a, later)
    eq([ok, applied(a)["known"][k], k in (last(a).get("game_suspects") or [])], [True, "77", True])


@test
def by_one_that_didnt_see_it_opened():
    """Another process, that began with the game open and can't tell who changed it, looks first: the one that saw it still counts it, as a suspicion and, after another application, as the game's own"""
    a, f, k = game()

    def older():
        m._applied_file(a).write_text(json.dumps({**applied(a), "at": applied(a)["at"] - 999}))
    older(), resets(a, f)
    as_it_looks(a, lambda: looks(a, saw=False))
    eq([last(a).get("game_sets"), k in last(a)["game_suspects"]], [None, True])
    optimize(a), older(), resets(a, f)
    as_it_looks(a, lambda: looks(a, saw=False))
    eq([k in last(a)["game_sets"], k in applied(a)["known"]], [True, False])


@test
def never_more_kept_than_there_are():
    """What one saw as kept, right before the game wrote it, another one found to be the game's own: it's in neither number, noted or told"""
    a, f, k = game()
    resets(a, f)
    looks(a)
    optimize(a)
    n = len(m._compare_applied(a, applied(a)))

    def then():
        resets(a, f)
        looks(a)
    ok, told = as_it_looks(a, then)
    now = last(a)
    assert ok and k in now["game_sets"]
    n -= len(now["game_sets"])
    eq([[now["verified"], now["total"]], [told[0]["kept"], told[0]["total"]]], [[n, n], [n, n]])


@test
def rebuilt_as_its_restored_or_applied():
    """At the start, the record of what an old version applied is worked out as another process restores it, or applies again: what that one leaves stays. With nobody else, it's rebuilt"""
    real = m._load_profile
    for what in ("restored", "applied", "nobody"):
        a, f, _ = game()
        files = applied(a)["changes"]
        rec = m._applied_file(a).read_bytes()
        m._applied_file(a).unlink()
        n = []

        def compared(*x):
            if x[0] == a and not n:  # noqa: B023
                n.append(1)  # noqa: B023
                if what == "restored":  # noqa: B023
                    Backend(lambda says: m._change_last(a, lambda d: d.pop("preset"))).end()  # noqa: B023
                elif what == "applied":  # noqa: B023
                    Backend(lambda says: m._applied_file(a).write_bytes(rec) and None).end()  # noqa: B023
            return was(*x)  # noqa: B023
        was, m._compare_applied = m._compare_applied, compared
        m._load_profile = lambda x: {"presets": {GOAL: {"files": files}}}  # noqa: B023
        try:
            m._migrate_applied()
        finally:
            m._compare_applied, m._load_profile = was, real
        assert n, what
        if what == "nobody":
            eq([applied(a)["at"], applied(a)["migrated"]], [0, True])
        else:
            eq(m._applied_file(a).read_bytes() if m._applied_file(a).exists() else None, rec if what == "applied" else None, what)


def from_before(what="steam"):
    """A game optimized by a version that didn't keep the record of what was applied. → (id, what its profile writes)"""
    if what == "steam":
        a = game()[0]
    else:
        a = T.shortcut()[0]
        optimize(a)
    files = applied(a)["changes"]
    m._applied_file(a).unlink()
    return a, files


def starts(files, hook=None):
    """The plugin starts: its data are brought up to date. files: {id: what its profile writes}; hook(id) as each one's compared. → the version they're at"""
    real = m._load_profile, m._compare_applied

    def compared(appid, rec):
        if hook:
            hook(appid)
        return real[1](appid, rec)
    m._load_profile, m._compare_applied = lambda x: {"presets": {GOAL: {"files": files.get(x) or []}}}, compared
    try:
        m._migrate_data()
    finally:
        m._load_profile, m._compare_applied = real
    return m.datastore.read_version(VERSION.parent)


VERSION = Path(m.decky.DECKY_PLUGIN_SETTINGS_DIR) / m.datastore.VERSION_FILE
COPIES = Path(m.decky.DECKY_PLUGIN_RUNTIME_DIR) / m.datastore.SNAPSHOTS


@test
def rebuilt_at_the_next_start():
    """Two games of an old version, and one of them can't be seen to as the plugin starts: another process has the records, or whose it is can't be read. The other one is rebuilt all the same, and the data aren't taken for up to date. At the next start that one's rebuilt, unless it was restored or applied again in between; what the other one has by then stays; and it's all from the one copy made before"""
    wait = m.LAST_WAIT, m.LAST_WAIT_LOOP
    for why in ("held", "no owner"):
        for between in ("nothing", "restored", "applied"):
            VERSION.unlink(missing_ok=True)
            for x in COPIES.glob("*") if COPIES.is_dir() else ():
                x.unlink()
            (a, one), (b, two) = from_before("steam" if why == "held" else "shortcut"), from_before()
            held = []

            def hook(appid):
                if appid == a:  # noqa: B023
                    held.append(Holds().__enter__())  # noqa: B023
                elif held:  # noqa: B023
                    held.pop().__exit__()  # noqa: B023
            m.LAST_WAIT = m.LAST_WAIT_LOOP = 0.05
            back = cant(m.INSTALLS) if why == "no owner" else None
            try:
                v = starts({a: one, b: two}, hook if why == "held" else None)
            finally:
                m.LAST_WAIT, m.LAST_WAIT_LOOP = wait
                for x in held:
                    x.__exit__()
                if back:
                    back()
            at = (why, between)
            eq([v, m._applied_file(a).exists(), applied(b)["migrated"]], [None, False, True], at)
            copies = {x.name: x.read_bytes() for x in COPIES.iterdir()}
            eq(len(copies), 1, at)
            if between == "restored":
                assert run(m.Plugin().restore_last(a))["ok"], at
            elif between == "applied":
                optimize(a)
            m._applied_file(b).write_text(json.dumps({**applied(b), "at": 5, **ALIEN}))  # (applied since)
            was = {x: raw(x) for x in (a, b)}
            eq(starts({a: one, b: two}), 1, at)
            eq([raw(b) == was[b], {x.name: x.read_bytes() for x in COPIES.iterdir()} == copies], [True, True], at)
            if between == "nothing":
                eq([applied(a)["at"], applied(a)["migrated"], len(applied(a)["changes"])], [0, True, len(one)], at)
            else:
                eq([raw(a) == was[a], m._applied_file(a).exists()], [True, between == "applied"], at)


@test
def not_as_its_written_isnt_waited_for():
    """What says whose a shortcut is, or a game's record, isn't as it's written, and won't be: that game is left, the other one is rebuilt, and the data are up to date. They aren't tried at every start for ever"""
    for what in ("installs", "installs, a list", "installs, a folder", "record"):
        VERSION.unlink(missing_ok=True)
        (a, one), (b, two) = from_before("steam" if what == "record" else "shortcut"), from_before()
        f = m._last_file(a) if what == "record" else m.INSTALLS
        whole = f.read_bytes()
        if what.endswith("folder"):
            f.unlink(), f.mkdir()
        else:
            f.write_bytes(b"[]" if what.endswith("list") else whole[:-3])
        try:
            eq([starts({a: one, b: two}), applied(b)["migrated"], m._applied_file(a).exists()], [1, True, False], what)
        finally:
            if f.is_dir():
                f.rmdir()
            f.write_bytes(whole)


@test
def nothing_to_rebuild_waits_for_nobody():
    """Whose a shortcut is can't be read as the plugin starts, but it has its record, or nothing applied: the data are up to date. And with one to rebuild, that the plugin isn't allowed to read it won't change by itself: they are too"""
    for f in m.APPLIED_DIR.glob("*.last.json"):  # (what the tests before left to be rebuilt)
        if not (m.APPLIED_DIR / f.name.replace(".last.", ".")).exists():
            f.unlink()
    optimize(T.shortcut()[0])
    m._set_last(T.shortcut()[0], gfx_pending=None)
    VERSION.unlink(missing_ok=True)
    back = cant(m.INSTALLS)
    try:
        eq(starts({}), 1)
    finally:
        back()
    c, files = from_before("shortcut")
    for code, version in ((errno.EACCES, 1), (errno.EPERM, 1), (errno.EIO, None)):
        VERSION.unlink(missing_ok=True)
        real = Path.read_text

        def text(self, *x, **k):
            if self == m.INSTALLS:
                raise OSError(code, "made up")  # noqa: B023
            return real(self, *x, **k)  # noqa: B023
        Path.read_text = text
        try:
            eq([starts({c: files}), m._applied_file(c).exists()], [version, False], code)
        finally:
            Path.read_text = real
    eq([starts({c: files}), applied(c)["migrated"]], [1, True])


@test
def chosen_as_it_was_checked():
    """What the player chooses meanwhile, or is left queued, stays; and what was seen is noted"""
    a, f, k = game()
    resets(a, f)
    ok, _ = as_it_looks(a, lambda: m._set_last(a, fps_target=45, gfx_pending="bateria", gfx_req="new"))
    now = last(a)
    eq([ok, now["fps_target"], now["gfx_pending"], now["gfx_req"], k in now["game_suspects"]], [True, 45, "bateria", "new", True])


@test
def with_no_turn_or_no_room():
    """The turn doesn't come, or the game's record can't be read or written: both stay byte by byte, and the next close counts as the first. If it's the application's that can't be written, what's noted already says which one it was: it isn't counted twice"""
    a, f, k = game()
    resets(a, f)
    whole = raw(a)

    def full(*x, **y):
        raise OSError(28, "made up")
    real_turn = m.LAST_WAIT_LOOP, FS.turn
    for name, target, fails in (("turn", FS, "turn"), ("read", m, "_to_change"), ("write", m, "_write_own")):
        real = getattr(target, fails)
        m.LAST_WAIT_LOOP = 0.05
        setattr(target, fails, (lambda *x, **y: (_ for _ in ()).throw(BlockingIOError(11, "made up"))) if name == "turn" else full)
        try:
            looks(a)
            raise AssertionError(f"{name}: it was hushed")
        except OSError:
            pass
        finally:
            setattr(target, fails, real)
            m.LAST_WAIT_LOOP = real_turn[0]
        eq(raw(a), whole, name)
    real = m._write_own

    def half(path, text):
        if path == m._applied_file(a):
            raise OSError(28, "made up")
        return real(path, text)
    m._write_own = half
    try:
        looks(a)
        raise AssertionError("it was hushed")
    except OSError:
        pass
    finally:
        m._write_own = real
    looks(a)
    eq([last(a).get("game_sets"), k in last(a)["game_suspects"], k in applied(a)["known"]], [None, True, True])


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                at.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900], flush=True)
        finally:
            for x in list(T.ALIVE):
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
