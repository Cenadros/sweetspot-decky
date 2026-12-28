"""Optimize pressed with the game closed while one queued before still waits for its turn (the game was open again, another process had its files): it takes that one's place, in the same write as the files.
Left there, it was written later, over whatever had been changed since, with a copy more. One queued after pressing is newer, and stays.
Made-up games in a folder of the run's own: nothing's opened nor installed. Usage: python3 tests/test_queue_replaced.py"""
import asyncio
import contextlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from advisor import filesafe  # noqa: E402

m, GOAL, S, T = B.m, B.GOAL, B.S, "Video/TextureQuality"
TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(got, want, why=""):
    assert got == want, f"{why}: {got!r} != {want!r}"


class Cut(BaseException):
    """There's no plugin any more: nothing it has catches it"""


@contextlib.contextmanager
def for_now(on, name, f):
    real = vars(on)[name]
    setattr(on, name, f)
    try:
        yield real
    finally:
        setattr(on, name, real)


LOW = B.INI.replace("ShadowQuality=2", "ShadowQuality=0")


class Game:
    """One whose shadows aren't as its priority has them, and what's written of it"""

    def __init__(self):
        with ThreadPoolExecutor(1) as apart:  # (it runs a loop of its own)
            self.a, self.p, self.writes = apart.submit(B.game, LOW).result(), B.plugin(), 0

    def seen(self):
        return m._proposal(m._load_profile(self.a), GOAL)

    def values(self) -> dict:
        return {k: v for k, _, v in (x.partition("=") for x in B.file_of(self.a).read_text().splitlines()) if v}

    def last(self) -> dict:
        return m._get_last(self.a) or {}

    def request(self):
        return self.last().get("gfx_req")

    async def queue(self) -> str:
        """With the game open → which request it is"""
        assert await self.p.queue_graphics(self.a, GOAL, self.seen(), m._accepted_for(self.a)) is True
        return self.request()

    async def press(self) -> dict:
        return await self.p.apply_graphics(self.a, GOAL, self.seen(), m._accepted_for(self.a))

    async def looked_at(self, p=None):
        """What's waiting gets its turn, as at a close, or as the plugin starts"""
        if (goal := self.last().get("gfx_pending")):
            await (p or self.p)._apply_queued(self.a, goal)

    def copies(self) -> int:
        return len(m._stamps(self.a))

    @contextlib.contextmanager
    def counted(self, before=None, after=None):
        """Each write of its files. before, after: what happens right then, once"""
        def commit(*a, **k):
            self.writes += 1
            first = self.writes == 1
            if before and first:
                before()
            out = real(*a, **k)
            if after and first:
                after()
            return out
        with for_now(m, "_commit", commit) as real:
            yield


def run(coro):
    return asyncio.run(coro)


@test
def the_one_before_goes():
    """Queued, and then written with the game closed: in that same write it isn't waiting any more. It's not written again, there's one copy, with what there was, and what they change afterwards stays. After a restart too"""
    async def go():
        g = Game()
        await g.queue()
        with g.counted():
            r = await g.press()
            eq([r["ok"], g.values()["ShadowQuality"], g.writes, g.copies()], [True, "2", 1, 1])
            eq([g.last().get(k) for k in m.NO_QUEUE], [None] * 4)
            eq(g.last()["preset"], GOAL)
            f = B.file_of(g.a)
            f.write_text(f.read_text().replace("ShadowQuality=2", "ShadowQuality=1"))
            await g.p._apply_queued(g.a, GOAL)  # (whoever had it down to be looked at)
            await g.looked_at(m.Plugin())
            await g.p._on_start(g.a)
            await g.p._on_exit(g.a)
            await asyncio.sleep(0.05)
            eq([g.values()["ShadowQuality"], g.writes, g.copies()], ["1", 1, 1])
        (copy,) = m._stamps(g.a)
        (e,) = m._manifest(g.a, copy)["files"]
        assert "ShadowQuality=0" in (m.BACKUP_DIR / str(g.a) / copy / e["backup"]).read_text()
        eq((await g.p.restore_last(g.a))["ok"], True)
        eq(g.values()["ShadowQuality"], "0", "what they had before")
    run(go())


@test
def a_newer_one_stays():
    """Queued again after pressing: while it waits for its turn, for the game to be closed, or right at the write. That one's newer: it stays, whole, and it's written once in its turn"""
    async def go():
        for when in ("turn", "close", "write"):
            g = Game()
            first = await g.queue()
            new = []

            def another():
                m._set_last(g.a, gfx_pending=GOAL, gfx_want=g.seen(), gfx_for=m._accepted_for(g.a), gfx_req="newer")
                new.append(g.request())

            async def closing(self, appid):
                if when == "close" and not new:
                    new.append(await g.queue())
                return await closed(self, appid)
            with g.counted(before=another if when == "write" else None), for_now(m.Plugin, "_wait_closed", closing) as closed:
                if when == "turn":
                    lock = g.p.__dict__.setdefault("_file_locks", {}).setdefault(g.a, asyncio.Lock())
                    async with lock:
                        pressed = asyncio.create_task(g.press())
                        await asyncio.sleep(0.05)
                        new.append(await g.queue())
                    r = await pressed
                else:
                    r = await g.press()
                eq([r["ok"], g.request() == new[0], new[0] != first, g.last()["gfx_pending"], g.writes], [True, True, True, GOAL, 1], when)
                eq(g.last()["gfx_want"], g.seen(), when)
                await g.looked_at()
                eq([g.request(), g.writes], [None, 2], when)
    run(go())


@test
def both_at_once():
    """What waits gets its turn just as they press. Theirs first: the other finds it's gone, and writes nothing. The other first: it's written, and then theirs, that was asked for on its own"""
    async def go():
        for first, writes in (("press", 1), ("queue", 2)):
            g = Game()
            await g.queue()

            async def closing(self, appid):
                await asyncio.sleep(0.05)  # (so that the other's there, waiting for the turn)
                return await closed(self, appid)
            with g.counted(), for_now(m.Plugin, "_wait_closed", closing) as closed:
                one = asyncio.create_task(g.press() if first == "press" else g.looked_at())
                await asyncio.sleep(0.02)
                other = asyncio.create_task(g.looked_at() if first == "press" else g.press())
                out = await asyncio.gather(one, other)
            eq([(out[0] or out[1])["ok"], g.writes, g.request(), g.values()["ShadowQuality"]], [True, writes, None, "2"], first)
            assert g.p.__dict__["_queue_busy"] == {}, first
    run(go())


@test
def cancelled():
    """Cancelled before they press, or while theirs waits: theirs is written all the same, nothing's left waiting, and nothing's written later. Cancelled, and queued again: that one stays"""
    async def go():
        for when in ("before", "meanwhile", "and again"):
            g = Game()
            await g.queue()
            if when == "before":
                await g.p.queue_graphics(g.a, None)

            async def closing(self, appid):
                if when != "before":
                    await g.p.queue_graphics(g.a, None)
                if when == "and again":
                    await g.queue()
                return await closed(self, appid)
            with g.counted():
                with for_now(m.Plugin, "_wait_closed", closing) as closed:
                    eq((await g.press())["ok"], True, when)
                eq(bool(g.request()), when == "and again", when)
                await g.looked_at()
                eq([g.request(), g.writes], [None, 2 if when == "and again" else 1], when)
    run(go())


@test
def it_isnt_written():
    """Theirs fails, or it's refused: what waited is still there, the very same, nothing's in the file, and it's written once when it gets its turn"""
    async def go():
        async def still_open(self, appid):
            return False

        def fails(code):
            def f(*_, **__):
                raise filesafe.Failed(code, "no room")
            return for_now(m, "_commit", f)
        for code, how in (("write_failed", lambda: fails("write_failed")), ("backup_failed", lambda: fails("backup_failed")), ("busy", lambda: fails("busy")), ("running", lambda: for_now(m.Plugin, "_wait_closed", still_open)),
                          ("proposal_changed", None), ("moved_on", None)):
            g = Game()
            await g.queue()
            was = {k: g.last()[k] for k in m.NO_QUEUE}
            with how() if how else contextlib.nullcontext():
                if code == "proposal_changed":
                    r = await g.p.apply_graphics(g.a, GOAL, "another", m._accepted_for(g.a))
                elif code == "moved_on":
                    r = await g.p.apply_graphics(g.a, GOAL, g.seen(), {**m._accepted_for(g.a), "target": 1})
                else:
                    r = await g.press()
            eq([r["ok"], r["code"], {k: g.last().get(k) for k in m.NO_QUEUE}, g.values()["ShadowQuality"], g.copies()], [False, code, was, "0", 0])
            with g.counted():
                await g.looked_at()
            eq([g.request(), g.writes, g.values()["ShadowQuality"], g.copies()], [None, 1, "2", 1], code)
    run(go())


@test
def cut_short():
    """There's no plugin any more right before the write, halfway through it, or right after. Started again, it's written once in all: what waited is there if theirs wasn't written, and gone if it was"""
    def cut():
        raise Cut
    for when in ("before", "halfway", "after"):
        g = Game()
        run(g.queue())
        with contextlib.suppress(Cut), g.counted(before=cut if when == "before" else None, after=cut if when == "after" else None), \
                for_now(filesafe, "recorded", lambda *_, **__: cut()) if when == "halfway" else contextlib.nullcontext():
            run(g.press())
        done = when == "after"
        p, g.writes = m.Plugin(), 0

        async def starts():
            await p._recover_pending(set())
            eq([bool(g.request()), g.values()["ShadowQuality"]], [not done, "2" if done else "0"], when)
            await g.looked_at(p)
            await g.looked_at(p)
        with g.counted():
            run(starts())
        eq([g.request(), g.writes, g.values()["ShadowQuality"], g.copies()], [None, 0 if done else 1, "2", 1], when)


@test
def by_whatever_name():
    """One from an earlier version has no number of its own, and goes by its priority: it goes too. For another priority: theirs takes its place as well. And another game's isn't touched"""
    async def go():
        g, other = Game(), Game()
        await g.queue()
        theirs = await other.queue()
        m._set_last(g.a, gfx_req=None, gfx_for=None)
        eq([(await g.press())["ok"], g.last().get("gfx_pending"), other.request()], [True, None, theirs])
        # with none of its own waiting, one from an earlier version that comes meanwhile isn't this one's to take
        g = Game()

        async def closing(self, appid):
            m._set_last(appid, gfx_pending=GOAL, gfx_req=None)
            return await closed(self, appid)
        with for_now(m.Plugin, "_wait_closed", closing) as closed:
            eq([(await g.press())["ok"], g.last()["gfx_pending"]], [True, GOAL])
        g = Game()
        f = m.PROFILES_DIR / f"{g.a}.json"
        d = json.loads(f.read_text())
        d["presets"]["calidad"] = d["presets"][GOAL]
        f.write_text(json.dumps(d))
        await g.queue()
        m._set_last(g.a, gfx_pending="calidad")
        eq([(await g.press())["ok"], g.request(), g.last().get("gfx_pending")], [True, None, None])
    run(go())


@test
def nothing_of_it_is_left():
    """The one before was waiting, and noted as such: that goes with it, or the next one queued would be tried before its game closes, holding its files meanwhile"""
    async def go():
        g = Game()
        await g.queue()

        def busy(*_, **__):
            raise filesafe.Failed("busy", "another process")
        with for_now(m, "_commit", busy):
            await g.looked_at()
        eq([bool(g.request()), g.last()["gfx_waits"], g.a in g.p._queue_stuck], [True, True, True])
        eq([(await g.press())["ok"], g.request(), g.last()["gfx_waits"], g.a in g.p._queue_stuck], [True, None, None, False])
        # one queued meanwhile that waits goes on being noted
        g = Game()
        await g.queue()

        async def closing(self, appid):
            await g.queue()
            self._queue_stuck = {appid}
            return await closed(self, appid)
        with for_now(m.Plugin, "_wait_closed", closing) as closed:
            eq((await g.press())["ok"], True)
        eq([bool(g.request()), g.a in g.p._queue_stuck], [True, True])
        # and so it does if the record can't be read right after the write
        g = Game()
        written = []

        def last(appid):
            return None if written else real(appid)
        g.p._queue_stuck = {g.a}
        with for_now(m, "_get_last", last) as real, for_now(m, "_op_noted", lambda *_, **__: written.append(1)):
            eq((await g.press())["ok"], True)
        eq([len(written), g.a in g.p._queue_stuck], [1, True])
    run(go())


@test
def its_record_cant_be_read_for_once():
    """Just as they press, or as what waits gets its turn. What waits goes off in the same write as ever. Pressed, nobody knows that there was one: it stays, as it did, and none that may be newer is lost"""
    async def go():
        for how, left in (("queue", False), ("press", True)):
            g = Game()
            await g.queue()
            blind = []

            def last(appid):
                import inspect
                if inspect.stack()[1].function == "wrapper" and not blind:
                    blind.append(1)
                    return None
                return real(appid)
            seen = []
            with for_now(m, "_get_last", last) as real, g.counted(after=lambda: seen.append(g.request())):
                await (g.press() if how == "press" else g.looked_at())
            eq([len(blind), g.writes, bool(seen[0])], [1, 1, left], how)
    run(go())


@test
def whats_queued_is_as_ever():
    """CONTROL: with nobody pressing meanwhile, it's written at its turn, once, and it's off in the same write. Queued again while it's written: that one stays, and goes next"""
    async def go():
        g = Game()
        await g.queue()
        with g.counted():
            await g.looked_at()
            await g.looked_at()
        eq([g.request(), g.writes, g.copies()], [None, 1, 1])
        g = Game()
        await g.queue()
        with g.counted(before=lambda: m._set_last(g.a, gfx_req="newer")):
            await g.looked_at()
        eq([g.request(), g.values()["ShadowQuality"]], [None, "2"])
        eq(m._REPLACES.get(), None)
    run(go())


def main():
    bad, ran = 0, 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
        ran += 1
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, line = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    line.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, line[1:], type(e).__name__, str(e)[:600], flush=True)
    print(f"{ran - bad}/{ran} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
