"""Optimize pressed with the game closed while one queued before still waits for its turn (the game was open again, another process had its files): it takes that one's place, in the same write as the files.
Left there, it was written later, over whatever had been changed since, with a copy more. One queued after pressing is newer, and stays.
Made-up games in a folder of the run's own: nothing's opened nor installed. Usage: python3 tests/test_queue_replaced.py"""
import asyncio
import contextlib
import json
import sys
import threading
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


OTHER = "calidad"


async def as_asked(theirs=GOAL, waits=True) -> Game:
    """Optimize was pressed and written: shadows from 0 to 2, with a copy of what there was. Then one's queued for that priority, or for another, and it waits; and this one's on screen, with the file as it asks"""
    g = Game()
    f = m.PROFILES_DIR / f"{g.a}.json"
    d = json.loads(f.read_text())
    d["presets"][OTHER] = {**d["presets"][GOAL], "files": [{**x, "value": "3"} for x in d["presets"][GOAL]["files"]]}
    f.write_text(json.dumps(d))
    eq([(await g.press())["ok"], g.copies()], [True, 1])
    if waits:
        await g.p.set_game_goal(g.a, theirs)
        assert await g.p.queue_graphics(g.a, theirs, m._proposal(m._load_profile(g.a), theirs), m._accepted_for(g.a)) is True
        await g.p.set_game_goal(g.a, GOAL)
    return g


def held(g) -> list:
    """All that there is of it: its file, untouched, its copies and its record"""
    f = B.file_of(g.a)
    return [f.read_bytes(), f.stat().st_mtime_ns, f.stat().st_ino, m._stamps(g.a), g.last()]


def take_off(g, seen=None, asked=None):
    return g.p.graphics_as_asked(g.a, GOAL, seen or g.seen(), asked or m._accepted_for(g.a))


@test
def as_asked_already():
    """What waits goes, whatever its priority, and that's all: nothing's written of the game's, there's no copy more, and the rest of its record is as it was. What they change later stays, also if they go back to that priority.
    CONTROL: without it, that one's written over what they changed"""
    async def go():
        for theirs in (GOAL, OTHER):
            for pressed in (True, False):
                g = await as_asked(theirs)
                g.p._queue_stuck = {g.a}
                was = held(g)
                with g.counted():
                    if pressed:
                        eq([await take_off(g), g.request(), g.writes], [{"ok": True}, None, 0], theirs)
                        eq(held(g), [*was[:4], {**was[4], **m.NO_QUEUE, "gfx_waits": None}], theirs)
                        eq(g.a in g.p._queue_stuck, False)
                        await g.p.set_game_goal(g.a, theirs)
                        await nothing_later(g, theirs)
                    else:
                        set_by_hand(g)
                        await g.p.set_game_goal(g.a, theirs)
                        await g.looked_at(m.Plugin())
                        eq([g.request(), g.values()["ShadowQuality"]], [None, "2" if theirs == GOAL else "3"], (theirs, "nobody asked"))
        g = await as_asked(waits=False)  # none waits by now
        was = held(g)
        eq([await take_off(g), held(g)], [{"ok": True}, was])
    run(go())


@test
def restored_in_one_step():
    """"Restore my settings" right after: what there was before SweetSpot, at once. CONTROL: with it all written again there's a copy more, of the same, and the first time changes nothing"""
    async def go():
        for theirs in (GOAL, OTHER):
            g = await as_asked(theirs)
            eq([(await take_off(g))["ok"], (await g.p.restore_last(g.a))["ok"], g.values()["ShadowQuality"]], [True, True, "0"], theirs)
        g = await as_asked()
        eq([(await g.press())["ok"], g.copies(), (await g.p.restore_last(g.a))["ok"], g.values()["ShadowQuality"]], [True, 2, True, "2"], "written again")
    run(go())


@test
def as_asked_and_something_else_by_then():
    """Whatever's another by its turn, it's refused, what waits is the very same, and nothing's touched: a newer one, up to the last look; the file, or a setting; the priority, or what's proposed; the game open; its record or its file not to be read or written; somebody else with its files"""
    async def go():
        def at_the_last_look(g, do):
            """Between the look at it all and the last one"""
            n = []

            def look(appid, *a):
                n.append(1)
                out = real(appid, *a)
                if len(n) == 3:  # (as it's asked for, once the game's closed, once it has its turn: this is the one before the last)
                    do()
                return out
            real = m._another_waits
            return for_now(m, "_another_waits", look)

        def after_it(g):
            """By another process, that the records' lock here doesn't stop"""
            done = []

            def change(*a, **k):
                if not done:
                    done.append(1)
                    another(g)
                return real(*a, **k)
            real = m._change_last
            return for_now(m, "_change_last", change)

        @contextlib.contextmanager
        def no_room(g):
            def write(path, *a, **k):
                if path == m._last_file(g.a):
                    raise OSError(28, "no room")
                return real(path, *a, **k)
            with for_now(m, "_write_own", write) as real:
                yield

        @contextlib.contextmanager
        def taken(g):
            def turn(*a, **k):
                raise filesafe.Failed("busy", "another process")
            with for_now(filesafe, "turn", turn), for_now(m, "_recover", lambda appid: None):  # (that has a turn of its own, before)
                yield

        @contextlib.contextmanager
        def as_it_waits(g):
            """What's recommended is another, by the time it gets its turn"""
            def turn(*a, **k):
                f = m.PROFILES_DIR / f"{g.a}.json"
                f.write_text(f.read_text().replace('"value": "2"', '"value": "1"'))
                return real(*a, **k)
            with for_now(m, "_recover", lambda appid: None), for_now(filesafe, "turn", turn) as real:
                yield

        @contextlib.contextmanager
        def right_after(g, do):
            """They choose something once it's been looked at, right before the last look"""
            n = []

            def look(appid, *a):
                n.append(1)
                return real(appid, *a)

            def screen():
                if len(n) == 3:
                    n.append(1)
                    do()
                return seen()
            with for_now(m, "_another_waits", look) as real, for_now(m, "_screen_now", screen) as seen:
                yield

        async def still_open(self, appid):
            return False

        async def closed_by_then(self, appid):
            return True

        @contextlib.contextmanager
        def opened(g):
            with for_now(m.Plugin, "_wait_closed", closed_by_then), for_now(m, "_game_running", lambda a: True):
                yield
        now = contextlib.nullcontext
        cases = {
            "newer, by its turn": ("busy", lambda g: at_the_last_look_first(g), None),
            "newer, at the last look": ("busy", lambda g: at_the_last_look(g, lambda: another(g)), None),
            "newer, after the last look": ("busy", after_it, None),
            "set by hand before": ("proposal_changed", lambda g: (set_by_hand(g), now())[1], None),
            "set by hand at the last look": ("proposal_changed", lambda g: at_the_last_look(g, lambda: set_by_hand(g)), None),
            "its file's gone": ("proposal_changed", lambda g: (B.file_of(g.a).unlink(), now())[1], None),
            "another priority": ("moved_on", lambda g: at_the_last_look(g, lambda: m._set_last(g.a, goal_key=OTHER)), None),
            "another priority, right before the last look": ("moved_on", lambda g: right_after(g, lambda: m._set_last(g.a, goal_key=OTHER)), None),
            "another proposal, as it waits": ("proposal_changed", as_it_waits, None),
            "another proposal": ("proposal_changed", lambda g: now(), "another"),
            "open": ("running", lambda g: for_now(m.Plugin, "_wait_closed", still_open), None),
            "opened as it got its turn": ("running", opened, None),
            "it can't be told what waits": ("busy", lambda g: unread(g, {1}), None),
            "nor written": ("busy", no_room, None),
            "somebody has its files": ("busy", taken, None),
        }

        def at_the_last_look_first(g):
            async def closing(self, appid):
                another(g)
                return await closed(self, appid)
            cm = for_now(m.Plugin, "_wait_closed", closing)
            closed = m.Plugin._wait_closed
            return cm
        for why, (code, how, seen) in cases.items():
            for theirs in (GOAL, OTHER):
                g = await as_asked(theirs)
                rid, stamps = g.request(), m._stamps(g.a)
                theirs_ = take_off(g, seen)
                with g.counted():
                    with how(g):
                        r = await theirs_
                    eq([r["ok"], r["code"], r["rolled_back"], g.request(), g.writes, m._stamps(g.a) == stamps], [False, code, True, "newer" if "newer" in why else rid, 0, True], (why, theirs))
                if "hand" in why:
                    eq(g.values()["ShadowQuality"], "1", why)
                eq(m._op_get(g.a).get("graphics"), None, why)
    run(go())


@test
def as_asked_with_the_records_taken():
    """Another process has the games' records: it's waited for with nothing held (whoever else changes a record waits for that process, not for this), then refused. And if they're let go in time, it goes"""
    async def go():
        for let_go in (False, True):
            g = await as_asked()
            rid, since, held_long = g.request(), [], []

            def turn(folder, *a, **k):
                if folder != m.APPLIED_DIR or threading.get_ident() == loop_s:
                    return real(folder, *a, **k)
                since.append(time.monotonic())
                if let_go and len(since) > 5:
                    return real(folder, *a, **k)
                raise filesafe.Failed("busy", "another process")
            loop_s = threading.get_ident()
            with for_now(m, "LAST_WAIT", 3), for_now(filesafe, "turn", turn) as real:
                out = asyncio.create_task(take_off(g))
                while not out.done():
                    await asyncio.sleep(0.005)
                    t0 = time.monotonic()
                    with m._LAST_LOCK:
                        held_long.append(time.monotonic() - t0)
                r = await out
            eq([r["ok"], r.get("code"), g.request()], [True, None, None] if let_go else [False, "busy", rid], let_go)
            assert len(since) > 3 and max(held_long) < 1.5, (len(since), max(held_long))
    run(go())


@test
def as_asked_and_a_write_cut_short():
    """One that can't be undone: it's refused, and the game's left as incomplete, for it's told only once. One that somebody cuts short right before its turn: the files may go back, so what waits stays"""
    async def go():
        g = await as_asked()
        rid = g.request()
        with for_now(m, "_recover", lambda appid: {"rolled_back": False, "waiting": False}):
            r = await take_off(g)
        eq([r["ok"], r["code"], g.request(), m._op_get(g.a).get("graphics")], [False, "interrupted", rid, "interrupted"])
        eq([await take_off(g), g.request(), m._op_get(g.a).get("graphics")], [{"ok": True}, None, "interrupted"], "the request goes; what was left halfway isn't known to be right for that")
        g = await as_asked()
        rid = g.request()

        def cut(appid):
            m._journal(appid).write_text("{}")
        with for_now(m, "_recover", cut):
            r = await take_off(g)
        eq([r["ok"], r["code"], g.request(), m._op_get(g.a).get("graphics")], [False, "busy", rid, None])
    run(go())


@test
def whats_incomplete_stays_noted():
    """Taking a request off writes nothing, so it says nothing of what was left halfway before: why isn't looked at, nor whose. The other parts' neither"""
    async def go():
        for theirs in (GOAL, OTHER):
            for why in ("interrupted", "partial", "queue_failed", "file_missing", "unexpected"):
                g = await as_asked(theirs)
                m._op_set(g.a, "graphics", why)
                m._op_set(g.a, "power", "rejected")
                eq([await take_off(g), g.request(), m._op_get(g.a)], [{"ok": True}, None, {"graphics": why, "power": "rejected"}], (theirs, why))
    run(go())


@test
def another_ones_file_left_halfway():
    """The one that waits is another priority's, with a file more. It's cut short as it's written, and as this one's pressed that file can't be put back. This priority's own are as asked, so the request goes; but the other file
    isn't right, and nobody has looked at it: it goes on being told, after a restart too, till "Restore my settings" puts it back, in one step"""
    async def go():
        g = await as_asked(OTHER)
        a, b = B.file_of(g.a), B.file_of(g.a).with_name("b.ini")
        b.write_text("[Video]\nShadowQuality=0\n")
        f = m.PROFILES_DIR / f"{g.a}.json"
        d = json.loads(f.read_text())
        its = d["presets"][OTHER]["files"]
        its.append({**next(x for x in its if x["key"].endswith("ShadowQuality")), "file": its[0]["file"].replace("a.ini", "b.ini"), "label": "b"})
        f.write_text(json.dumps(d))
        await g.p.set_game_goal(g.a, OTHER)
        m._set_last(g.a, gfx_want=m._proposal(m._load_profile(g.a), OTHER), gfx_for=m._accepted_for(g.a))
        rid, was = g.request(), [a.read_bytes(), b.read_bytes()]
        real = filesafe.IO.replace

        def cut(src, dst):
            out = real(src, dst)
            if Path(dst).name == "b.ini":
                raise Cut
            return out

        def stuck(src, dst):
            if Path(dst).name == "b.ini":
                raise OSError(5, "it can't be written")
            return real(src, dst)
        filesafe.IO.replace = cut
        try:
            with contextlib.suppress(Cut):
                await g.looked_at()
            eq([a.read_bytes() == was[0], b.read_bytes() == was[1], m._journal(g.a).exists(), g.request()], [False, False, True, rid], "cut short, with both written")
            filesafe.IO.replace = stuck
            g.p = m.Plugin()  # started again, and they pick this one
            await g.p.set_game_goal(g.a, GOAL)
            r = await take_off(g)
        finally:
            filesafe.IO.replace = real
        half = b.read_bytes()
        eq([r["ok"], r["code"], a.read_bytes() == was[0], half == was[1], g.request(), m._op_get(g.a)], [False, "interrupted", True, False, rid, {"graphics": "interrupted"}], "this one's file is back, the other isn't")
        eq([await take_off(g), g.request(), b.read_bytes(), m._op_get(g.a)], [{"ok": True}, None, half, {"graphics": "interrupted"}], "the request goes, and it's still told")
        g.p = m.Plugin()
        await g.looked_at()
        eq([(await take_off(g))["ok"], b.read_bytes(), m._op_get(g.a)], [True, half, {"graphics": "interrupted"}], "after a restart, and pressing again")
        eq([(await g.p.restore_last(g.a))["ok"], a.read_bytes(), b.read_bytes(), m._op_get(g.a)], [True, *was, {}], "put back in one step: not incomplete any more")
    run(go())


@test
def as_asked_by_whatever_it_has():
    """Two files: both have to be as asked. What the game sets by itself doesn't count, as on screen. A priority with nothing to write: it's said so, and what waits stays"""
    async def go():
        for what, ok in (("both", True), ("the other isn't", False), ("the game's own", True), ("nothing", False)):
            g = await as_asked()
            if what in ("both", "the other isn't"):
                other = B.file_of(g.a).with_name("b.ini")
                other.write_text("[Video]\nShadowQuality=" + ("2" if ok else "0") + "\n")
            f = m.PROFILES_DIR / f"{g.a}.json"
            d = json.loads(f.read_text())
            its = d["presets"][GOAL]["files"]
            if what in ("both", "the other isn't"):
                its.append({**its[0], "file": its[0]["file"].replace("a.ini", "b.ini"), "label": "b"})
            if what == "nothing":
                d["presets"][GOAL]["files"] = []
            f.write_text(json.dumps(d))
            if what == "the game's own":
                set_by_hand(g)
                m._set_last(g.a, game_sets=[m._gkey(its[0])])
            rid = g.request()
            m._set_last(g.a, gfx_want=g.seen())
            r = await take_off(g)
            eq([r["ok"], g.request()], [ok, None if ok else rid], (what, r))
            eq(r.get("code"), "proposal_changed" if what == "the other isn't" else None, what)
            if what == "nothing":
                eq([r["error"], r["rolled_back"]], [m.tr("err.presetNoFiles"), True])
    run(go())


@test
def one_put_back_before_its_turn():
    """It's taken off, and a request that undoing brought back since isn't mistaken for it: refused, and there it is. Once more, and it goes"""
    async def go():
        g = await as_asked()
        rid = g.request()
        m._set_last(g.a, **m.NO_QUEUE)

        async def closing(self, appid):
            m._set_last(appid, gfx_pending=GOAL, gfx_want=g.seen(), gfx_for=m._accepted_for(appid), gfx_req=rid)
            return await closed(self, appid)
        with for_now(m.Plugin, "_wait_closed", closing) as closed:
            r = await take_off(g)
        eq([r["ok"], r["code"], g.request()], [False, "busy", rid])
        eq([await take_off(g), g.request(), g.copies()], [{"ok": True}, None, 1])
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
