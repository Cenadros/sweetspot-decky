"""The graphics values the player set themselves, when their file can't be read or is damaged: that isn't having set none. Optimize writes nothing in their place, what's queued
waits, setting another one loses none, the editor shows no others, and nothing's learned from a session closed like that. Made-up games in a folder of the run's own.  Usage: python3 tests/test_own_values.py"""
import contextlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_raise_applied as RA  # noqa: E402
import watch_bench as W  # noqa: E402
from test_origin_real import SHORT, SPARE, entries, go  # noqa: E402
from test_session_ids import GOAL, R, S, eq, file_of, game, m, rows as kept_rows, run  # noqa: E402

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def kept(a) -> Path:
    return m.OVERRIDES_DIR / f"{a}.json"


def captured(a) -> Path:
    return m.CAPTURES_DIR / f"{a}.json"


def with_captures() -> tuple:
    """A game whose settings the player captured as they had them, for each of two priorities, and has others in its file since. → (id, what's kept)"""
    a = game()
    f = file_of(a)
    was = f.read_text()
    f.write_text(re.sub(r"ShadowQuality=\w+", "ShadowQuality=0", was))
    for goal in (GOAL, "calidad"):
        eq(run(m.Plugin().capture_preset(a, goal))["ok"], True)
    f.write_text(was)
    return a, json.loads(captured(a).read_text())


def theirs() -> tuple:
    """A game with a value of the player's in each of two priorities. → (id, what they set)"""
    a, p = game(), m.Plugin()
    run(p.set_override(a, GOAL, S, "0"))
    run(p.set_override(a, "calidad", R, "1"))
    return a, {GOAL: {S: "0"}, "calidad": {R: "1"}}


@contextlib.contextmanager
def unread(a, e=None, path=None):
    path = path or kept(a)
    real = Path.read_text

    def read(self, *x, **k):
        if self == path:
            raise e or OSError(5, "made up")
        return real(self, *x, **k)
    Path.read_text = read
    raw, Path.read_bytes = Path.read_bytes, lambda self: read(self).encode() if self == path else raw(self)
    try:
        yield
    finally:
        Path.read_text, Path.read_bytes = real, raw


@contextlib.contextmanager
def out_of_reach(path):
    """Not even whether it's there can be told: it isn't let through to it. (Path.exists() says no from Python 3.14 on, and raises before.)"""
    real = os.stat

    def stat(p, *x, **k):
        if str(p) == str(path):
            raise PermissionError(13, "made up")
        return real(p, *x, **k)
    os.stat = stat
    try:
        with unread(None, PermissionError(13, "made up"), path):
            yield
    finally:
        os.stat = real


@contextlib.contextmanager
def damaged(a, text, path=None):
    path = path or kept(a)
    was = path.read_text()
    path.write_text(text)
    try:
        yield
    finally:
        path.write_text(was)


def ways(a) -> dict:
    return {"unread": lambda: unread(a), "cut short": lambda: damaged(a, kept(a).read_text()[:-6]), "empty": lambda: damaged(a, ""), "another shape": lambda: damaged(a, "[]")}


@test
def optimize_writes_nothing_in_their_place():
    """Seen with it unread too, so that what's asked for is just what'd be written. Then it's back, and theirs is what's written."""
    for name in ways(0):
        a, _ = theirs()
        before, p = file_of(a).read_text(), m.Plugin()
        with ways(a)[name]():
            saw = m._proposal(m._load_profile(a), GOAL)
            r = run(p.apply_graphics(a, GOAL, saw, m._accepted_for(a)))
            eq([r["ok"], r["code"], file_of(a).read_text() == before, m._stamps(a)], [False, "context_unknown", True, []], name)
            eq([run(p.queue_graphics(a, GOAL, saw, m._accepted_for(a))), (m._get_last(a) or {}).get("gfx_pending")], [False, None], name)
        eq([run(p.apply_graphics(a, GOAL))["ok"], "ShadowQuality=0" in file_of(a).read_text()], [True, True], name)


@test
def whats_queued_waits():
    a, _ = theirs()
    before, p = file_of(a).read_text(), m.Plugin()
    assert run(p.queue_graphics(a, GOAL, m._proposal(m._load_profile(a), GOAL), m._accepted_for(a))) is True
    with unread(a), no_wait():
        run(p._apply_queued(a, GOAL))
    eq([file_of(a).read_text() == before, m._get_last(a)["gfx_pending"]], [True, GOAL])
    run(p._apply_queued(a, GOAL))
    eq(["ShadowQuality=0" in file_of(a).read_text(), m._get_last(a).get("gfx_pending")], [True, None])


@contextlib.contextmanager
def no_wait():
    was, m.CONTEXT_WAIT = m.CONTEXT_WAIT, 0
    try:
        yield
    finally:
        m.CONTEXT_WAIT = was


CHANGES = {"set": (lambda p, a: p.set_override(a, GOAL, R, "1"), {GOAL: {R: "1"}}), "clear": (lambda p, a: p.clear_overrides(a, GOAL), {})}


def refused(a, change):
    try:
        run(change(m.Plugin(), a))
    except OSError:
        return
    raise AssertionError("it was said to be done")


def there(a) -> dict:
    """All that's kept of the game's own values, byte by byte."""
    return {x.name: x.read_bytes() for x in m.OVERRIDES_DIR.iterdir() if x.name.startswith((f"{a}.", f".{a}."))}


@test
def another_value_loses_none():
    """It can't be read for a moment: nothing's written, nor set aside. The next time it's done, and the other priority's stays."""
    for name, (change, _) in CHANGES.items():
        for e in (PermissionError(13, "made up"), OSError(5, "made up")):
            a, had = theirs()
            was = there(a)
            with unread(a, e):
                refused(a, change)
            eq(there(a), was, (name, e))
            run(change(m.Plugin(), a))
            eq([json.loads(kept(a).read_text())["calidad"], len(there(a))], [had["calidad"], 1], (name, e))


@test
def damaged_its_kept_whole():
    """Whatever it had, also what isn't text."""
    for name, (change, left) in CHANGES.items():
        for cut in (lambda b: b[:-6], lambda b: b"\xff\x00\r\n" + b, lambda b: b"[]\r\n"):
            a, _ = theirs()
            kept(a).write_bytes(raw := cut(kept(a).read_bytes()))
            run(change(m.Plugin(), a))
            now = there(a)
            eq([json.loads(now.pop(kept(a).name)), list(now.values()), all(".damaged-" in n for n in now)], [left, [raw], True], (name, raw))


@test
def it_cant_be_saved():
    """Neither whole nor damaged is it lost, nor out of its place: gone from there, it'd be as if they had set none."""
    real = m.os.replace
    for name, (change, _) in CHANGES.items():
        for bad in (False, True):
            for what in ("saved", "copied", "either") if bad else ("saved",):  # damaged, its copy may be what can't be kept
                a, _ = theirs()
                if bad:
                    kept(a).write_bytes(kept(a).read_bytes()[:-6])
                raw = kept(a).read_bytes()

                def fails(src, dst):
                    if what != "copied" and Path(dst) == kept(a) or what != "saved" and ".damaged-" in Path(dst).name:
                        raise OSError(28, "made up")
                    return real(src, dst)
                m.os.replace = fails
                try:
                    refused(a, change)
                finally:
                    m.os.replace = real
                now = there(a)
                eq([now.pop(kept(a).name, None), set(now.values()) <= {raw}, any(".tmp" in n for n in now)], [raw, True, False], (name, bad, what))
                if bad:
                    eq(run(m.Plugin().apply_graphics(a, GOAL))["ok"], False, (name, what))


@test
def with_none_or_as_ever():
    """None set, and a file that has none left, are none: Optimize works, and so do setting and clearing."""
    a, p = game(), m.Plugin()
    eq(kept(a).exists(), False)
    eq(run(p.apply_graphics(a, GOAL, m._proposal(m._load_profile(a), GOAL), m._accepted_for(a)))["ok"], True)
    run(p.set_override(a, GOAL, S, "0")), run(p.clear_overrides(a, GOAL))
    eq([json.loads(kept(a).read_text()), run(p.apply_graphics(a, GOAL))["ok"]], [{}, True])
    a = game()
    f = m.PROFILES_DIR / f"{a}.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "own_unread": ["captures"]}))
    eq(run(p.apply_graphics(a, GOAL))["ok"], True, "it isn't the profile's file that says it")


CAPTURES = {"capture": lambda p, a: p.capture_preset(a, GOAL), "clear": lambda p, a: p.clear_capture(a, GOAL)}


@test
def what_they_captured_too():
    """The same goes for the settings they captured from the game: not to be read, damaged or impossible to save."""
    a, _ = with_captures()
    before = file_of(a).read_text()
    for bad in (lambda: unread(a, PermissionError(13, "made up"), captured(a)), lambda: damaged(a, "{", captured(a))):
        with bad():
            r = run(m.Plugin().apply_graphics(a, GOAL, m._proposal(m._load_profile(a), GOAL), m._accepted_for(a)))
            eq([r["ok"], r.get("code"), file_of(a).read_text() == before], [False, "context_unknown", True])
    eq([run(m.Plugin().apply_graphics(a, GOAL))["ok"], "ShadowQuality=0" in file_of(a).read_text()], [True, True])
    real = m.os.replace
    for name, change in CAPTURES.items():
        a, had = with_captures()
        raw = captured(a).read_bytes()
        with unread(a, None, captured(a)):
            refused(a, change)

        def fails(src, dst):
            if Path(dst) == captured(a):
                raise OSError(28, "made up")
            return real(src, dst)
        m.os.replace = fails
        try:
            refused(a, change)
        finally:
            m.os.replace = real
        eq([x.read_bytes() for x in m.CAPTURES_DIR.iterdir() if str(a) in x.name], [raw], name)
        run(change(m.Plugin(), a))
        eq(json.loads(captured(a).read_text())["calidad"], had["calidad"], name)
        captured(a).write_bytes(raw[:-6])
        run(change(m.Plugin(), a))
        eq([x.read_bytes() for x in m.CAPTURES_DIR.glob(f"{a}.json.damaged-*")], [raw[:-6]], name)


def called() -> tuple:
    """How the plugin got to look at it: ((function, line), ...)"""
    out, f = [], sys._getframe(2)
    while f:
        if f.f_code.co_filename.endswith("main.py"):
            out.append((f.f_code.co_name, f.f_lineno))
        f = f.f_back
    return tuple(out)


@contextlib.contextmanager
def fails_in(path, *who, after=0, upto=None):
    """That file can't be read by those functions alone, as they're about to use it: whoever else reads it is told what it says. after: how many times it can before; upto: and the last one it can't. → what was asked"""
    real, times = Path.read_text, []

    def read(self, *x, **k):
        if self == path and sys._getframe(1).f_code.co_name in who:
            times.append(called())
            if after < len(times) <= (upto or len(times)):
                raise OSError(5, "made up")
        return real(self, *x, **k)
    Path.read_text = read
    try:
        yield times
    finally:
        Path.read_text = real


def its_own(which) -> tuple:
    """A game with 1 in its file, 2 recommended and 0 the player's own. → (id, the file it's kept in, who reads it)"""
    a, _ = theirs() if which == "set" else with_captures()
    f = file_of(a)
    f.write_text(re.sub(r"ShadowQuality=\w+", "ShadowQuality=1", f.read_text()))
    return (a, kept(a), "_load_overrides") if which == "set" else (a, captured(a), "_load_captures")


def there_is(a) -> list:
    """What nothing of it may change while they can't be told"""
    last = m._get_last(a) or {}
    return [file_of(a).read_text(), m._stamps(a), {k: last.get(k) for k in ("gfx_pending", "gfx_want", "gfx_for", "gfx_req", "preset")}]


@test
def its_the_very_look_that_counts():
    """It's what's read to put the proposal together that says whether it holds, not another look at the file: from the first one, or from any after it, as it's pressed or queued."""
    for which in ("set", "capture"):
        a, path, who = its_own(which)
        with fails_in(path, who) as every:
            m._load_profile(a)
        n = len(every)
        assert n
        for name in ("apply_graphics", "queue_graphics", "graphics_as_asked"):
            for blind in (True, False):  # what's on the screen was worked out without them too, or with them
                for after in (0, 1, n, n + 1, 2 * n):  # (a look at the profile reads them so many times)
                    a, path, who = its_own(which)
                    p, before = m.Plugin(), there_is(a)
                    with fails_in(path, who) if blind else contextlib.nullcontext():
                        saw = m._proposal(m._load_profile(a), GOAL)
                    with fails_in(path, who, after=after) as times:
                        r = run(getattr(p, name)(a, GOAL, saw, m._accepted_for(a)))
                    if len(times) <= after:  # (it had all been read by then)
                        assert not blind or r in (False, "changed") or isinstance(r, dict) and not r["ok"], (which, name, after)
                        continue
                    if name == "queue_graphics":
                        eq([r in (False, "changed"), there_is(a)], [True, before], (which, name, blind, after))
                    else:
                        eq([r["ok"], r["code"] in ("context_unknown", "proposal_changed"), there_is(a)], [False, True, before], (which, name, blind, after))


@test
def one_queued_before_isnt_lost():
    """Theirs, accepted and waiting: another press, its close and a look at the game, all while they can't be read, leave it there. Then it's written, with their value."""
    for which in ("set", "capture"):
        a, path, who = its_own(which)
        p = m.Plugin()
        saw, asked = m._proposal(m._load_profile(a), GOAL), m._accepted_for(a)
        assert run(p.queue_graphics(a, GOAL, saw, asked)) is True
        was = there_is(a)
        with fails_in(path, who), no_wait():
            blind = m._proposal(m._load_profile(a), GOAL)
            for x in (saw, blind):
                for do in (p.queue_graphics, p.apply_graphics, p.graphics_as_asked):
                    r = run(do(a, GOAL, x, asked))
                    eq([r in (False, "changed") or isinstance(r, dict) and not r["ok"], there_is(a)], [True, was], (which, do.__name__))
            run(p._apply_queued(a, GOAL))
            eq(there_is(a), was, which)
            eq(run(p.get_game(a))["gfx_stale"], False, "nobody knows that it isn't what'd be written")
        m._set_last(a, gfx_want=None)  # (an earlier version's: it doesn't say what it was)
        with fails_in(path, who, upto=1), no_wait():
            run(p._apply_queued(a, GOAL))
        eq([there_is(a)[0] == was[0], m._get_last(a)["gfx_pending"], m._stamps(a)], [True, GOAL, []], f"{which}: only the first look")
        m._set_last(a, gfx_want=saw)
        run(p._apply_queued(a, GOAL))
        eq(["ShadowQuality=0" in file_of(a).read_text(), m._get_last(a).get("gfx_pending"), len(m._stamps(a))], [True, None, 1], which)


@test
def out_of_reach_isnt_none():
    """Whether there's a file can't be told either: it isn't taken as there being none, what's asked for from what's seen then and from what was seen before."""
    for which in ("set", "capture"):
        for blind in (True, False):
            for name in ("apply_graphics", "queue_graphics"):
                a, path, _ = its_own(which)
                p, was, raw = m.Plugin(), there_is(a), path.read_bytes()
                saw = m._proposal(m._load_profile(a), GOAL)
                with out_of_reach(path):
                    prof = m._load_profile(a)
                    r = run(getattr(p, name)(a, GOAL, m._proposal(prof, GOAL) if blind else saw, m._accepted_for(a)))
                eq([m._own_unread(prof), r if name == "queue_graphics" else [r["ok"], r["code"]]], [True, False if name == "queue_graphics" else [False, "context_unknown"]], (which, blind, name))
                eq([there_is(a), path.read_bytes()], [was, raw], (which, blind, name))
        eq(run(p.apply_graphics(a, GOAL))["ok"], True)
        assert "ShadowQuality=0" in file_of(a).read_text(), (which, "theirs, once it's read")


@test
def the_editor_shows_none_it_cant_tell():
    """Not to be read, in any of its looks, there's no list: it isn't told as if they had set nothing. Nothing of theirs is touched, and asked again it's as it was."""
    for which in ("set", "capture"):
        a, path, who = its_own(which)
        p = m.Plugin()
        rows = lambda: {r["key"]: [r["value"], r["changed"]] for r in run(p.get_editor(a, GOAL))}  # noqa: E731, B023
        was, raw, n = rows(), path.read_bytes(), 0
        eq([str(was[S][0]), was[S][1]], ["0", which == "set"])
        while True:  # (each of its looks at the file, on its own)
            with fails_in(path, who, after=n, upto=n + 1) as times:
                try:
                    got = rows()
                except OSError:
                    got = None
            if len(times) <= n:
                break
            eq([got, path.read_bytes(), rows()], [None, raw, was], (which, n))
            n += 1
        assert n, which
        eq(got, was)
        for name in ("cut short", "empty") if which == "set" else ("cut short",):
            with damaged(a, "" if name == "empty" else path.read_text()[:-6], path):
                try:
                    rows()
                    raise AssertionError((which, name, "it was told"))
                except OSError:
                    pass
            eq(rows(), was, name)
    a = game()
    eq({r["key"]: r["changed"] for r in run(m.Plugin().get_editor(a, GOAL))}[S], False, "with none of theirs, as ever")


@contextlib.contextmanager
def closing(path, who, after, upto=None):
    """It can't be read by those as a game's being closed, and only then. → what was asked"""
    real, times = m.Plugin._on_exit, []

    async def close(self, a):
        with fails_in(path, who, after=after, upto=upto) as asked:
            try:
                return await real(self, a)
            finally:
                times.extend(asked)
    m.Plugin._on_exit = close
    try:
        yield times
    finally:
        m.Plugin._on_exit = real


def learned(a) -> dict:
    """All that's kept of what was learned of it, but when"""
    return {way: {k: v for k, v in e.items() if k != "at"} for way, e in entries(a).items()}


def with_theirs(which) -> tuple:
    """A game to be learned from that has something of the player's. → (id, the file it's in, who reads it)"""
    a, p = W.game(), m.Plugin()
    if which == "set":
        run(p.set_override(a, GOAL, S, "3"))
        return a, kept(a), "_load_overrides"
    eq(run(p.capture_preset(a, "calidad"))["ok"], True)  # (another priority's: this one's goes on being learned)
    return a, captured(a), "_load_captures"


def a_close_unread(which, before, last, sure=False):
    """That last session is closed without being able to read them, in any of its looks or in just one, for each way to it: it's kept with what it measured, and nothing's learned nor confirmed by it unless all that
    it's learned by was read. The next one, read, learns what that one would have."""
    def ready():
        a, path, who = with_theirs(which)
        go(a, *before)
        return a, path, who

    a, path, who = ready()
    was = learned(a)
    with closing(path, who, 10 ** 6) as times:
        go(a, last)
    would, first = learned(a), {}
    for n, how in enumerate(times):
        first.setdefault(how, n)
    assert first and would != was, (which, "it's a session to learn from")

    def decides(how):  # (what's looked at for anything else says nothing of what's learned. What _learn_from asks for on another thread starts there)
        return {"_learn_context", "_close_session", "_reconsider", "_learn_from"} & {f for f, _ in how} or how[-1][0] in ("_optimal_table", "_load_profile", "_gfx_now", "_read_values")
    assert any(decides(how) for how in first) and not all(decides(how) for how in first), which
    for how, after, upto in [("all", 0, None), *((how, n, n + 1) for how, n in first.items())]:
        a, path, who = ready()
        was, raw, had = learned(a), path.read_bytes(), len(kept_rows(a))
        with closing(path, who, after, upto):
            go(a, last)
        got, row = learned(a), kept_rows(a)[-1]
        eq([len(kept_rows(a)), row["fps"], row["min"], path.read_bytes()], [had + 1, round(m._game_fps(a, GOAL) * last[0]), 12, raw], (which, how, "it's kept"))
        if how == "all" or decides(how):
            eq(got, was, (which, how))
            go(a, last)
            got = learned(a)  # (the next one)
        eq(got, would, (which, how))


@test
def a_close_that_cant_read_them_doesnt_vote():
    for which in ("set", "capture"):
        a_close_unread(which, [SHORT], SHORT)


@test
def nor_does_it_confirm_whats_on_offer():
    for which in ("set", "capture"):
        a_close_unread(which, [SHORT, SHORT, "optimize"], SHORT)


@test
def nor_does_it_take_back_an_offer():
    for which in ("set", "capture"):
        a_close_unread(which, [SPARE, SPARE], SHORT)


@test
def what_they_captured_isnt_learned_from():
    """This very priority's captured, and what's in the file is what would be recommended without it: a close that can't read it doesn't take it for played as recommended."""
    a, p = W.game(), m.Plugin()
    f = file_of(a)
    was = f.read_text()
    f.write_text(re.sub(r"ShadowQuality=\w+", "ShadowQuality=0", was))
    eq(run(p.capture_preset(a, GOAL))["ok"], True)
    f.write_text(was)
    with closing(captured(a), "_load_captures", 0) as times:
        go(a, SHORT, SHORT)
    assert times
    eq([learned(a), len(kept_rows(a)), [r.get("opt") for r in kept_rows(a)]], [{}, 2, [None, None]])


def on_offer(a) -> list:
    """(What's recommended and was never told as in place, all of its entry)"""
    (e,) = learned(a).values()
    return [e.get("new"), e]


def panel_asks(a, name):
    """What the panel asks for as it's open, with the game as recommended by what it saw"""
    p = m.Plugin()
    return run(p.game_state(a, {}) if name == "game_state" else p.set_panel_state(a, {"state": "optimized", "goal": GOAL, "fps": 60, "auto": False, "todo": 0, "known": 2, "total": 2}))


def offered(which, way) -> tuple:
    """A graphics step that's on offer and in the game's file, with the player having another one of their own there. → (id, the file it's in, who reads it)"""
    a, p = W.game() if way == "down" else W.game(RA.LOW), m.Plugin()
    go(a, "optimize", *[SHORT if way == "down" else SPARE] * 2)
    (key,), e = on_offer(a)
    eq(e["dir"], way)
    name = key.rpartition("/")[2] + "="
    f = file_of(a)
    was = re.search(name + r"(\w+)", f.read_text()).group(1)
    eq(run(p.set_override(a, GOAL, key, was) if which == "set" else p.capture_preset(a, GOAL))["ok"], True)
    f.write_text(re.sub(name + r"\w+", name + str(e["gfx"][key]), f.read_text()))
    return (a, kept(a), "_load_overrides") if which == "set" else (a, captured(a), "_load_captures")


@test
def the_panel_doesnt_confirm_what_it_cant_tell():
    """The step is in the file, but it isn't what'd be written: theirs is. Not read, in all of its looks or in any one of them, it goes on being new, just as it is. Read, it's as ever: new while theirs
    stands, and noted as in place at the next time the panel asks once they've taken it off."""
    for which in ("set", "capture"):
        for way in ("down", "up"):
            for name in ("game_state", "set_panel_state"):
                a, path, who = offered(which, way)
                was, raw = on_offer(a), path.read_bytes()
                assert was[0]
                with fails_in(path, who, after=10 ** 6) as times:
                    panel_asks(a, name)
                eq(on_offer(a), was, (which, way, name, "theirs stands"))
                assert times
                for after, upto in [(0, None), *((n, n + 1) for n in range(len(times)))]:
                    with fails_in(path, who, after=after, upto=upto):
                        panel_asks(a, name)
                    eq([on_offer(a), path.read_bytes()], [was, raw], (which, way, name, after, upto))
                run(getattr(m.Plugin(), "clear_overrides" if which == "set" else "clear_capture")(a, GOAL))
                with fails_in(path, who):
                    panel_asks(a, name)
                eq(on_offer(a), was, (which, way, name, "nobody can tell that it's off"))
                panel_asks(a, name)
                eq(on_offer(a), [None, {k: v for k, v in was[1].items() if k != "new"}], (which, way, name, "in place"))


@test
def the_watts_dont_wait_for_them():
    """An offer of watts alone says nothing of their graphics: it's noted as in place, or not, as it was."""
    real = m._native_get
    try:
        for which in ("set", "capture"):
            for name in ("game_state", "set_panel_state"):
                for there in (True, False):
                    for blind in (False, True):
                        a, p = W.game(), m.Plugin()
                        go(a, "optimize", SPARE, SPARE)
                        was = on_offer(a)
                        eq(was[0], ["watts"])
                        run(p.set_override(a, "calidad", S, "3") if which == "set" else p.capture_preset(a, "calidad"))
                        path, who = (kept(a), "_load_overrides") if which == "set" else (captured(a), "_load_captures")
                        assert path.exists()
                        n = was[1]["watts"] + (0 if there else 2)
                        m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": n})
                        m._native_get = lambda a=a, n=n: {str(a): n}
                        with fails_in(path, who) if blind else contextlib.nullcontext():
                            panel_asks(a, name)
                        eq(on_offer(a)[0], None if there else ["watts"], (which, name, there, blind))
    finally:
        m._native_get = real


if __name__ == "__main__":
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:300])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))
