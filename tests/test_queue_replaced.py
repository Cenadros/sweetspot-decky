"""Optimize pressed with the game closed while one queued before still waits for its turn (the game was open again, another process had its files): it takes that one's place, in the same write as the files.
Left there, it was written later, over whatever had been changed since, with a copy more. One queued after pressing is newer, and stays.
Made-up games in a folder of the run's own: nothing's opened nor installed. Usage: python3 tests/test_queue_replaced.py"""
import asyncio
import contextlib
import json
import sys
import time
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

    def press(self):
        """What's on the screen is there already: the first thing read is the backend's"""
        return self.p.apply_graphics(self.a, GOAL, self.seen(), m._accepted_for(self.a))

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


def another(g):
    m._set_last(g.a, gfx_pending=GOAL, gfx_want=g.seen(), gfx_for=m._accepted_for(g.a), gfx_req="newer")


@test
def a_newer_one_stays():
    """Queued again after pressing: while it waits for its turn, for the game to be closed, or right before the write. It's what they asked for last: it stays, whole, theirs isn't written, and it's written once in its turn.
    Queued once the files are being written: theirs is in, and that one stays for its turn"""
    async def go():
        for when in ("turn", "close", "write", "at the last look", "written"):
            g = Game()
            first = await g.queue()
            new = []

            async def closing(self, appid):
                if when == "close" and not new:
                    new.append(await g.queue())
                return await closed(self, appid)

            def committed(*a, **k):
                out = real(*a, **k)
                if when == "written" and not new:
                    another(g)
                    new.append("newer")
                return out
            def screen():  # (the look before the last one goes on to the screen once it has seen who waits)
                if when == "at the last look" and g.writes and not new:
                    new.append("newer")
                    another(g)
                return looked()
            with for_now(m, "_screen_now", screen) as looked, g.counted(before=(lambda: (another(g), new.append("newer"))) if when == "write" else None), for_now(m.Plugin, "_wait_closed", closing) as closed, for_now(filesafe, "commit", committed) as real:
                if when == "turn":
                    async with g.p.__dict__.setdefault("_file_locks", {}).setdefault(g.a, asyncio.Lock()):
                        pressed = asyncio.create_task(g.press())
                        await asyncio.sleep(0.05)
                        new.append(await g.queue())
                    r = await pressed
                else:
                    r = await g.press()
                done = when == "written"
                eq([r["ok"], r.get("code"), g.request() == new[0], new[0] != first, g.last()["gfx_pending"]], [done, None if done else "busy", True, True, GOAL], when)
                eq([g.last()["gfx_want"], g.values()["ShadowQuality"], g.copies()], [g.seen(), "2" if done else "0", int(done)], when)
                n = g.writes
                await g.looked_at()
                eq([g.request(), g.writes - n, g.values()["ShadowQuality"]], [None, 1, "2"], when)
                await nothing_later(g, when)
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
    """Cancelled before they press, or while theirs waits: theirs is written all the same, nothing's left waiting, and nothing's written later. Cancelled, and queued again: that one's newer, and it's the one that's written"""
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
                    eq((await g.press())["ok"], when != "and again", when)
                eq(bool(g.request()), when == "and again", when)
                await g.looked_at()
                eq([g.request(), g.values()["ShadowQuality"], g.copies()], [None, "2", 1], when)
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
            eq([(await g.press())["ok"], g.last()["gfx_pending"], g.values()["ShadowQuality"]], [False, GOAL, "0"])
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
        # one queued as the files are written, and that waits, goes on being noted
        g = Game()
        await g.queue()

        def committed(*a, **k):
            out = real(*a, **k)
            another(g)
            g.p._queue_stuck = {g.a}
            return out
        with for_now(filesafe, "commit", committed) as real:
            eq((await g.press())["ok"], True)
        eq([g.request(), g.a in g.p._queue_stuck], ["newer", True])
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


def set_by_hand(g):
    f = B.file_of(g.a)
    f.write_text(f.read_text().replace("ShadowQuality=2", "ShadowQuality=1"))


@contextlib.contextmanager
def unread(g, which):
    """Those reads of its record fail (the first is 1), and no others → how many there were"""
    reads, path = [], m._last_file(g.a)

    def failing(real):
        def f(self, *a, **k):
            if self == path:
                reads.append(1)
                if len(reads) in which:
                    raise OSError(5, "it can't be read now")
            return real(self, *a, **k)
        return f
    with for_now(Path, "read_text", failing(Path.read_text)), for_now(Path, "read_bytes", failing(Path.read_bytes)):
        yield reads


async def nothing_later(g, why):
    """What they change afterwards stays: looked at again, started again, opened and closed"""
    set_by_hand(g)
    n = g.writes
    await g.p._apply_queued(g.a, GOAL)
    p = m.Plugin()
    await p._recover_pending(set())
    await g.looked_at(p)
    await p._on_start(g.a)
    await p._on_exit(g.a)
    await asyncio.sleep(0.05)
    eq([g.values()["ShadowQuality"], g.writes - n], ["1", 0], why)


@test
def it_cant_be_told_what_waits():
    """Its record can't be read just as they press: whether there's one waiting isn't known. There is: nothing's written, no copy's left, and it's said. The request is the very same. Pressed again, it takes its place, and what they change later stays"""
    async def go():
        g = Game()
        await g.queue()
        was = {k: g.last()[k] for k in m.NO_QUEUE}
        with g.counted():
            theirs = g.press()
            with unread(g, {1}):
                r = await theirs
            eq([r["ok"], r["code"], r["error"]], [False, "busy", m.tr("err.write.busy")])
            eq([{k: g.last()[k] for k in m.NO_QUEUE}, g.values()["ShadowQuality"], g.writes, g.copies()], [was, "0", 0, 0])
            theirs = g.press()
            with unread(g, range(1, 10 ** 6)):  # nor later: it isn't found out with the files written already
                r = await theirs
            eq([r["ok"], r["code"], g.writes, g.request()], [False, "busy", 0, was["gfx_req"]])
            eq([(await g.press())["ok"], g.request(), g.writes, g.copies()], [True, None, 1, 1])
            await nothing_later(g, "pressed again")
    run(go())


@test
def whichever_read_fails():
    """Any of the times its record is read as they press, one or from then on: either it's written and nothing's left waiting, or nothing is and the request is the very same. Never written with the older one still there"""
    async def go():
        n, ended = 1, {True: 0, False: 0}
        while True:
            for which in ({n}, range(n, 10 ** 6)):
                g = Game()
                rid = await g.queue()
                with g.counted():
                    theirs = g.press()
                    with unread(g, which) as reads:
                        r = await theirs
                    case = (n, len(which), r.get("code"))
                    eq([g.request(), g.values()["ShadowQuality"], g.copies()], [None, "2", 1] if r["ok"] else [rid, "0", 0], case)
                    ended[r["ok"]] += 1
                    if r["ok"]:
                        await nothing_later(g, case)
            if len(reads) < n:
                break
            n += 1
        assert n > 5 and ended[False] > 3 and ended[True] > 3, (n, ended)
    run(go())


@test
def it_cant_be_told_and_theres_a_newer_one():
    """Unread as they press, and one's queued while theirs waits for its turn, or for the close: it's newer, but nobody can tell. Nothing's written, and that one stays and is written once"""
    async def go():
        for before in (False, True):
            for when in ("turn", "close"):
                g, new = Game(), []
                if before:
                    rid = await g.queue()

                async def closing(self, appid):
                    if when == "close" and not new:
                        new.append(await g.queue())
                    return await closed(self, appid)
                with g.counted(), for_now(m.Plugin, "_wait_closed", closing) as closed:
                    async with g.p.__dict__.setdefault("_file_locks", {}).setdefault(g.a, asyncio.Lock()):
                        pressed = asyncio.create_task(g.press())
                        with unread(g, {1}):
                            await asyncio.sleep(0.05)
                        if when == "turn":
                            new.append(await g.queue())
                    r = await pressed
                    if before and when == "close":  # (it's told before waiting for the close, with nobody queueing meanwhile)
                        eq(new, [])
                        new.append(rid)
                    eq([r["ok"], r.get("code"), g.request() == new[0], g.writes, g.copies()], [False, "busy", True, 0, 0], (before, when))
                    await g.looked_at()
                    eq([g.request(), g.writes, g.values()["ShadowQuality"]], [None, 1, "2"], (before, when))
                    await nothing_later(g, (before, when))
    run(go())


@test
def theres_nothing_waiting():
    """CONTROL: no record at all, one that's damaged, or one that couldn't be read and has nobody waiting: it's written as ever. And one queued right once the files are written is newer: it stays"""
    async def go():
        for how in ("none", "damaged", "unread", "unread, and one at the end"):
            g = Game()
            if how == "none":
                m._last_file(g.a).unlink(missing_ok=True)
            if how == "damaged":
                await g.queue()
                m._last_file(g.a).write_text("{")

            def newer():
                if how.endswith("end"):
                    m._set_last(g.a, gfx_pending=GOAL, gfx_want=g.seen(), gfx_for=m._accepted_for(g.a), gfx_req="newer")
            theirs = g.press()
            with g.counted(), unread(g, {1} if how.startswith("unread") else set()), for_now(filesafe, "commit", lambda *a, **k: (real(*a, **k), newer())[0]) as real:
                r = await theirs
            eq([r["ok"], g.writes, g.values()["ShadowQuality"], g.request()], [True, 1, "2", "newer" if how.endswith("end") else None], how)
    run(go())


@test
def what_waits_goes_by_its_own_number():
    """Its record can't be read as its turn comes: what's queued knows which it is. It's off in the same write as the files"""
    async def go():
        g = Game()
        await g.queue()
        seen = []

        def blind(appid):
            raise OSError(5, "it can't be read now")
        with for_now(m, "_waiting", blind), g.counted(after=lambda: seen.append(g.request())):
            await g.looked_at()
            eq([g.writes, seen, g.values()["ShadowQuality"], g.copies()], [1, [None], "2", 1])
            await nothing_later(g, "queued")
    run(go())


@test
def one_put_back_by_undoing():
    """Theirs was cut right after its record was written, and nobody has undone it yet. They press again: there was none waiting as they did, and undoing it brings the request back. It isn't left there under what's written: nothing is, and it's said; once more, and it takes its place"""
    def cut(*_, **__):
        raise Cut
    g = Game()
    rid = run(g.queue())
    with contextlib.suppress(Cut), for_now(filesafe, "done", cut):
        run(g.press())
    eq([g.request(), g.values()["ShadowQuality"], m._journal(g.a).exists()], [None, "2", True], "cut once it was all written")

    async def go():
        g.p = m.Plugin()
        with g.counted():
            r = await g.press()
            eq([r["ok"], r.get("code"), g.request(), g.values()["ShadowQuality"], g.writes], [False, "busy", rid, "0", 1])
            r = await g.press()
            eq([r["ok"], g.request(), g.values()["ShadowQuality"], g.copies()], [True, None, "2", 1])
            await nothing_later(g, "undone")
    run(go())


@test
def one_put_back_by_somebody_else():
    """Theirs waits for its turn, and there was none waiting as they pressed: the operation ahead had taken it off. That one's undone before theirs goes in (it was cut short and the plugin's starting, or its copy couldn't be confirmed): the request is back, and theirs isn't written over it"""
    async def go(how):
        g = Game()
        rid = await g.queue()
        pressed, loop = [], asyncio.get_running_loop()

        def noted():
            """They've pressed, there was none, and it waits for its turn (nobody else is asking in the meantime)"""
            end = time.monotonic() + 20
            while not looks:
                assert time.monotonic() < end, "it never looked at what waits"
                time.sleep(0.01)
            eq(looks[0], None, how)

        looks = []

        def looking(appid):
            out = waits(appid)
            if pressed:
                looks.append(out)
            return out
        if how == "started again":
            def cut(*_, **__):
                raise Cut
            real_thread = asyncio.to_thread

            async def here(f, *a, **k):  # (a cut in a thread would end the loop's too)
                return f(*a, **k)
            with for_now(asyncio, "to_thread", here), for_now(filesafe, "done", cut):
                try:
                    await g.press()
                except Cut:
                    pass
            assert asyncio.to_thread is real_thread
            eq([g.request(), m._journal(g.a).exists()], [None, True])
            g.p = m.Plugin()

            def recover(*a, **k):
                if not pressed:
                    pressed.append(asyncio.run_coroutine_threadsafe(g.press(), loop))
                    noted()
                return real(*a, **k)
            with for_now(m, "_waiting", looking) as waits, for_now(m, "_recover", recover) as real:
                await g.p._recover_pending(set())
                r = await asyncio.wrap_future(pressed[0])
        else:
            def done(*a, **k):
                if not pressed:
                    eq(g.request(), None)
                    pressed.append(asyncio.run_coroutine_threadsafe(g.press(), loop))
                    noted()
                    return False
                return real(*a, **k)
            with for_now(m, "_waiting", looking) as waits, for_now(filesafe, "done", done) as real:
                eq((await g.press())["ok"], False)
                r = await asyncio.wrap_future(pressed[0])
        eq([r["ok"], r.get("code"), g.request(), g.values()["ShadowQuality"]], [False, "busy", rid, "0"], how)
        with g.counted():
            eq([(await g.press())["ok"], g.request(), g.copies()], [True, None, 1], how)
            await nothing_later(g, how)
    for how in ("started again", "the one ahead"):
        run(go(how))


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
