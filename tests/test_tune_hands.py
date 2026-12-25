"""A shortcut whose program is changed keeps its id: what's learned of the first game isn't the second's, nor does anything decided of the first and written late get into the second's (main.py's _update_tune, given whose it was
before what it goes by was read). With main.py's own locks and threads, stopped where nobody has any, on made-up programs in a folder of the run's own.  Usage: python3 tests/test_tune_hands.py"""
import ast
import asyncio
import itertools
import json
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


# (with its improvement in place it's looked at first whether it holds, and it does)
LATE = {"an offer taken back (_reconsider)": (False, (SHORT,), 1), "an improvement in place (_learn_from)": (True, (SPARE,), 2)}


@test
def late_it_isnt_written_in_the_others():
    """A's session takes its offer back, or shows its improvement in place, and the shortcut is B's by the time it's written, from a thread: B's entry is what it was, A's too, as it's back; and nobody's told of a change nor is it in the log
    that there was one."""
    for name, (applied, kinds, nth) in LATE.items():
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
    for name, (applied, kinds, nth) in LATE.items():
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
            assert len(seen) == nth and seen[nth - 1], (name, case, seen)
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
    """Forced, and not something that may happen: with tune.json's lock made to hold nobody back, the change gets in between what's read and what's written, and B gets A's entry. It's what the lock is for."""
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
    m._TUNE_LOCK = Nobodys()
    try:
        m._update_tune(t.a, GOAL, fn)
    finally:
        m._TUNE_LOCK = real
    now = t.file()
    assert now and next(iter(now.values()))["votes"] == next(iter(mine.values()))["votes"], "A's votes, under B"


@test
def the_locks_are_always_taken_in_one_order():
    """All the ones main.py has for what it keeps, looked at as they're taken, by lives of a Steam game's and a shortcut's, with changes of hands and late writes: never two of them one way round and the other, so nobody waits for who
    waits for them. And, with the thread stopped with both taken, the event loop's change of hands waits, and both end."""
    names_, held, pairs = ("_INSTALLS_LOCK", "_PROFILES_LOCK", "_TUNE_LOCK", "_LAST_LOCK", "_HISTORY_LOCK"), threading.local(), {}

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
    assert ("_INSTALLS_LOCK", "_TUNE_LOCK") in pairs, pairs
    after = {}
    for x, y in pairs:
        after.setdefault(x, set()).add(y)

    def leads(x, to, seen=()):
        return any(y == to or y not in seen and leads(y, to, (*seen, y)) for y in after.get(x, ()))
    eq([x for x in names_ if leads(x, x)], [], f"round and round: {pairs}")


@test
def every_change_says_whose_it_goes_by():
    """Each call of _update_tune in main.py is given whose it was, and that's asked for before anything of the game's is read there."""
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    n = 0
    for f in ast.walk(tree):
        if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) or f.name == "_update_tune":
            continue
        own = [x for x in ast.walk(f) if not any(x in ast.walk(g) for g in ast.walk(f) if g is not f and isinstance(g, (ast.FunctionDef, ast.AsyncFunctionDef)))]
        calls = [x for x in own if isinstance(x, ast.Call) and "_update_tune" in (ast.unparse(x.func), *(ast.unparse(y) for y in x.args))]
        if not calls:
            continue
        n += len(calls)
        for x in calls:
            eq([ast.unparse(k.value) for k in x.keywords if k.arg == "owner"], ["owner"], f"{f.name}: {ast.unparse(x)[:80]}")
        asked = min(x.lineno for x in own if isinstance(x, ast.Assign) and ast.unparse(x.targets[0]) == "owner")
        answered = {id(y) for x in own if isinstance(x, ast.Return) for y in ast.walk(x)}  # (what's only answered, nothing goes by)
        read = min(x.lineno for x in own if id(x) not in answered and isinstance(x, ast.Call) and ast.unparse(x.func) in ("_tune_get", "self._eval_safe", "_optimized_preset", "_get_last"))
        assert asked < read, (f.name, asked, read)
    eq(n, 5)
    closing = next(f for f in ast.walk(tree) if isinstance(f, ast.AsyncFunctionDef) and any(isinstance(x, ast.Call) and ast.unparse(x.func) == "self._learn_from" for x in ast.walk(f)))
    text = ast.unparse(closing)
    assert "self._reconsider, appid, rec, owner)" in text and "self._learn_from(appid, rec, gone, owner=owner)" in text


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
