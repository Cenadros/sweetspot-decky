"""A session that closes is kept: once, as itself, with what came of it, and nothing of what's only for while it's open. An error in there is swallowed and only logged, so the log is looked at too.
A whole controlled trial of two sessions, on a made-up game, console and Steam (test_session_ids.py), in a folder of the run's own."""
import asyncio
import contextlib
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_session_ids import eq, game, m  # noqa: E402
from test_tune_hands import Two  # noqa: E402

TESTS = []
# what a session has only while it's open: it isn't its history
OPEN_ONLY = ("trial_read", "closing", "power_n", "power_tried", "power_w", "power_user_before", "trial_restoring", "trial_ctx0", "trial_cctx", "varied_before", "apu_t", "m0", "boot0", "who", "roots", "whole0", "whole1")


def test(f):
    TESTS.append(f)
    return f


class Closes:
    """What's said to the log as wrong, and what each close files"""

    def __enter__(self):
        self.wrong, self.filed, self.told = [], [], []
        me, self.real = self, (m.decky.logger, m._file_session, m.decky.emit)

        class Log:
            def __getattr__(self, level):
                return lambda *x, **k: level in ("error", "exception", "critical") and me.wrong.append(" ".join(map(str, x)))

        def files(appid, rec):
            me.filed.append((appid, json.loads(json.dumps(rec, default=str))))
            return me.real[1](appid, rec)

        async def emit(*x):
            me.told.append(x)
        m.decky.logger, m._file_session, m.decky.emit = Log(), files, emit
        return self

    def __exit__(self, *_):
        m.decky.logger, m._file_session, m.decky.emit = self.real


def inside(x) -> set:
    """Every name in it, however deep"""
    if isinstance(x, dict):
        return set(x) | {n for v in x.values() for n in inside(v)}
    return {n for v in x for n in inside(v)} if isinstance(x, list) else set()


def played() -> tuple:
    """→ (the game, what its closes did, the trial as the panel is told it)"""
    a = game()
    with Closes() as c:
        tv = B.run(B.trial_of_two(a))
    return a, c, tv


def kept_right(a, c, tv):
    eq(c.wrong, [], "nothing went wrong where nobody looks")
    rows = m._sessions_all().get(str(a)) or []
    eq([len(rows), len(c.filed)], [2, 2], "each one is kept once, and asked for once")
    eq([x for _, x in c.filed], rows, "as it was filed")
    ids = [m.evidence.sid(r) for r in rows]
    eq([len(set(ids)), all(ids), all((r.get("id") or {}).get("sid") for r in rows)], [2, True, True], "each with an identity of its own")
    eq([(r["trial"]["id"] == tv["id"], r["trial"]["n"], r["trial"].get("ok"), r["trial"].get("why")) for r in rows], [(True, 1, True, None), (True, 2, True, None)], "and what came of it")
    eq([r["min"] > 0 and r["fps"] > 0 and r["w"] is not None for r in rows], [True, True])
    # the trial has them by the same identity, and its result
    rec = whole(a)
    eq([rec["session_a"]["sid"], rec["session_b"]["sid"], rec["session_b"]["ok"], bool(rec.get("result"))], [*ids, True, True], "the trial's own")
    said = B.run(m.Plugin().get_sessions(a))
    for where, x in (("kept", rows), ("proved", json.loads(m.EVIDENCE.read_text()).get(str(a)) or {}), ("the trial", rec), ("the panel", [said, tv]), ("events", [list(e) for e in c.told])):
        x = json.loads(json.dumps(x, default=str))
        only = set(OPEN_ONLY) - ({"who"} if where == "the trial" else set())  # (whose trial it is: its own field)
        eq(sorted(inside(x) & only), [], f"{where}: nothing of what's only for while it's open")


def whole(a) -> dict:
    """The trial, whole, as it's kept"""
    return m.Plugin()._tr().get(a)


@test
def closed_and_kept():
    kept_right(*played())


def read_badly(fails, cancel=False, a=None, then=None) -> tuple:
    """The second session closes and the first `fails` reads of the trial it's judged by go wrong. cancel: it's cancelled after the first one. a: the game, a new one if not said; then: what happens meanwhile, on the event loop, once
    the first read's in its thread (and only what was read, logged and filed is given back: whose it is by then is for who asks). Each read holds its thread until the event loop has gone round.
    → (what came of each session, how many reads there were, what was logged, the trial as it's kept)"""
    a, P, E, reads, closing = a or game(), m.Plugin, m.trial.Engine, [], []
    on_loop = []  # (looked at afterwards: what's raised in there would be swallowed)
    look, get, main = P._look_at_close, E.get, threading.main_thread()

    async def closes(self, appid):
        if ((self._sessions.get(appid) or {}).get("trial") or {}).get("n") == 2:
            closing[:] = [asyncio.get_running_loop(), self]
        try:
            return await look(self, appid)
        finally:
            closing.clear()

    def gets(self, appid):
        if not closing or self.lock._is_owned():  # (what the trial reads for itself is its own business)
            return get(self, appid)
        if threading.current_thread() is main:
            on_loop.append(appid)
            return get(self, appid)
        loop, p = closing
        reads.append(appid)
        round_ = threading.Event()
        loop.call_soon_threadsafe(round_.set)
        assert round_.wait(10), "the event loop goes on meanwhile"
        if cancel and len(reads) == 1:
            assert E.cancel(p._tr(), appid, "by the player")["ok"]
        if then and len(reads) == 1:
            asyncio.run_coroutine_threadsafe(then(), loop).result(10)
        if len(reads) <= fails:
            raise OSError("made up")
        return get(self, appid)
    P._look_at_close, E.get = closes, gets
    try:
        with Closes() as c:
            B.run(asyncio.wait_for(B.trial_of_two(a), 60))
    finally:
        P._look_at_close, E.get = look, get
    eq(on_loop, [], "read on the event loop, or by who judges")
    if then:
        return reads, c
    rows = m._sessions_all().get(str(a)) or []
    eq([len(rows), len(c.filed), [x for _, x in c.filed] == rows, len({m.evidence.sid(r) for r in rows})], [2, 2, True, 2], "each kept once, as itself")
    eq(sorted(inside(rows) & set(OPEN_ONLY)), [])
    return [(r["trial"].get("ok"), r["trial"].get("why")) for r in rows], len(reads), c.wrong, whole(a)


@test
def the_trial_couldnt_be_read_as_it_closed():
    """It's read once before it's judged, and once more if that goes wrong; never on the event loop, nor by who judges. With either, it's judged as ever. With neither, there's no verdict: neither valid nor refused for a reason it hasn't
    got. Cancelled meanwhile, it's that, however the reads go."""
    for fails, second, n in ((0, (True, None), 1), (1, (True, None), 2), (2, (None, None), 2), (99, (None, None), 2)):
        got, reads, wrong, rec = read_badly(fails)
        eq([got, reads], [[(True, None), second], n], f"{fails} fail")
        eq([len([x for x in wrong if "made up" in x]), len(wrong)], [min(fails, 2), 0 if not fails else 1 if fails == 1 else 3], f"{fails} fail: {wrong}")
        eq([rec["session_b"]["ok"], bool(rec.get("result"))], [bool(second[0]), bool(second[0])], f"{fails} fail: nor does the trial take it for valid")
    for fails in (0, 1, 99):
        got, reads, _, rec = read_badly(fails, cancel=True)
        eq([got, reads, bool(rec.get("result")), rec["session_b"]["ok"]], [[(True, None), (False, "cancelled")], 1 if not fails else 2, False, False], f"cancelled, {fails} fail")


def belongs(a) -> dict:
    """All that's kept of sessions under the id, for the game that it stands for now"""
    return json.loads(json.dumps({"sessions": m._sessions_all().get(str(a)) or [], "proofs": json.loads(m.EVIDENCE.read_text()).get(str(a)) if m.EVIDENCE.exists() else None, "learned": (json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}).get(str(a)),
                                  "trial": whole(a)}, default=str))


@contextlib.contextmanager
def offered():
    """A trial is never offered to a shortcut (its limit has no place in Steam's profile): here it is, as to a Steam game that's the same in the rest, so that there's one to be judged if that ever changes."""
    twin = game()
    m._set_last(twin, steam={"fps": m._game_fps(twin, B.GOAL), "watts": 15})
    with instead(m.Plugin, "_trial_offer", lambda real: lambda self, appid: real(self, twin if int(appid) >= m.STEAM_SHORTCUT_MIN else appid)):
        yield


@test
def another_games_by_the_second_read():
    """The first read goes wrong, and before the second one the shortcut opens B: whether somebody has looked at it or not, and however the second one goes, B is just as it was, with nothing of A's session, its result or its identity; and
    A, as it's back, has its first session and a trial that isn't valid. There's no third read. With B there and back meanwhile it's A's, kept and judged as ever."""
    for way in ("B", "B seen", "there and back"):
        for fails in (1, 99):
            t = Two()
            t.to("B")
            t.plays_its_own(True)
            its = belongs(t.a)
            assert its["sessions"] == [] and its["trial"] is None
            t.to("A")
            t.plays_its_own()

            async def then():
                t.opens("B")
                if way != "B":
                    await m.Plugin().get_game(t.a)
                if way == "there and back":
                    t.opens("A")
                    await m.Plugin().get_game(t.a)
            at = f"{way}, {fails}"
            with offered():
                reads, c = read_badly(fails, a=t.a, then=then)
            eq(len(reads), 2, f"{at}: reads")
            mine = [x["id"]["sid"] for _, x in c.filed]
            if way == "there and back":
                now = belongs(t.a)
                eq([[x["id"]["sid"] for x in now["sessions"]], len(set(mine)), now["sessions"][1]["trial"].get("ok"), bool(now["trial"].get("result"))], [mine, 2, True if fails == 1 else None, fails == 1], at)
                continue
            eq(len(mine), 1, f"{at}: only the first one is filed")
            t.look()
            eq(belongs(t.a), its, f"{at}: B's")
            assert not any(x in json.dumps(belongs(t.a)) for x in (*mine, *(m.evidence.sid(x) for _, x in c.filed))), at
            t.to("A")
            back = belongs(t.a)
            eq([[x["id"]["sid"] for x in back["sessions"]], back["trial"]["session_a"]["sid"] == m.evidence.sid(back["sessions"][0]), bool((back["trial"].get("session_b") or {}).get("ok")), bool(back["trial"].get("result"))], [mine, True, False, False], f"{at}: A's")


@contextlib.contextmanager
def instead(where, name, fn):
    real = getattr(where, name)
    setattr(where, name, fn(real))
    try:
        yield
    finally:
        setattr(where, name, real)


@test
def it_would_be_seen():
    """Each way of not keeping it right is seen by what's looked at above, and for what it is: not filed; filed twice; an error that's swallowed, as when it was called with one argument more; nobody's identity; its result left out; a field of the open
    session let through; and one that's kept all right with an error only the log tells."""
    def twice(real):
        def f(appid, rec):
            real(appid, rec)
            return real(appid, rec)
        return f

    def judged(real):
        def f(self, appid, rec, out, *x):
            r = real(self, appid, rec, out, *x)
            return {**r, "ok": False} if out["n"] == 2 else r
        return f

    def one_more(real):  # (only as the second one closes: the trial has to get there)
        def f(self, appid):
            return real(self, appid, *(["one more"] if ((self._sessions.get(appid) or {}).get("trial") or {}).get("n") == 2 else []))
        return f

    def fails(*x):
        raise RuntimeError("made up")
    P = m.Plugin
    for name, says, where, what, fn in (("not filed", 'kept once', m, "_file_session", lambda real: lambda appid, rec: None), ("twice", 'kept once', m, "_file_session", twice), ("an error", "nothing went wrong where nobody looks: ['Session recording", P, "_close_session", one_more),
                                  ("nobody's", 'an identity of its own', m.identity, "noted", lambda real: lambda rec, *x: rec), ("another result", 'and what came of it', P, "_trial_judge", judged), ("a field of the open one", "only for while it's open", m.identity, "noted", lambda real: lambda rec, *x: {**real(rec, *x), "trial_read": {}}), ("an error only logged", "nothing went wrong where nobody looks: ['Measurements seen", m, "_note_measures", lambda real: fails)):
        try:
            with instead(where, what, fn):
                kept_right(*played())
        except AssertionError as e:
            assert says in str(e), f"{name}: it's seen for something else: {e}"
            print("     ", name, "→", str(e)[:110], flush=True)
        else:
            raise AssertionError(f"{name}: it isn't seen")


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
