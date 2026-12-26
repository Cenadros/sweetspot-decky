"""A shortcut whose program is changed keeps its id: what's learned of the first game isn't the second's, nor does anything decided of the first and written late get into the second's (main.py's _update_tune, given whose it was
before what it goes by was read). With main.py's own locks and threads, stopped where nobody has any, on made-up programs in a folder of the run's own.  Usage: python3 tests/test_tune_hands.py"""
import ast
import asyncio
import itertools
import json
import shutil
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import m, saved  # noqa: E402
from test_origin_real import GOAL, SHORT, SPARE, eq, game, go, optimize  # noqa: E402
from test_outward import Out  # noqa: E402

TESTS, TIMES = [], itertools.count(1)


def test(f):
    TESTS.append(f)
    return f


class Two:
    """One shortcut's id and the two programs it may open."""

    def __init__(self):
        self.a = W.shortcut({W.UE_FILE: W.unreal_text()})
        self.i, self.first = next((i, e) for i, (n, e) in enumerate(W.ALL) if n == self.a)
        self.second = self.first.parent.parent / "Another/Another.exe"
        self.second.parent.mkdir()
        self.second.write_bytes(b"MZ another game")
        self.look()
        W.ready(self.a)

    def opens(self, which: str):
        """Steam's file says so; nobody's looked yet."""
        self.now = which
        W.ALL[self.i] = (self.a, {"A": self.first, "B": self.second}[which])
        W.write_shortcuts()

    def look(self):
        return B.run(m.Plugin().get_game(self.a))

    def to(self, which: str):
        self.opens(which)
        self.look()

    def plays_its_own(self, first=False):
        """The one it opens now writes its settings, in the prefix they share, and they're known to be its own once it's been seen to; optimized for its priority the first time."""
        f = next((m.STEAM / f"steamapps/compatdata/{self.a}").rglob("GameUserSettings.ini"))
        n, W.B.LAUNCH[self.a] = len(B.rows(self.a)), next(W.LAUNCHES)
        B.run(B.play(B.plugin(), self.a, minutes=3, during=lambda s: f.write_text(f"{W.unreal_text()}\n[Made]\nBy={self.now}{next(TIMES)}\n")))
        assert self.look()["can_apply_graphics"] and len(B.rows(self.a)) == n, "too short to be a session of anybody's"
        W.ready(self.a) if first else optimize(self.a)

    def file(self):
        return json.loads(m.TUNE_FILE.read_text()).get(str(self.a)) if m.TUNE_FILE.exists() else None


def names(rows) -> set:
    return {r["id"]["sid"] for r in rows}


# ---------------------------------------------------------------- A → B → A

@test
def nothing_crosses_and_the_first_gets_back_only_its_own():
    """Votes and decisions, as they're in the file: B starts from nothing and learns its own with its own; A is, as it's back, just what it was, and goes on from there. And so B the second time."""
    t = Two()
    go(t.a, SPARE, SPARE, "optimize", SPARE)  # (something learned, and a vote on top)
    mine, a_rows = t.file(), B.rows(t.a)
    assert any(e.get("watts") and e.get("votes") for e in mine.values()), mine
    t.to("B")
    eq([t.file(), B.rows(t.a), m._tune_get(t.a, GOAL)], [None, [], {}], "nothing of A's")
    t.plays_its_own(True)
    go(t.a, SHORT)
    eq([[("watts" in e, "gfx" in e, len(e.get("votes") or [])) for e in t.file().values()]], [[(False, False, 1)]], "one session of its own decides nothing: A's vote isn't one of its")
    go(t.a, SHORT)
    its, b_rows = t.file(), B.rows(t.a)
    eq([len(b_rows), names(b_rows) & names(a_rows), [bool(e.get("gfx")) for e in its.values()]], [2, set(), [True]])
    t.to("A")
    eq([t.file(), B.rows(t.a)], [mine, a_rows], "just what it was")
    t.to("B")
    eq([t.file(), B.rows(t.a)], [its, b_rows])


@test
def a_step_decided_late_is_nobodys():
    """The shortcut is another game's by the time the session is learned from: what it decided isn't written in B's entry, nor A's."""
    t = Two()
    t.to("B")
    t.plays_its_own(True)
    go(t.a, SHORT)
    its = t.file()
    t.to("A")
    t.plays_its_own()
    go(t.a, SPARE)
    mine, real = t.file(), m.Plugin._learn_from

    async def late(p, a, rec, *x, **k):
        t.opens("B")
        await p.get_game(a)
        return await real(p, a, rec, *x, **k)
    m.Plugin._learn_from = late
    try:
        go(t.a, SPARE)
    finally:
        m.Plugin._learn_from = real
    eq(t.file(), its, "B's is what it was")
    t.to("A")
    eq(t.file(), mine, "and A's decided nothing with it")


# ---------------------------------------------------------------- between what's read and what's written

def meanwhile(t, kinds, then, nth=1) -> list:
    """Those sessions, and as main.py's own thread gets to _update_tune for the nth time, before it takes any lock, `then` is run on the event loop, as what the panel asks for is: it may well happen, for nobody holds anything up then.
    → the thread's writes: what each answered"""
    real, play, seen, loops = m._update_tune, m.Plugin._on_exit, [], []

    async def closes(p, a, *x, **k):
        loops[:] = [asyncio.get_running_loop(), p]
        return await play(p, a, *x, **k)

    def update(a, *x, **k):
        if threading.current_thread() is threading.main_thread() or not loops:
            return real(a, *x, **k)
        seen.append(None)
        if len(seen) == nth:
            assert not any(taken(y) for y in (m._TUNE_LOCK, m._INSTALLS_LOCK)), "nobody has any"

            async def on_the_loop():
                return await then(loops[1])
            asyncio.run_coroutine_threadsafe(on_the_loop(), loops[0]).result(30)
        seen[len(seen) - 1] = out = real(a, *x, **k)
        return out
    m._update_tune, m.Plugin._on_exit = update, closes
    try:
        go(t.a, *kinds)
    finally:
        m._update_tune, m.Plugin._on_exit = real, play
    return seen


def taken(lock) -> bool:
    """Whether another thread couldn't take it now."""
    out = []

    def tries():
        out.append(not lock.acquire(blocking=False))
        out[0] or lock.release()
    x = threading.Thread(target=tries)
    x.start()
    x.join()
    return out[0]


def with_an_offer_each(x=SPARE) -> tuple:
    """A and B with something new of their own, not applied yet, and the shortcut at A. x: what they were played at; to spare, and it's an offer that may be taken back. → (the two, B's entries)"""
    t = Two()
    t.to("B")
    t.plays_its_own(True)
    go(t.a, x, x)
    its = t.file()
    assert any(e.get("new") and (x != SPARE or e.get("unspent")) for e in its.values()), its
    t.to("A")
    t.plays_its_own()
    go(t.a, x, x)
    assert any(e.get("new") and (x != SPARE or e.get("unspent")) for e in t.file().values()), t.file()
    return t, its


def what_changed(was: dict, now: dict) -> dict:
    return {k: (was[w].get(k), (now or {}).get(w, {}).get(k)) for w in was for k in {*was[w], *((now or {}).get(w) or {})} if k != "at" and was[w].get(k) != ((now or {}).get(w) or {}).get(k)}


# (with its improvement in place it's looked at first whether it holds, and it does; and then the step is decided, from a thread too)
LATE = {"an offer taken back (_reconsider)": (False, (SHORT,), 1, 1), "an improvement in place (_learn_from)": (True, (SPARE,), 2, 3)}


@test
def late_it_isnt_written_in_the_others():
    """A's session takes its offer back, or shows its improvement in place, and the shortcut is B's by the time it's written, from a thread: B's entry is what it was, A's too, as it's back; and nobody's told of a change nor is it in the log
    that there was one."""
    for name, (applied, kinds, nth, _) in LATE.items():
        t, its = with_an_offer_each()
        optimize(t.a) if applied else None
        mine = t.file()

        async def to_b(p, t=t):
            t.opens("B")
            await p.get_game(t.a)
        with Out() as o:
            seen = meanwhile(t, kinds, to_b, nth)
        eq([seen[nth - 1:], what_changed(its, t.file())], [[None], {}], f"{name}: B's entry")
        eq([x for x in o.events if x[1] in ("notice", "learned")], [], name)
        assert any("another game's by now" in x for x in o.lines) and not any("the proposal to spend its margin is off" in x or "change {" in x for x in o.lines), (name, o.lines)
        t.to("A")
        eq(what_changed(mine, t.file()), {}, f"{name}: A's")


@test
def with_the_shortcut_as_it_was_its_written():
    """The same with nothing in between, and with the panel looked at, and with B there and A back before it's written (A → B → A): it's A's session and A's entry, and it's written there. B's, put away, is what it was."""
    for name, (applied, kinds, nth, all_) in LATE.items():
        out = []
        for case in ("nothing", "looked at", "there and back"):
            t, its = with_an_offer_each()
            optimize(t.a) if applied else None

            async def then(p, t=t, case=case):
                if case == "looked at":
                    await p.get_game(t.a)
                if case == "there and back":
                    for x in ("B", "A"):
                        t.opens(x)
                        await p.get_game(t.a)
            seen = meanwhile(t, kinds, then, nth)
            now = next(iter(t.file().values()))
            assert len(seen) == all_ and seen[nth - 1], (name, case, seen)
            eq([now.get("new") if applied else now.get("watts"), "unspent" in now], [None, False], f"{name}, {case}")
            out.append(W.plain(json.loads(json.dumps(now).replace(now["build"], "THE PROGRAM")), t.a))
            t.to("B")
            eq(what_changed(its, t.file()), {}, f"{name}, {case}: B's")
        eq([out[0]] * 2, out[1:], name)


@test
def when_it_isnt_known_whose_it_is():
    """By the time it's written, Steam's file is cut half way, the shortcut isn't in it, or its options may name another game: nothing's written, for it may be anybody's; and once it's whole and the same, the next one is."""
    f = m.STEAM / "userdata/1/config/shortcuts.vdf"
    for name, breaks in {"cut": lambda t, whole: f.write_bytes(whole[:len(whole) // 2]), "gone": lambda t, whole: without_it(t), "other options": lambda t, whole: options(t, "-something new")}.items():
        t, _ = with_an_offer_each()
        whole, mine, wait = f.read_bytes(), t.file(), m.SHORTCUTS_WAIT
        m.SHORTCUTS_WAIT = 0

        async def then(p, t=t, breaks=breaks, whole=whole):
            breaks(t, whole)
        try:
            seen = meanwhile(t, (SHORT,), then)
            eq([seen, t.file() if name != "gone" else mine], [[None], mine], name)
        finally:
            m.SHORTCUTS_WAIT = wait
            W.ALL[t.i] = (t.a, t.first)
            W.write_shortcuts()
        t.look()
        eq(what_changed(mine, t.file()), {}, f"{name}: it's all there once it's known")
        go(t.a, SHORT)
        assert "unspent" not in next(iter(t.file().values())), f"{name}: and it goes on"


def without_it(t):
    rows = list(W.ALL)
    del W.ALL[t.i]
    W.write_shortcuts()
    W.ALL[:] = rows


OTHER = m.STEAM / "userdata/2/config/shortcuts.vdf"


def other_account(t):
    """A second account of Steam's, where the same id opens the other program."""
    W.ALL[t.i] = (t.a, t.second)
    f = m.STEAM / "userdata/1/config/shortcuts.vdf"
    W.write_shortcuts()
    OTHER.parent.mkdir(parents=True, exist_ok=True)
    OTHER.write_bytes(f.read_bytes())
    W.ALL[t.i] = (t.a, t.first)
    W.write_shortcuts()


def options(t, text: str):
    """The shortcut with something in its options that nobody knows."""
    f = m.STEAM / "userdata/1/config/shortcuts.vdf"
    b, at = f.read_bytes(), f"Made {t.a}".encode()
    i = b.index(b"LaunchOptions\0", b.index(at)) + len(b"LaunchOptions\0")
    f.write_bytes(b[:i] + text.encode() + b[i:])


@test
def an_improvement_seen_applied_late():
    """The panel asks how A is (game_state), and while it's worked out, in a thread, the shortcut is changed and looked at: that A has its improvement in place says nothing of B's."""
    for change, its_new in ((False, True), (True, True), (True, False)):
        t, its = with_an_offer_each(SHORT)
        if not its_new:  # B with nothing new either: there's nothing to note, and what's answered is still to be of B
            t.to("B")
            m._update_tune(t.a, GOAL, lambda g: g.pop("new"))
            its = t.file()
            t.to("A")
            t.plays_its_own()
        optimize(t.a)
        p, real, done = m.Plugin(), m.Plugin._eval_safe, []

        async def slow(self, a, *x, **k):
            out = await real(self, a, *x, **k)
            if not done:
                done.append(out)
                if change:
                    t.opens("B")
                    await m.Plugin().get_game(a)
            return out
        m.Plugin._eval_safe = slow
        try:
            told = B.run(p.game_state(t.a, {"whose": t.look()["whose"]}))
        finally:
            m.Plugin._eval_safe = real
        assert done[0]["config"]["graphics"]["matches"], done
        if not change:
            eq([e.get("new") for e in t.file().values()], [None], "with nothing in between, A's is noted as applied: it does get there")
        else:
            eq(what_changed(its, t.file()), {}, "B's entry")
            fresh = B.run(m.Plugin()._eval_safe(t.a))
            eq(told["whose"], m._whose(t.a), "said to be")
            eq([told["config"], told["config"] == done[0]["config"]], [fresh["config"], False], "and what's answered is B's, not what was seen of A")


@test
def what_the_panel_worked_out_is_of_the_game_it_was_given():
    """The panel was given A's data, and what it made of them gets here with the shortcut at B, whoever noticed: this very call, or a look before. Nothing of it is kept as B's: neither that its improvement is in place, nor its state, nor
    what was seen of the power limit; it's told, so it looks again; and what it makes of B's own is kept."""
    for looked in (False, True):
        t, its = with_an_offer_each(SHORT)
        optimize(t.a)
        of_a = t.look()["whose"]
        said = {"state": "optimized", "goal": GOAL, "todo": 0, "known": 3, "total": 3}
        seen = {"power": {"backend": "panel", "writable": True, "current": 9, "own": True}}
        t.opens("B")
        if looked:
            t.look()
        p = m.Plugin()
        for whose in (of_a, None, "", "x"):  # (or it doesn't say whose)
            last = saved(m._get_last(t.a)) if looked else None
            eq(B.run(p.set_panel_state(t.a, {**said, "whose": whose})), False, f"{looked} {whose}")
            answered = B.run(p.game_state(t.a, {**seen, "whose": whose}))
            eq(answered["whose"], m._whose(t.a), "and what's answered says it's B's")
            now = saved(m._get_last(t.a))
            eq([what_changed(its, t.file()), (now.get("panel") or {}).get("state"), "power" in (now.get("obs") or {})], [{}, None, False], f"{looked} {whose}: B's")
            if last:
                eq(now, last, "nothing of it")
        eq(B.run(p.game_status(t.a)).get("panel") or None, None, "nor told")
        its_own = t.look()["whose"]
        assert its_own and its_own != of_a and not any(str(x) in json.dumps(its_own) for x in (t.first, t.second)), "it says nothing of the program"
        eq([B.run(p.set_panel_state(t.a, {**said, "state": "not_optimized", "whose": its_own})), m._get_last(t.a)["panel"]["state"]], [True, "not_optimized"])
        # and with A back, what was made of A's is A's again
        t.to("A")
        eq([t.look()["whose"], B.run(p.set_panel_state(t.a, {**said, "whose": of_a})), next(iter(t.file().values())).get("new")], [of_a, True, None], "its improvement is in place")
        t.to("B")
        eq(what_changed(its, t.file()), {}, "B's entry")


@test
def not_known_whose_it_is_the_panel_isnt_sent_round():
    """With Steam's file cut, options nobody knows, or accounts that disagree: get_game gives the same `whose` each time, and what comes back with it isn't refused (the panel would load the game again, for nothing); it only isn't written
    in what's learned. No path is in it."""
    f, wait = m.STEAM / "userdata/1/config/shortcuts.vdf", m.SHORTCUTS_WAIT
    m.SHORTCUTS_WAIT = 0
    try:
        for name, breaks in {"cut": lambda t: f.write_bytes(f.read_bytes()[:40]), "other options": lambda t: options(t, "-something new"), "accounts that disagree": lambda t: other_account(t)}.items():
            t, _ = with_an_offer_each(SHORT)
            optimize(t.a)
            mine, p = t.file(), m.Plugin()
            breaks(t)
            seen = {t.look()["whose"] for _ in range(3)}
            eq([len(seen), re.fullmatch("[0-9a-f]{16}", next(iter(seen))) is not None], [1, True], name)
            whose = seen.pop()
            eq([B.run(p.set_panel_state(t.a, {"state": "optimized", "goal": GOAL, "whose": whose})), B.run(p.game_state(t.a, {"whose": whose}))["whose"]], [True, whose], name)
            eq(t.file(), mine if name != "accounts that disagree" else None, f"{name}: what's learned waits, or it's put away with whose it was")
            OTHER.unlink(missing_ok=True)
            W.write_shortcuts()
            t.look()
    finally:
        m.SHORTCUTS_WAIT = wait


@test
def an_improvement_in_place_is_of_who_played_it():
    """The shortcut changes hands between the two looks at a session, before the second: that its improvement was in place is said of A, and B's is still new. With nobody to ask if it's gone, whose it is goes with it."""
    t, its = with_an_offer_each()
    optimize(t.a)
    real, given = m.Plugin._learn_from, []

    async def late(p, a, rec, gone=None, said=None, **k):
        t.opens("B")
        await p.get_game(a)
        given.append(k)
        return await real(p, a, rec, None, said, **k)
    m.Plugin._learn_from = late
    try:
        go(t.a, SPARE)
    finally:
        m.Plugin._learn_from = real
    assert given and given[0]["owner"], given
    eq(what_changed(its, t.file()), {}, "B's entry")


@test
def the_session_is_of_who_played_it():
    """The shortcut changes hands once the session's been kept, before its thread even starts to look at the offer: it's still A's session, and whose it is was asked for as it closed."""
    t, its = with_an_offer_each()
    real, play, loops = m.Plugin.__dict__["_reconsider"], m.Plugin._on_exit, []

    async def closes(p, a, *x, **k):
        loops[:] = [asyncio.get_running_loop(), p]
        return await play(p, a, *x, **k)

    def again(a, rec, *x, **k):
        t.opens("B")
        asyncio.run_coroutine_threadsafe(loops[1].get_game(a), loops[0]).result(30)
        return real.__func__(a, rec, *x, **k)
    m.Plugin._reconsider, m.Plugin._on_exit = staticmethod(again), closes
    try:
        go(t.a, SHORT)
    finally:
        m.Plugin._reconsider, m.Plugin._on_exit = real, play
    eq(what_changed(its, t.file()), {}, "B's entry")


@test
def nor_between_the_look_and_the_write():
    """Seen to be A's still, and before tune.json's own lock is taken: the change of hands can't get in there either."""
    t, its = with_an_offer_each()
    real, other = m._changed_since, []

    def looked(a, owner=None):
        out = real(a, owner)
        if not other:
            t.opens("B")
            other.append(threading.Thread(target=lambda: m._change_hands(a)))
            other[0].start()
            other[0].join(0.3)
            assert other[0].is_alive(), "it waits"
        return out
    m._changed_since = looked
    try:
        eq(m._update_tune(t.a, GOAL, lambda g: g.pop("new"), owner=m._standing(t.a)), ["watts"])
    finally:
        m._changed_since = real
        other[0].join(20)
    eq([other[0].is_alive(), what_changed(its, t.file())], [False, {}], "B's entry")
    t.to("A")
    eq(next(iter(t.file().values())).get("new"), None, "it was written in A's")


@test
def once_it_has_the_lock_the_change_waits():
    """With tune.json's lock taken, from what's read to what's written, the change of hands waits for it: it can't get in between. And the step is decided on the event loop itself, where the change is too."""
    t = Two()
    go(t.a, SPARE)
    way = next(iter(t.file()))
    order, inside = [], threading.Event()

    def fn(g):
        inside.set()
        time.sleep(0.3)
        order.append("decided")
        g["floor"] = 9
        return True
    x = threading.Thread(target=lambda: (m._update_tune(t.a, GOAL, fn), order.append("written")))
    x.start()
    inside.wait(5)
    t.opens("B")
    m._change_hands(t.a)
    order.append("changed")
    x.join(10)
    eq([order[0], order.index("changed") > 0, t.file()], ["decided", True, None], "B has nothing")
    t.to("A")
    eq(t.file()[way]["floor"], 9, "it went with A")


@test
def without_the_lock_it_would_cross():
    """Forced, and not something that may happen: with tune.json's lock and its turn made to hold nobody back, the change gets in between what's read and what's written, and B gets A's entry. It's what the lock is for."""
    t = Two()
    go(t.a, SPARE)
    mine, real = t.file(), m._TUNE_LOCK

    class Nobodys:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def fn(g):
        t.opens("B")
        m._change_hands(t.a)
        assert t.file() is None
        g["floor"] = 9
    turn = m._power_log_turn
    m._TUNE_LOCK, m._power_log_turn = Nobodys(), lambda wait: Nobodys()
    try:
        m._update_tune(t.a, GOAL, fn)
    finally:
        m._TUNE_LOCK, m._power_log_turn = real, turn
    now = t.file()
    assert now and next(iter(now.values()))["votes"] == next(iter(mine.values()))["votes"], "A's votes, under B"


@test
def the_locks_are_always_taken_in_one_order():
    """All the ones main.py has for what it keeps, looked at as they're taken, by lives of a Steam game's and a shortcut's, with changes of hands and late writes: never two of them one way round and the other, so nobody waits for who
    waits for them. And, with the thread stopped with both taken, the event loop's change of hands waits, and both end."""
    names_, held, pairs = ("_POWER_LOG_LOCK", "_INSTALLS_LOCK", "_PROFILES_LOCK", "_TUNE_LOCK", "_LAST_LOCK", "_HISTORY_LOCK"), threading.local(), {}

    class Looked:
        def __init__(self, name, lock):
            self.name, self.lock = name, lock

        def acquire(self, *a, **k):
            has = held.__dict__.setdefault("has", [])
            for x in has if self.name not in has else ():
                pairs[(x, self.name)] = ast.unparse(ast.Constant(sys._getframe(2).f_code.co_name))
            out = self.lock.acquire(*a, **k)
            if out:
                has.append(self.name)
            return out

        def release(self):
            held.has.remove(self.name)
            self.lock.release()

        def __enter__(self):
            return self.acquire()

        def __exit__(self, *_):
            self.release()
    real = {n: getattr(m, n) for n in names_}
    for n in names_:
        setattr(m, n, Looked(n, real[n]))
    try:
        a = game()
        go(a, SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, SHORT)
        B.run(m.Plugin().game_state(a, {}))
        late_it_isnt_written_in_the_others()
        with_the_shortcut_as_it_was_its_written()
        t, _ = with_an_offer_each()
        order, inside, go_on = [], threading.Event(), threading.Event()

        def fn(g):
            inside.set()
            go_on.wait(20)
            order.append("decided")
            return g.pop("new")
        x = threading.Thread(target=lambda: m._update_tune(t.a, GOAL, fn, owner=m._standing(t.a)))
        x.start()
        assert inside.wait(20)
        t.opens("B")
        y = threading.Thread(target=lambda: (m._change_hands(t.a), order.append("changed")))
        y.start()
        y.join(0.3)
        eq([y.is_alive(), order], [True, []], "it waits")
        go_on.set()
        x.join(20)
        y.join(20)
        eq([x.is_alive(), y.is_alive(), order], [False, False, ["decided", "changed"]])
    finally:
        for n in names_:
            setattr(m, n, real[n])
    assert ("_INSTALLS_LOCK", "_TUNE_LOCK") in pairs and ("_POWER_LOG_LOCK", "_INSTALLS_LOCK") in pairs, pairs
    after = {}
    for x, y in pairs:
        after.setdefault(x, set()).add(y)

    def leads(x, to, seen=()):
        return any(y == to or y not in seen and leads(y, to, (*seen, y)) for y in after.get(x, ()))
    eq([x for x in names_ if leads(x, x)], [], f"round and round: {pairs}")


@test
def every_change_says_whose_it_goes_by():
    """Each call of _update_tune in main.py, or of _confirm_new, that goes by it, is given whose it was, and that's asked for before anything of the game's is read there."""
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    n = 0
    for f in ast.walk(tree):
        if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) or f.name == "_update_tune":
            continue
        own = [x for x in ast.walk(f) if not any(x in ast.walk(g) for g in ast.walk(f) if g is not f and isinstance(g, (ast.FunctionDef, ast.AsyncFunctionDef)))]
        calls = [x for x in own if isinstance(x, ast.Call) and {"_update_tune", "_confirm_new"} & {ast.unparse(x.func), *(ast.unparse(y) for y in x.args)}]
        if not calls:
            continue
        n += len(calls)
        for x in calls:
            given = [ast.unparse(k.value) for k in x.keywords if k.arg == "owner"] if "_confirm_new" not in [ast.unparse(y) for y in x.args] else [ast.unparse(x.args[3])]
            eq(given, ["owner"], f"{f.name}: {ast.unparse(x)[:80]}")
        if f.name == "_confirm_new":
            continue  # (it reads nothing before: it's handed what was seen, and whose it was)
        asked = min(x.lineno for x in own if isinstance(x, ast.Assign) and ast.unparse(x.targets[0]) == "owner")
        answered = {id(y) for x in own if isinstance(x, ast.Return) for y in ast.walk(x)}  # (what's only answered, nothing goes by)
        read = min(x.lineno for x in own if id(x) not in answered and isinstance(x, ast.Call) and ast.unparse(x.func) in ("_tune_get", "_offered", "self._eval_safe", "_optimized_preset", "_get_last"))
        assert asked < read, (f.name, asked, read)
    eq(n, 6)
    closing = next(f for f in ast.walk(tree) if isinstance(f, ast.AsyncFunctionDef) and any(isinstance(x, ast.Call) and ast.unparse(x.func) == "self._learn_from" for x in ast.walk(f)))
    text = ast.unparse(closing)
    assert "self._reconsider, appid, rec, owner, ses.get('tune0'))" in text and "self._learn_from(appid, rec, gone, owner=owner, opened=ses.get('tune0'))" in text


# ---------------------------------------------------------------- what's read in several steps is all of one game

class Between:
    """Lets something else of the event loop's run right after main.py's nth wait for a thread, the once (or after every one). n: how many there were."""

    def __init__(self, then, nth=1, every=False):
        self.then, self.nth, self.every, self.n, self.inside = then, nth, every, 0, False

    def __enter__(self):
        self.real = asyncio.to_thread

        async def to_thread(fn, *x, **k):
            out = await self.real(fn, *x, **k)
            if not self.inside:
                self.n += 1
                if self.n == self.nth or self.every:
                    self.inside = True
                    try:
                        await self.then()
                    finally:
                        self.inside = False
            return out
        asyncio.to_thread = to_thread
        return self

    def __exit__(self, *x):
        asyncio.to_thread = self.real


LOOK_ARGS = {"get_optimal": ["calidad"], "get_editor": ["calidad"], "energy_evidence": ["calidad", 57], "research_preview": ["Made"], **{x: [] for x in ("get_sessions", "get_battery", "get_crashes", "presets_status", "trial_get", "tdp_pending_shown")}}


def NOBODYS(t) -> dict:
    return {"appid": t.a, "whose": None, "unsteady": True, "error": m.tr("err.write.unknownGame")}


def told(r: dict) -> dict:
    """What it says, without what the clock changes, nor how many times what the panel saw has been left behind (_obs_stale: once each change of hands)."""
    out = json.loads(json.dumps({k: v for k, v in r.items() if k != "situation"}, default=str))
    for x in ("last_applied", "eval"):
        (out.get(x) or {}).pop("obs_epoch", None)
    if not (out.get("last_applied") or {}).get("obs", True):
        del out["last_applied"]["obs"]  # (nothing seen, noted as such)
    return out


def unlike(x, y, at="") -> list:
    """Where two of those differ: [(where, x's, y's)]"""
    if isinstance(x, dict) and isinstance(y, dict):
        return [d for k in sorted({*x, *y}) for d in unlike(x.get(k), y.get(k), f"{at}/{k}")]
    return [] if x == y else [(at, x, y)]


def two_unlike() -> tuple:
    """A and B with nothing alike: settings, copies, priority and FPS target. → (the two, at A; what's told of each)"""
    t = Two()
    p = m.Plugin()
    for which, goal, fps in (("B", "bateria", 41), ("A", "calidad", 57)):
        t.to(which)
        t.plays_its_own(which == "B")
        optimize(t.a)
        B.run(p.set_game_goal(t.a, goal))
        B.run(p.set_fps_target(t.a, fps))
    t.to("B")
    b = told(t.look())
    t.to("A")
    a = told(t.look())
    for k in ("whose", "backups", "goal", "fps_target", "last_applied"):
        assert a[k] != b[k], k
    return t, {a["whose"]: a, b["whose"]: b}, a["whose"], b["whose"]


async def there_and_back(t, seen=True):
    for x in ("B", "A"):
        t.opens(x)
        if seen:
            await m.Plugin().get_game(t.a)


@test
def a_look_that_changes_halfway_as_it_was_reported():
    """The shortcut's B's right after the first wait of get_game, and somebody looks: what's told of A isn't B's data with A's name."""
    t = Two()
    a, p, got = t.look(), m.Plugin(), []

    async def to_b():
        t.opens("B")
        got.append(await p.get_game(t.a))
    with Between(to_b):
        r = B.run(p.get_game(t.a))
    b, = got
    assert a["whose"] != b["whose"] and a["profile"] != b["profile"]
    eq([r["whose"], told(r)], [b["whose"], told(b)], "it's read again, all of it")


@test
def whatever_the_wait_its_all_of_one():
    """After each of get_game's waits, one by one: B from then on, B and back to A, and that without anybody looking at B. What's told is all A's or all B's, as it's told when nothing changes, and of the one it opens by then."""
    t, of, a, b = two_unlike()

    async def to_b():
        t.opens("B")
        await m.Plugin().get_game(t.a)
    with Between(to_b, nth=0) as n:
        t.look()
    waits = n.n
    assert waits >= 10, waits
    for name, then, whose in (("A, B", to_b, b), ("A, B unseen", lambda: asyncio.sleep(0, t.opens("B")), b), ("A, B, A", lambda: there_and_back(t), a), ("A, B, A unseen", lambda: there_and_back(t, False), a)):
        for nth in range(1, waits + 1):
            with Between(then, nth) as x:
                r = told(t.look())
            assert waits < x.n <= 2 * waits + 2, (name, nth, x.n, "read twice, and no more")
            eq(r["whose"], whose, f"{name}, {nth}")
            eq(unlike(r, of[whose]), [], f"{name}, {nth}")
            t.to("A")


@test
def one_that_wont_stay_isnt_told():
    """It changes after every wait: after a few times it's left, with nothing of anybody's told, nor a lock left taken; and once it stays, it's told."""
    t, of, a, _ = two_unlike()
    with Between(lambda: there_and_back(t), every=True) as x:
        r = t.look()
    eq([r, x.n % m.READ_TRIES], [NOBODYS(t), 0])
    eq([taken(y) for y in (m._INSTALLS_LOCK, m._PROFILES_LOCK, m._TUNE_LOCK, m._LAST_LOCK)], [False] * 4)
    eq(unlike(told(t.look()), of[a]), [])


@test
def a_look_waits_for_nobody_it_neednt():
    """With an operation of the game's files under way, its lock taken, it's read all the same; if it changes hands then, it waits for it to be done, and it's B's."""
    t, of, a, b = two_unlike()

    async def both():
        p = m.Plugin()
        lock = p.__dict__.setdefault("_file_locks", {}).setdefault(t.a, asyncio.Lock())
        async with lock:
            first = await asyncio.wait_for(p.get_game(t.a), 60)
            t.opens("B")
            asked = asyncio.get_running_loop().create_task(p.get_game(t.a))
            await asyncio.sleep(0.05)
            assert not asked.done()
        return first, await asyncio.wait_for(asked, 60)
    first, then = B.run(both())
    eq([unlike(told(first), of[a]), unlike(told(then), of[b])], [[], []])


@test
def the_copies_to_drop_are_its_own():
    """Too many copies left from before, of both, with the same names: those that go as A's are looked at are A's, though it's B's by the time they'd be deleted. B's are all there."""
    t, of, a, b = two_unlike()

    def more():
        root = m.BACKUP_DIR / str(t.a)
        for i in range(m.KEEP_BACKUPS + 4):
            shutil.copytree(root / m._stamps(t.a)[0], root / f"20300101-0000{i:02d}-00")
        return m._stamps(t.a)
    t.to("B")
    its = more()
    t.to("A")
    more()
    owner, real = m._standing(t.a), m._prune_of

    async def look():
        loop, p, did = asyncio.get_running_loop(), m.Plugin(), []

        def late(appid, whose):
            if not did:
                did.append(whose)
                t.opens("B")
                asyncio.run_coroutine_threadsafe(on_the_loop(), loop).result(30)
            return real(appid, whose)

        async def on_the_loop():
            p._settle_install(t.a)
            did.append(m._stamps(t.a))
            real(t.a, owner)
            did.append(m._stamps(t.a))
        m._prune_of = late
        try:
            r = await p.get_game(t.a)
        finally:
            m._prune_of = real
        return r, did
    r, did = B.run(look())
    eq([did[0], did[1], did[2], r["whose"]], [owner, its, its, b], "nothing of B's goes as A's")


@test
def what_else_a_view_shows():
    """Everything else that's read for A's view (Plugin.look): A's, whole, or that it's another's; also when it's back at A by the end. Only what's in LOOKS, and a view that doesn't say whose it is gets nothing."""
    t, of, a, b = two_unlike()
    p, args = m.Plugin(), LOOK_ARGS
    eq(set(args), set(m.LOOKS))

    def look(name, whose):
        out = B.run(p.look(t.a, whose, name, args.get(name, [])))
        out.get("out") and isinstance(out["out"], dict) and out["out"].pop("power_w", None)
        return told(out)

    async def to_b():
        t.opens("B")
        await m.Plugin().get_game(t.a)
    for name in m.LOOKS:
        mine = look(name, a)
        eq([mine["done"], look(name, b), look(name, None), look(name, "")], [True] + [{"done": False}] * 3, name)
        real, did = getattr(m.Plugin, name), []
        for then, want in ((to_b, {"done": False}), (lambda: there_and_back(t), mine)):
            for before in (True, False):  # (some have no wait of their own: right before and right after it)
                did.clear()

                async def late(self, appid, *x, then=then, before=before):
                    first = not did
                    did.append(1)
                    if first and before:
                        await then()
                    out = await real(self, appid, *x)
                    if first and not before:
                        await then()
                    return out
                setattr(m.Plugin, name, late)
                try:
                    eq(look(name, a), want, f"{name}, {before}")
                finally:
                    setattr(m.Plugin, name, real)
                t.to("A")
    eq([B.run(p.look(t.a, a, x, []))["done"] for x in ("get_game", "restore_last", "_read_game", "look")], [False] * 4)


@test
def the_state_looked_at_there_and_back():
    """game_state with B in the middle and A at both ends: what came out may be of either, and it isn't told as A's."""
    t, of, a, _ = two_unlike()
    with Between(lambda: there_and_back(t)):
        eq(B.run(m.Plugin().game_state(t.a, {"whose": a})), {"whose": None})
    r = B.run(m.Plugin().game_state(t.a, {"whose": a}))
    eq([r["whose"], r["goal"]], [a, "calidad"])


@test
def when_what_it_has_cant_be_seen_to():
    """The shortcut opens B and A's data can't be put away (no room): what's under the id is neither's whole, and nothing's told of it nor of the rest of the view; once it can, B's. And data that change hands with Steam's file as it was are told apart too."""
    t, of, a, b = two_unlike()
    real = m._change_hands

    def full(*x):
        raise OSError("no room, made up")
    t.opens("B")
    m._change_hands = full
    try:
        eq([t.look(), B.run(m.Plugin().look(t.a, a, "get_crashes")), B.run(m.Plugin().game_state(t.a, {"whose": a}))], [NOBODYS(t), {"done": False}, {"whose": None}])
    finally:
        m._change_hands = real
    eq(unlike(told(t.look()), of[b]), [])
    # noted, and nothing moved: back at the one it had, it's all there; halfway through, or at the other, it's not told
    t.to("A")
    real_away = m.custody.put_away
    m.custody.put_away = full
    try:
        t.opens("B")
        eq(t.look().get("unsteady"), True)
        t.opens("A")
        back, held = told(t.look()), m._held(t.a)
        for name, args in LOOK_ARGS.items():
            eq(B.run(m.Plugin().look(t.a, a, name, args))["done"], True, name)
        eq(m._held(t.a), held, "tried again each time, and nothing's been touched")
        eq([back["can_apply_graphics"], unlike(*({k: v for k, v in x.items() if k not in ("can_apply_graphics", "eval")} for x in (back, of[a])))], [False, []], "nothing's written till it's been seen to, but it's all its own")
        moving = m._owner(t.a)["moving"]
        m._install_note(t.a, moving={**moving, "in": True})
        eq(m._not_its_own(t.a), True)
        m._install_note(t.a, moving=moving)
        # what waited for its close goes on waiting: it can't be written yet, and it isn't given up
        m._set_last(t.a, gfx_pending=GOAL, gfx_waits=True)
        real_queued, went = m.Plugin._apply_queued, []

        async def queued(self, *x):
            went.append(x)
        m.Plugin._apply_queued = queued
        try:
            t.look()
            eq([went, m._get_last(t.a)["gfx_pending"]], [[], GOAL])
        finally:
            m.Plugin._apply_queued = real_queued
            m._set_last(t.a, gfx_pending=None, gfx_waits=None)
    finally:
        m.custody.put_away = real_away
    t.look()
    # cut short with half of it put away: back at the one it had, it isn't whole, and it's not told as if it were
    real_write = m.custody.write

    def half(path, data):
        if "shared" in str(path):
            raise OSError("no room, made up")
        return real_write(path, data)
    t.to("A")
    t.opens("B")
    m.custody.write = half
    try:
        held = m._HANDS[t.a]
        eq(t.look().get("unsteady"), True)
        eq([m._owner(t.a)["moving"]["in"], m._HANDS[t.a] > held], [False, True], "it's been touched")
        t.opens("A")
        eq([t.look(), B.run(m.Plugin().look(t.a, a, "get_crashes"))], [NOBODYS(t), {"done": False}])
    finally:
        m.custody.write = real_write
    eq(unlike(told(t.look()), of[a]), [], "all back")
    t.to("B")
    was = m._held(t.a)
    m.Plugin()._settle_once(t.a, fresh=True)
    now = m._held(t.a)
    eq([was[1:] == now[1:], was == now], [True, False])


@test
def a_note_that_cant_be_written():
    """No room even to note what it opens: the same program, or moved within its drive, is the same game's; anything else isn't taken for it."""
    t = two_unlike()[0]
    real, stat = m._other_program, m._program_stat

    def full(appid):
        raise OSError("no room, made up")
    m._other_program = full
    try:
        eq(m._not_its_own(t.a), False)
        t.opens("B")
        eq(m._not_its_own(t.a), True)
        m._program_stat = lambda path: m._owner(t.a)["stat"]
        eq(m._not_its_own(t.a), False, "the very same file, at another path")
    finally:
        m._other_program, m._program_stat = real, stat


@test
def a_slow_fact_of_the_other_ones():
    """A slow look at A (game_status's, that waits in no read of the panel's) ends once it's B's, and B is being read: it isn't kept as B's, nor A's before it used for B."""
    t, of, a, b = two_unlike()
    n, A, prof = [], m._standing(t.a), m._load_profile(t.a)

    def look(then=None):
        def slow():
            n.append(m._standing(t.a) == A)
            mine = n[-1]
            then and then()
            return mine
        return m._probe(t.a, "made", prof, slow)
    eq([look(), look(), n], [True, True, [True]], "used again while nothing changes")
    real = m._probes_drop
    real(t.a)

    def to_b():
        t.opens("B")
        m.Plugin()._settle_install(t.a)
    eq([look(to_b), look()], [True, False], "it came late")
    m._probes_drop = lambda appid: None  # (each is told apart by itself)
    try:
        t.to("A")
        eq(look(), True, "nor B's for A")
        t.to("B")
        eq(look(), False)
    finally:
        m._probes_drop = real


@test
def the_file_noted_is_its_own():
    """B is there and nobody has seen to it by the time the settings file found is noted as A's: it isn't. (Where B is would be taken as A's.)"""
    t, of, a, b = two_unlike()
    real, bad = m._install_note, []

    def note(appid, **k):
        if k.get("file") and m._not_its_own(appid):
            bad.append(k)
        return real(appid, **k)
    m._install_note = note
    try:
        for nth in (1, 2):
            with Between(lambda: asyncio.sleep(0, t.opens("B")), nth):
                t.look()
            t.to("A")
    finally:
        m._install_note = real
    eq(bad, [])


@test
def a_steam_game_is_read_once():
    """There's nothing that may change: neither looked at again nor Steam's shortcuts asked for, whatever's written meanwhile."""
    a = game()
    real, asked = m.installs.written, []
    m.installs.written = lambda *x: asked.append(x) or real(*x)
    try:
        with Between(lambda: asyncio.sleep(0), nth=0) as x:
            one = B.run(m.Plugin().get_game(a))
        with Between(lambda: asyncio.sleep(0, W.write_shortcuts()), every=True) as y:
            r = B.run(m.Plugin().get_game(a))
        eq([told(r), y.n, asked, m._held(a)], [told(one), x.n, [], None])
        eq([B.run(m.Plugin().look(a, w, "get_crashes"))["done"] for w in ("", None)], [True, True])
    finally:
        m.installs.written = real


@test
def a_steam_games_is_as_ever():
    """Its id is always the same game's: there's nobody else, and it isn't even asked for."""
    a = game()
    go(a, SPARE, SPARE)
    p, said = m.Plugin(), {"state": "optimized", "goal": GOAL}
    eq([B.run(p.get_game(a))["whose"], B.run(p.set_panel_state(a, said)), m._get_last(a)["panel"]["state"]], ["", True, "optimized"], "nor does the panel have to say it")
    eq([m._standing(a), bool(m._update_tune(a, GOAL, lambda g: g.pop("new"), owner="")), m._load_tune()[str(a)].popitem()[1].get("new")], ["", True, None])


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
