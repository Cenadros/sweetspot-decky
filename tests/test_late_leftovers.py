"""Two things that got lost or crossed when a shortcut is made to open another game: graphics that wait, given up when the change couldn't be ended (no room), and a game's original values written late in the other's place.
Made-up games, a made-up full drive and barriers, in a folder of the run's own."""
import asyncio
import contextlib
import json
import shutil
import sys
import threading
import time
from pathlib import Path

from test_tune_hands import Between, told  # noqa: E402  (before test_installs: each takes the plugin as it's then)
from test_installs import ELF, HOME, INI, RUNNING, look, m, put, run, shortcuts, steam, two_programs

IDS, TESTS = iter(range(3190000100, 3190009999, 7)), []
GOAL = "calidad"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


# ---------------------------------------------------------------- what waits for the close

class Full:
    """No room as the game's data are being put away: `after` of them are moved, and no more."""

    def __init__(self, after=0):
        self.after = after

    def __enter__(self):
        self.real, n = m.custody._move, []

        def move(a, b):
            n.append(1)
            if len(n) > self.after:
                raise OSError(28, "No space left on device")
            return self.real(a, b)
        m.custody._move = move

    def __exit__(self, *x):
        m.custody._move = self.real


async def queues():
    """What was started to write what waits, done"""
    for _ in range(100):
        ts = [t for t in asyncio.all_tasks() if t is not asyncio.current_task() and "_apply_queued" in repr(t.get_coro())]
        if not ts:
            return
        await asyncio.wait(ts, timeout=20)


async def closes(a, p=None):
    try:
        await (p or m.Plugin())._on_exit(a)
    except OSError:
        pass  # (whoever watches the games goes on)
    await queues()


async def loads_again(a):
    """The plugin starts, with no game open, and nobody watching afterwards."""
    async def nothing(self):
        return None
    P = m.Plugin
    real = P._watch, P._yield_to_newer, m._running_appids
    P._watch = P._yield_to_newer = nothing
    m._running_appids = lambda: set()
    try:
        await P()._main()
        await queues()
    finally:
        P._watch, P._yield_to_newer, m._running_appids = real


async def looked_at(a, p=None):
    await (p or m.Plugin()).get_game(a)
    await queues()


def waiting() -> tuple:
    """A with graphics left for its close. → (id, what makes it open "A" or "B", whether each one's settings have been written)"""
    a = next(IDS)
    names = {"A": f"one{a}", "B": f"two{a}"}
    point, ini = two_programs(a, *names.values())
    look(a)

    async def queue():
        RUNNING.add(a)
        try:
            return await m.Plugin().queue_graphics(a, GOAL)
        finally:
            RUNNING.discard(a)
    eq(run(queue()), True)
    return a, lambda x: point(names[x]), lambda: [ini[n].read_text() != f"{INI}Owner={n}\n" for n in names.values()]


def with_no_room(then, at, after=0):
    """A → B with no room, `at` by the time `then` happens; and later there's room, A is there and it closes. → ([what waits, what's said] after it, what's written in the end)"""
    a, opens, written = waiting()
    said, real = [], m.Plugin._notice

    async def notice(self, appid, d):
        said.append(d.get("kind"))
    m.Plugin._notice = notice
    try:
        with Full(after):
            opens("B")
            run(m.Plugin().get_game(a))
            opens(at)
            run(then(a))
            now = [(m._get_last(a) or {}).get("gfx_pending"), [x for x in said if x.startswith("gfx")]]
            eq(written(), [False, False], "nothing's written meanwhile")
        opens("A")
        run(closes(a))
        run(looked_at(a))
        return now, written()
    finally:
        m.Plugin._notice = real


@test
def it_closes_before_theres_room():
    eq(with_no_room(closes, "A"), ([GOAL, []], [True, False]), "it goes on waiting, nobody's told it failed, and it's written once it can be")


@test
def the_plugin_loads_before_theres_room():
    eq(with_no_room(loads_again, "A"), ([GOAL, []], [True, False]))


@test
def looked_at_before_theres_room():
    eq(with_no_room(looked_at, "A"), ([GOAL, []], [True, False]))


@test
def with_the_other_one_there_it_waits():
    for then in (closes, loads_again, looked_at):
        eq(with_no_room(then, "B"), ([GOAL, []], [True, False]), then.__name__)


@test
def put_away_halfway_it_comes_back():
    for then in (closes, loads_again, looked_at):
        for at in "AB":
            eq(with_no_room(then, at, 1)[1], [True, False], f"{then.__name__}, {at}")


def written_once(way):
    """A's graphics wait since there was no room; there is, and then everything that may write them does, at once and again. way: what's opened meanwhile. → what's written each time, whose settings are, and what's said"""
    a, opens, written = waiting()
    said, did, notice, apply = [], [], m.Plugin._notice, m.Plugin.apply_graphics

    async def tells(self, appid, d):
        said.append(d.get("kind"))

    async def applies(self, appid, *x, **k):
        out = await apply(self, appid, *x, **k)
        did.append((bool(out.get("ok")), m._standing(appid) == A))
        return out

    async def all_at_once():
        p = m.Plugin()  # (the one there is: who writes what waits, one at a time, is told by it)
        await asyncio.gather(closes(a, p), looked_at(a, p), looked_at(a, p), closes(a, p))
        await loads_again(a)
    m.Plugin._notice, A = tells, m._standing(a)
    m.Plugin.apply_graphics = applies
    try:
        with Full():
            opens("B")
            run(m.Plugin().get_game(a))
            opens("A")
            for then in (closes, loads_again, looked_at, closes):
                run(then(a))
        eq([did, said.count("gfx_failed"), written()], [[], 0, [False, False]], "not even tried")
        for x in way:
            opens(x)
            run(all_at_once())
            if x == "B":
                eq([did, written(), (m._get_last(a) or {}).get("gfx_pending")], [[], [False, False], None], "it's put away with A's: nothing of it is B's")
        run(all_at_once())
        return did, written(), [x for x in said if x.startswith("gfx")], (m._get_last(a) or {}).get("gfx_pending")
    finally:
        m.Plugin._notice, m.Plugin.apply_graphics = notice, apply


@test
def once_theres_room_its_written_once_for_its_own():
    for way in ("A", "BA", "BBA"):
        eq(written_once(way), ([(True, True)], [True, False], ["gfx_applied"], None), way)


@test
def asked_for_by_three_at_once_its_tried_once():
    """Whoever writes what waits is asked three times, and nobody ends until the others have had their turn: one try, one write, said once."""
    a, _, written = waiting()
    p, did, said, apply, notice = m.Plugin(), [], [], m.Plugin.apply_graphics, m.Plugin._notice

    async def tells(self, appid, d):
        said.append(d.get("kind"))

    async def go():
        others = asyncio.Event()

        async def applies(self, appid, *x, **k):
            did.append(1)
            await asyncio.wait_for(others.wait(), 10)
            return await apply(self, appid, *x, **k)
        m.Plugin.apply_graphics = applies
        first = asyncio.create_task(p._apply_queued(a, GOAL))
        while not did:
            await asyncio.sleep(0.01)
        await asyncio.gather(p._apply_queued(a, GOAL), p._apply_queued(a, GOAL))
        others.set()
        await first
    m.Plugin._notice = tells
    try:
        run(asyncio.wait_for(go(), 30))
    finally:
        m.Plugin.apply_graphics, m.Plugin._notice = apply, notice
    eq([len(did), written(), said, len(m._stamps(a))], [1, [True, False], ["gfx_applied"], 1])


@test
def cut_short_just_as_its_being_written():
    """It had been looked at, and nothing had changed: B, no room, and A again before apply_graphics gets to its turn. It goes on waiting, with nothing said to have failed."""
    a, opens, written = waiting()
    said, notice, apply, n = [], m.Plugin._notice, m.Plugin.apply_graphics, []

    async def tells(self, appid, d):
        said.append(d.get("kind"))

    async def late(self, appid, *x, **k):
        n.append(1)
        opens("B")
        await m.Plugin().get_game(a)
        opens("A")
        return await apply(self, appid, *x, **k)
    m.Plugin._notice, m.Plugin.apply_graphics = tells, late
    m._op_set(a, "graphics", "interrupted")  # (something from before, that's still to be told)
    try:
        with Full():
            run(closes(a))
            last = m._get_last(a)
            eq([len(n), last["gfx_pending"], last["gfx_waits"], m._op_get(a), [x for x in said if x.startswith("gfx")], written()], [1, GOAL, True, {"graphics": "interrupted"}, [], [False, False]])
        m.Plugin.apply_graphics = apply
        run(closes(a))  # (this one ends the change that was cut short: whose it was isn't known till then, and what waits goes on waiting)
        eq([written(), m._get_last(a)["gfx_pending"]], [[False, False], GOAL])
        run(closes(a))
        eq([written(), [x for x in said if x.startswith("gfx")]], [[True, False], ["gfx_applied"]])
    finally:
        m.Plugin._notice, m.Plugin.apply_graphics = notice, apply


@test
def refused_before_its_written_for_what_the_other_one_has():
    """As it waits for its close it's made to open B, that has no such file, with room for everything; or what's remembered of the same program can't be written. Nothing has been: it goes on waiting, what was to be told before is
    still told, and it's written as A's there."""
    for case in ("no file", "no note"):
        a, opens, written = waiting()
        said, notice, closed, atomic = [], m.Plugin._notice, m.Plugin._wait_closed, m._write_atomic
        theirs = HOME / f"Juegos/two{a}/settings.ini"
        its = theirs.read_text()
        m._op_set(a, "graphics", "interrupted")

        async def tells(self, appid, d):
            said.append(d.get("kind"))

        async def waits(self, appid):
            theirs.unlink()
            opens("B")
            return True

        def no_note(path, text):
            if path == m.INSTALLS:
                raise OSError(28, "No space left on device")
            return atomic(path, text)
        m.Plugin._notice = tells
        p = m.Plugin()

        async def writes():
            await p._apply_queued(a, GOAL)
        try:
            if case == "no file":
                m.Plugin._wait_closed = waits
            else:
                exe = HOME / f"Juegos/one{a}/one{a}.x86_64"
                exe.write_bytes(exe.read_bytes() + b"updated")
                m._write_atomic = no_note
            run(writes())
        finally:
            m.Plugin._wait_closed, m._write_atomic = closed, atomic
        last = m._get_last(a)
        eq([last["gfx_pending"], last["gfx_waits"], m._op_get(a), [x for x in said if x.startswith("gfx")]], [GOAL, True, {"graphics": "interrupted"}, []], case)
        theirs.write_text(its)
        try:
            opens("A")
            run(looked_at(a))
            eq([written(), [x for x in said if x.startswith("gfx")]], [[True, False], ["gfx_applied"]], case)
        finally:
            m.Plugin._notice = notice


@test
def one_that_really_fails_is_said_as_ever():
    """It isn't kept waiting for ever, and it's said with no change of hands. If it failed as it was being written and the shortcut opens B by then, it isn't: the notice would say it of B."""
    for r, then in (({"ok": False, "code": "unexpected", "error": "made up"}, "A"), ({"ok": False, "code": "partial", "rolled_back": False, "error": "made up"}, "B")):
        really_fails(r, then)


def really_fails(r, then):
    a, opens, _ = waiting()
    said, notice, apply = [], m.Plugin._notice, m.Plugin.apply_graphics

    async def tells(self, appid, d):
        said.append(d.get("kind"))

    async def no(self, appid, *x, **k):
        opens(then)
        return r
    m.Plugin._notice, m.Plugin.apply_graphics = tells, no
    try:
        run(closes(a))
    finally:
        m.Plugin._notice, m.Plugin.apply_graphics = notice, apply
    eq([(m._get_last(a) or {}).get("gfx_pending"), [x for x in said if x.startswith("gfx")]], [None, ["gfx_failed"] if then == "A" else []], then)


@test
def with_no_room_for_anything():
    """Not even to note that it waits: once there is, a look at the panel is enough, with the plugin never closed in between."""
    a, opens, written = waiting()
    p, atomic, own, write = m.Plugin(), m._write_atomic, m._write_own, m.custody.write

    def full(*x):
        raise OSError(28, "No space left on device")

    async def one(then):
        try:
            await then
        except OSError:
            pass
        await queues()
    m._write_atomic = m._write_own = m.custody.write = full
    try:
        with Full():
            opens("B")
            run(one(p._on_exit(a)))
            opens("A")
    finally:
        m._write_atomic, m._write_own, m.custody.write = atomic, own, write
    last = m._get_last(a)
    eq([last["gfx_pending"], last.get("gfx_waits"), written()], [GOAL, None, [False, False]])
    run(one(p.get_game(a)))
    eq([written(), (m._get_last(a) or {}).get("gfx_pending")], [[True, False], None])


@test
def with_nothing_changed_its_written():
    for then in (closes, loads_again):
        a, _, written = waiting()
        run(then(a))
        eq([(m._get_last(a) or {}).get("gfx_pending"), written()], [None, [True, False]], then.__name__)


# ---------------------------------------------------------------- the original values

READERS = {"get_editor": [GOAL], "get_optimal": [GOAL], "game_status": []}


def read_late(reader, known, back=False) -> dict:
    """A thread has read A's settings, to keep them as its original values, and it's B's before it writes them. known: B had been seen before. back: and A's again by then. The two have the same file in folders of their own, all of A's at High
    and B's at Low. → B's original values and what it's offered, before and after the thread's done"""
    a = next(IDS)
    one, two = f"one{a}", f"two{a}"
    point, ini = two_programs(a, one, two)
    its = ini[two].read_text().replace("High", "Low")
    ini[two].write_text(its)
    f = m.DISCOVERED_DIR / f"{a}.baseline.json"

    def kept():
        offered = {g: {x["key"]: x["value"] for x in p.get("files") or []} for g, p in m._load_profile(a)["presets"].items()}
        return json.loads(f.read_text())["values"], offered
    if known:
        point(two)
        look(a)
    point(one)
    look(a)
    mine = kept()[0]
    f.unlink()  # (its file is known, and what it had isn't kept yet)
    real, there, go = m.GETTERS["ini"], threading.Event(), threading.Event()

    def getter(text, k):
        x = real(text, k)
        if sys._getframe(1).f_code.co_name == "_baseline" and threading.current_thread() is not threading.main_thread() and not there.is_set():
            there.set()
            assert go.wait(60)
        return x

    async def late():
        t = asyncio.create_task(getattr(m.Plugin(), reader)(a, *READERS[reader]))
        assert await asyncio.to_thread(there.wait, 60), "it's read in a thread"
        point(two)
        await m.Plugin().get_game(a)
        was = kept()
        if back:
            point(one)
            await m.Plugin().get_game(a)
        go.set()
        await t
        return was
    m.GETTERS["ini"] = getter
    try:
        was = run(late())
    finally:
        go.set()
        m.GETTERS["ini"] = real
    point(two)
    look(a)
    now = kept()
    r = run(m.Plugin().apply_graphics(a, GOAL)), run(m.Plugin().restore_last(a))
    eq([x["ok"] for x in r] + [ini[two].read_text() == its], [True] * 3, "restoring goes by its copies, not by these")
    point(one)
    look(a)
    eq(kept()[0], mine, "A's, as it's back")
    return {"was": was, "now": now, "A": mine}


@test
def original_values_read_late():
    """B's are A's from then on, and what B is offered changes with them."""
    bad = []
    for reader in READERS:
        for known in (True, False):
            r = read_late(reader, known)
            assert set(r["was"][0].values()) >= {"Low"} and r["was"][0] != r["A"]
            if r["now"] != r["was"]:
                bad.append((reader, "known" if known else "new", "A's values" if r["now"][0] == r["A"] else "others", "offered something else" if r["now"][1] != r["was"][1] else "offered the same"))
    eq(bad, [], "B's original values")


@test
def original_values_read_late_there_and_back():
    r = read_late("get_editor", True, True)
    eq(r["now"], r["was"])


def two_known() -> tuple:
    """A and B, seen, each with its file in a folder of its own: A's at High, B's at Low; A there, and its original values not kept yet. → (id, opens, the file they're kept in, A's)"""
    a = next(IDS)
    names = {"A": f"one{a}", "B": f"two{a}"}
    point, ini = two_programs(a, *names.values())
    ini[names["B"]].write_text(ini[names["B"]].read_text().replace("High", "Low"))
    f = m.DISCOVERED_DIR / f"{a}.baseline.json"
    for x in "BA":
        point(names[x])
        look(a)
    mine = json.loads(f.read_text())["values"]
    f.unlink()
    return a, lambda x: point(names[x]), f, mine


def read_by_baseline(by="_its_text", reader="_baseline") -> bool:
    """Whether who asks is _its_text (or `by`, for it), for _baseline (or another reader)"""
    names, f = [], sys._getframe(2)
    while f and len(names) < 5:
        names.append(f.f_code.co_name)
        f = f.f_back
    return names[0] == by and "_its_text" in names[:2] and reader in names[1:]


class AsRead:
    """`then` is run once, in the same thread, as _baseline's first try at the file has ended, whether it was read or not, and nothing's been taken from it yet; or, before, as it's about to look for the file"""

    def __init__(self, then, before=False):
        self.then, self.name, self.done = then, "_expand" if before else "_its_text", False

    def __enter__(self):
        self.real = getattr(m, self.name)

        def looks(*x, **k):
            if not self.done and read_by_baseline():
                self.done = True
                self.then()
            return self.real(*x, **k)

        def tried(*x, **k):
            out = self.real(*x, **k)
            if not self.done and sys._getframe(1).f_code.co_name == "_baseline":
                self.done = True
                self.then()
            return out
        setattr(m, self.name, looks if self.name == "_expand" else tried)
        return self

    def __exit__(self, *x):
        setattr(m, self.name, self.real)


def its_or_none(f, mine, at=""):
    """What's kept, if anything is, is the game's own"""
    eq(json.loads(f.read_text())["values"] if f.exists() else mine, mine, at)
    f.unlink(missing_ok=True)


@test
def the_file_of_one_and_the_name_of_the_other():
    """A → B → A with nobody looking at B: the file that's read is B's, though it's A's again as it'd be kept. It isn't, and the next one that reads them keeps A's. The same with B seen and back."""
    for seen in (False, True):
        a, opens, f, mine = two_known()

        def there():
            opens("B")
            seen and m.Plugin()._settle_install(a)

        def back():
            opens("A")
            seen and m.Plugin()._settle_install(a)
        with AsRead(there, before=True) as x, AsRead(back) as y:
            m._load_profile(a)
        eq([x.done, y.done], [True, True], f"seen: {seen}")
        its_or_none(f, mine, f"seen: {seen}")
        m._load_profile(a)
        eq(json.loads(f.read_text())["values"], mine, f"seen: {seen}")
    # nor what's read with B there, and A's data not put away yet
    a, opens, f, mine = two_known()
    opens("B")
    m._load_profile(a)
    eq(f.exists(), False)
    opens("A")
    look(a)
    eq(json.loads(f.read_text())["values"], mine)


@test
def original_values_of_who_knows_whom():
    """It isn't known what the shortcut opens: its file is cut, another account's is damaged, or its options are ones nobody knows. What's read then may be B's: it isn't kept as A's."""
    one, two = (m.STEAM / f"userdata/{n}/config/shortcuts.vdf" for n in (1, 2))

    def cut():
        one.write_bytes(one.read_bytes()[:-1])

    def damaged():
        two.parent.mkdir(parents=True, exist_ok=True)
        two.write_bytes(b"\0shortcuts\0\0")
    for breaks in (cut, damaged):
        a, opens, f, mine = two_known()
        opens("B")
        breaks()
        try:
            m._load_profile(a)
            eq(f.exists(), False, breaks.__name__)
        finally:
            two.unlink(missing_ok=True)
        opens("A")
        look(a)
        eq(json.loads(f.read_text())["values"], mine, breaks.__name__)


def reached_by_a_link() -> tuple:
    """A shortcut's program is reached by a link, that may be made to lead to B's; nothing Steam writes says so. → (id, leads("one" or "two"), the file its original
    values are kept in, A's)"""
    a = next(IDS)
    link, f = HOME / f"Juegos/link{a}", m.DISCOVERED_DIR / f"{a}.baseline.json"
    for x, level in (("one", "High"), ("two", "Low")):  # (both in a folder of the same name, that's how they're known)
        put(HOME / f"Juegos/{x}{a}/made{a}/game.x86_64", ELF)
        put(HOME / f"Juegos/{x}{a}/made{a}/settings.ini", INI.replace("High", level))

    def leads(x):
        link.unlink(missing_ok=True)
        link.symlink_to(HOME / f"Juegos/{x}{a}", target_is_directory=True)
    leads("one")
    shortcuts([(a, f"made{a}", link / f"made{a}/game.x86_64")])
    look(a)
    mine = json.loads(f.read_text())["values"]
    f.unlink()
    return a, leads, f, mine


class EachLook:
    """Each time _baseline looks for the file `before` is run, and `after` once it's got where it is: whoever asks whose it is, before and after, finds it as it was"""

    def __init__(self, before, after):
        self.before, self.after, self.n = before, after, 0

    def __enter__(self):
        self.real, self.where, self.links = m._expand, m._its_place, m._links_on
        m._expand, m._its_place, m._links_on = self.expands, self.places, self.follows
        return self

    def __exit__(self, *x):
        m._expand, m._its_place, m._links_on = self.real, self.where, self.links
        self.after()

    def follows(self, *x):
        self.before()
        return self.links(*x)

    def expands(self, *x):
        if read_by_baseline():
            self.n += 1
            self.before()
        return self.real(*x)

    def places(self, *x):
        try:
            return self.where(*x)
        finally:
            self.after()


class AsOpened:
    """`then` is run once as _baseline opens the file, right before it's opened; `after`, right after"""

    def __init__(self, then, after=lambda: None, reader="_baseline"):
        self.then, self.after, self.reader, self.done = then, after, reader, 0

    def __enter__(self):
        import builtins
        self.real, m.open = builtins.open, self.opens
        return self

    def __exit__(self, *x):
        del m.open

    def opens(self, *x, **k):
        if self.done or not read_by_baseline("_read_raw", self.reader):
            return self.real(*x, **k)
        self.done = 1
        self.then()
        f = self.real(*x, **k)
        self.after()
        return f


@test
def a_link_that_leads_elsewhere_meanwhile():
    """It leads to B from just before the file's looked for, and it does still as it'd be kept, or it's A's again by then, or just as it's been opened: what was read is B's, and it isn't kept as A's. The next one that reads them does it."""
    for back in ("not yet", "once it's read", "once it's opened"):
        a, leads, f, mine = reached_by_a_link()
        with contextlib.ExitStack() as s:
            one = s.enter_context(AsRead(lambda: leads("two"), before=True))
            two = s.enter_context(AsRead(lambda: leads("one"))) if back == "once it's read" else s.enter_context(AsOpened(lambda: None, lambda: leads("one"))) if back == "once it's opened" else one
            m._load_profile(a)
        assert one.done and (two.done or back == "once it's opened"), back  # (with B's place it isn't even opened)
        its_or_none(f, mine, back)
        leads("one")
        m._load_profile(a)
        eq(json.loads(f.read_text())["values"], mine, back)
    # and each time it's looked for it leads to B, and to A whenever it's asked whose it is: nothing that's asked before and after tells
    a, leads, f, mine = reached_by_a_link()
    with EachLook(lambda: leads("two"), lambda: leads("one")) as x:
        m._load_profile(a)
    eq([x.n > 0, f.exists()], [True, False], "each time")
    m._load_profile(a)
    eq(json.loads(f.read_text())["values"], mine)


@test
def the_file_changed_as_its_opened():
    """It was A's as it was looked for. Right before it's opened the link leads to B, or it's A's very folder that's put aside with a link to B's in its place; and it's as it was right after. What's kept, if anything is, is A's."""
    for how in ("the link", "the folder"):
        a, leads, f, mine = reached_by_a_link()
        d = HOME / f"Juegos/one{a}/made{a}"
        aside = d.with_name("aside")

        def then():
            if how == "the link":
                return leads("two")
            d.rename(aside)
            d.symlink_to(HOME / f"Juegos/two{a}/made{a}", target_is_directory=True)

        def after():
            if how == "the link":
                return leads("one")
            d.unlink()
            aside.rename(d)
        with AsOpened(then, after) as x:
            m._load_profile(a)
        assert x.done, how
        its_or_none(f, mine, how)
        m._load_profile(a)
        eq(json.loads(f.read_text())["values"], mine, how)


@test
def a_prefix_reached_by_a_link():
    """The same when it's the prefix that's a link, with the settings in it (a Steam game's, or a shortcut's): led to another one from just before it's looked for till it's been read."""
    for native in ("steam", "shortcut"):
        if native == "steam":
            a, _ = steam(f"Linked {next(IDS)}", {"made.exe": b"MZ"}, prefix=True)
        else:
            a = next(IDS)
            shortcuts([(a, f"made{a}", put(HOME / f"Juegos/made{a}/made{a}.exe", b"MZ"))])
        pfx, f = m.STEAM / f"steamapps/compatdata/{a}/pfx", m.DISCOVERED_DIR / f"{a}.baseline.json"
        shutil.rmtree(pfx, True)
        pfx.parent.mkdir(parents=True, exist_ok=True)
        for x, level in (("one", "High"), ("two", "Low")):
            put(HOME / f"prefixes/{x}{a}/drive_c/users/steamuser/AppData/Local/Made/settings.ini", INI.replace("High", level))

        def leads(x):
            pfx.unlink(missing_ok=True)
            pfx.symlink_to(HOME / f"prefixes/{x}{a}", target_is_directory=True)
        leads("one")
        m._save_discovered(a, {"file": "{user}/AppData/Local/Made/settings.ini", "format": "ini", "keys": ["Video/ShadowQuality", "Video/VSync"], "path": str(pfx)}, "made up")
        look(a)
        assert f.exists(), f"{native}: kept, with a link that stays"
        mine = json.loads(f.read_text())["values"]
        eq(mine["Video/ShadowQuality"], "High")
        f.unlink()
        with AsRead(lambda: leads("two"), before=True), AsRead(lambda: leads("one")):
            m._load_profile(a)
        its_or_none(f, mine, native)
        with EachLook(lambda: leads("two"), lambda: leads("one")) as x:
            m._load_profile(a)
        eq([x.n > 0, f.exists()], [True, False], f"{native}, each time")
        leads("two")
        m._load_profile(a)
        eq(f.exists(), False, f"{native}: it isn't where it was seen to lead, though it stays there")
        leads("one")
        with AsOpened(lambda: leads("two"), lambda: leads("one")) as x:  # (just as it's opened: it's A's very file that's opened, but the link isn't the same)
            m._load_profile(a)
        eq([x.done, json.loads(f.read_text())["values"] if f.exists() else mine], [1, mine], f"{native}, as it's opened")
        m._load_profile(a)
        eq(json.loads(f.read_text())["values"], mine, native)


def elsewhere_for_a_moment(a, leads, f, at):
    """`leads`("one") is where a game's own file is, `leads`("two") another's. With "one" there they're kept at the first look (the control). Then it leads to "two" as it's looked for, till it's been read or each time: they aren't."""
    leads("one")
    look(a)
    assert f.exists(), f"{at}: kept, with a place that stays"
    mine = json.loads(f.read_text())["values"]
    eq(mine["Video/ShadowQuality"], "High", at)
    f.unlink()
    with AsRead(lambda: leads("two"), before=True) as x, AsRead(lambda: leads("one")) as y:
        m._load_profile(a)
    eq([bool(x.done), bool(y.done)], [True, True], at)
    its_or_none(f, mine, at)
    with EachLook(lambda: leads("two"), lambda: leads("one")) as x:
        m._load_profile(a)
    eq([x.n > 0, f.exists()], [True, False], f"{at}, each time")
    m._load_profile(a)
    eq(json.loads(f.read_text())["values"], mine, at)


SPEC = {"format": "ini", "keys": ["Video/ShadowQuality", "Video/VSync"]}


def swapped(d: Path, other: Path):
    """→ leads: `d`, a folder of its own, is put aside with a link to `other` in its place, and put back"""
    aside = d.with_name(f"{d.name} aside")

    def leads(x):
        if x == "two" and not d.is_symlink():
            d.rename(aside)
            d.symlink_to(other, target_is_directory=True)
        elif x == "one" and d.is_symlink():
            d.unlink()
            aside.rename(d)
    return leads


@test
def a_folder_of_the_home_that_leads_elsewhere():
    """Settings in the home, that are never reached by a link: a Steam game's and a shortcut's."""
    for whose in ("steam", "shortcut"):
        n = next(IDS)
        one, two = HOME / f".config/Made{n}", HOME / f".config/Other{n}"
        put(one / "settings.ini", INI)
        put(two / "settings.ini", INI.replace("High", "Low"))
        if whose == "steam":
            a, _ = steam(f"Made{n}", {f"Made{n}.x86_64": ELF})
        else:
            a = n
            shortcuts([(a, f"Made{n}", put(HOME / f"Juegos/Made{n}/Made{n}.x86_64", ELF))])
        m._save_discovered(a, {"file": f"{{home}}/.config/Made{n}/settings.ini", **SPEC, "path": str(one / "settings.ini")}, "made up")
        elsewhere_for_a_moment(a, swapped(one, two), m.DISCOVERED_DIR / f"{a}.baseline.json", whose)


@test
def a_home_with_links_of_its_own():
    """What may stay as it is, and has to be kept: ~/.config's a link (to another drive), or the settings file is one, to another in the game's own folder. And if ~/.config leads elsewhere for a moment, or that file out of the folder,
    it isn't."""
    config, drive = HOME / ".config", HOME / "drive/config"
    was = config.with_name(".config before")
    config.mkdir(exist_ok=True)
    config.rename(was)
    try:
        for way in ("~/.config", "the file"):
            n = next(IDS)
            for x, level in (("one", "High"), ("two", "Low")):
                put(HOME / f"drive/{x}{n}/Made{n}/settings.ini", INI.replace("High", level))
            own = HOME / f"drive/one{n}/Made{n}"
            inner, its = own / "settings.ini", own / "real.ini"
            if way == "the file":
                inner.rename(its)

            def leads(x):
                config.unlink(missing_ok=True)
                config.symlink_to(HOME / f"drive/{x if way != 'the file' else 'one'}{n}", target_is_directory=True)
                if way == "the file":
                    inner.unlink(missing_ok=True)
                    inner.symlink_to(its if x == "one" else HOME / f"drive/two{n}/Made{n}/settings.ini")
                time.sleep(0.02)  # (the disk's clock moves on, as it does for whoever changes a link)
            leads("one")
            a, _ = steam(f"Made{n}", {f"Made{n}.x86_64": ELF})
            m._save_discovered(a, {"file": f"{{home}}/.config/Made{n}/settings.ini", **SPEC, "path": str(config / f"Made{n}/settings.ini")}, "made up")
            elsewhere_for_a_moment(a, leads, m.DISCOVERED_DIR / f"{a}.baseline.json", way)
            leads("two")
            if way == "the file":
                eq(m._read_values(a, m._load_discovered(a)), {}, "out of its folder")
                continue
            with AsOpened(lambda: None, lambda: leads("one"), "_read_values") as x:
                eq([m._read_values(a, m._load_discovered(a))["Video/ShadowQuality"], x.done], ["High", 1], "what it says now")
    finally:
        config.unlink(missing_ok=True)
        was.rename(config)


@test
def a_steam_games_folder_reached_by_a_link():
    """steamapps/common/<game> is a link, to another drive: it stays, or it leads to another game's for a moment. And a folder with no link, that's put aside for one."""
    for way in ("a link", "a folder"):
        n = next(IDS)
        a, d = steam(f"Linked{n}", {f"Linked{n}.x86_64": ELF, "settings.ini": INI})
        for x, level in (("one", "High"), ("two", "Low")):
            put(HOME / f"drive/{x}{n}/Linked{n}.x86_64", ELF)
            put(HOME / f"drive/{x}{n}/settings.ini", INI.replace("High", level))

        def link(x, d=d, n=n):
            shutil.rmtree(d) if not d.is_symlink() else d.unlink()
            d.symlink_to(HOME / f"drive/{x}{n}", target_is_directory=True)
        leads, f = link if way == "a link" else swapped(d, HOME / f"drive/two{n}"), m.DISCOVERED_DIR / f"{a}.baseline.json"
        elsewhere_for_a_moment(a, leads, f, way)
        f.unlink()
        leads("two")
        m._load_profile(a)
        eq(f.exists(), False, f"{way}: it isn't where it was seen to lead, though it stays there")
        leads("one")


@test
def a_shortcuts_own_folder_that_leads_elsewhere():
    """No link by which its program's reached: it's its own folder, or the one that's in, that's put aside with a link to another's in its place."""
    for up in (False, True):
        a = next(IDS)
        for x, level in (("one", "High"), ("two", "Low")):
            put(HOME / f"Juegos/{x}{a}/made{a}/made{a}.x86_64", ELF)
            put(HOME / f"Juegos/{x}{a}/made{a}/settings.ini", INI.replace("High", level))
        one, two = (HOME / f"Juegos/{x}{a}" / ("" if up else f"made{a}") for x in ("one", "two"))
        shortcuts([(a, f"made{a}", HOME / f"Juegos/one{a}/made{a}/made{a}.x86_64")])
        elsewhere_for_a_moment(a, swapped(one, two), m.DISCOVERED_DIR / f"{a}.baseline.json", f"up: {up}")


@test
def a_folder_inside_the_others():
    """A's folder is in B's, and the link that A's reached by leads for a moment to B's: A's program is in there, but that isn't its folder. The same with Unreal's, whose program is two folders down."""
    for exe in ("made{}.x86_64", "Binaries/Linux/made{}.x86_64"):
        a = next(IDS)
        b, link = HOME / f"Juegos/big{a}/made{a}", HOME / f"Juegos/link{a}"
        put(b / exe.format(a), ELF)
        put(b / "settings.ini", INI.replace("High", "Low"))
        own = b / f"sub/made{a}"
        put(own / exe.format(a), ELF)
        put(own / "settings.ini", INI)

        def leads(x, a=a, b=b, own=own, link=link):
            link.unlink(missing_ok=True)
            link.symlink_to((own if x == "one" else b).parent, target_is_directory=True)
        leads("one")
        shortcuts([(a, f"made{a}", link / f"made{a}" / exe.format(a))])
        m._save_discovered(a, {"file": "{install}/settings.ini", **SPEC, "path": str(own / "settings.ini")}, "made up")
        f = m.DISCOVERED_DIR / f"{a}.baseline.json"
        elsewhere_for_a_moment(a, leads, f, exe)
        f.unlink()
        leads("two")
        eq([m._baseline(a, m._load_discovered(a)), f.exists()], [{}, False], f"{exe}: and it stays there")
        leads("one")


def shown(a) -> dict:
    """What's told of a game that comes from its original values: the editor's rows, by the door a view asks through and by itself, and what each priority proposes, as the panel's told and as Optimize would write it"""
    p, by = m.Plugin(), lambda rows: {r["key"]: r["value"] for r in rows or []}
    door, prof, g = run(p.look(a, m._whose(a), "get_editor", [GOAL])), m._load_profile(a) or {}, run(p.get_game(a))
    offers = lambda x: {k: {f["key"]: f["value"] for f in v.get("files") or []} for k, v in (x.get("presets") or {}).items()}  # noqa: E731
    return {"editor": by(door.get("out")) if door["done"] else None, "rows": by(m._editor_rows(a, GOAL)), "offers": offers(prof), "panel": offers(g.get("profile") or {}), "prints": g.get("proposals"), "values": m._baseline(a, m._load_discovered(a) or {**SPEC, "file": ""})}


@test
def nothing_of_the_others_is_told_either():
    """They weren't kept, and they aren't told: with the place leading elsewhere for a moment, each time it's looked for or for good, what the editor shows and what's proposed is A's or nothing at all, never what comes of B's values."""
    def linked():
        a, leads, f, _ = reached_by_a_link()
        return a, leads, f

    def homes():
        n = next(IDS)
        one, two = HOME / f".config/Made{n}", HOME / f".config/Other{n}"
        put(one / "settings.ini", INI)
        put(two / "settings.ini", INI.replace("High", "Low"))
        shortcuts([(n, f"Made{n}", put(HOME / f"Juegos/Made{n}/Made{n}.x86_64", ELF))])
        m._save_discovered(n, {"file": f"{{home}}/.config/Made{n}/settings.ini", **SPEC, "path": str(one / "settings.ini")}, "made up")
        look(n)
        return n, swapped(one, two), m.DISCOVERED_DIR / f"{n}.baseline.json"

    def steams():
        n = next(IDS)
        a, d = steam(f"Told{n}", {f"Told{n}.x86_64": ELF, "settings.ini": INI})
        put(HOME / f"drive/two{n}/settings.ini", INI.replace("High", "Low"))
        put(HOME / f"drive/two{n}/Told{n}.x86_64", ELF)
        look(a)
        return a, swapped(d, HOME / f"drive/two{n}"), m.DISCOVERED_DIR / f"{a}.baseline.json"
    for made in (linked, homes, steams):
        a, leads, f = made()
        was = shown(a)
        assert was["rows"] and was["editor"] == was["rows"] and any(was["offers"].values()), made.__name__
        f.unlink(missing_ok=True)
        eq(shown(a), was, f"{made.__name__}: the control")

        def moment(what):
            """Just that one thing asked for, with the place led elsewhere from as the file's looked for till it's been read"""
            f.unlink(missing_ok=True)
            with AsRead(lambda: leads("two"), before=True) as x, AsRead(lambda: leads("one")):
                out = what()
            assert x.done, made.__name__
            return out
        by = lambda rows: {r["key"]: r["value"] for r in rows or []}  # noqa: E731
        door = moment(lambda: run(m.Plugin().look(a, m._whose(a), "get_editor", [GOAL])))
        eq([door["done"], by(door.get("out"))], [True, was["editor"]], f"{made.__name__}: the editor")
        eq(by(moment(lambda: m._editor_rows(a, GOAL))), was["rows"], f"{made.__name__}: its rows")
        eq(moment(lambda: m._baseline(a, m._load_discovered(a))), was["values"], made.__name__)
        got = moment(lambda: m._load_profile(a))
        eq({k: {x["key"]: x["value"] for x in v.get("files") or []} for k, v in got["presets"].items()}, was["offers"], f"{made.__name__}: what's proposed")
        # each time, or for good: there's nowhere to take A's from
        for way in ("each time", "for good"):
            f.unlink(missing_ok=True)
            with contextlib.ExitStack() as s:
                s.callback(leads, "one")
                if way == "each time":
                    s.enter_context(EachLook(lambda: leads("two"), lambda: leads("one")))
                else:
                    leads("two")
                values, rows, prof = m._baseline(a, m._load_discovered(a)), m._editor_rows(a, GOAL), m._load_profile(a) or {}
            assert values in ({}, was["values"]), f"{made.__name__}, {way}: {values}"
            eq([by(rows) in ({}, was["rows"]), f.exists()], [True, False], f"{made.__name__}, {way}: {by(rows)}")
            for k, v in (prof.get("presets") or {}).items():
                assert {x["key"]: x["value"] for x in v.get("files") or []} in ({}, was["offers"].get(k)), f"{made.__name__}, {way}: {k}"
        eq(shown(a), was, f"{made.__name__}: and as it was, once it leads where it did")


@test
def what_the_file_says_now_is_its_own_too():
    """The current values, that the table and Unreal's proposals go by, are read by the same door. And a whole look at a game (get_game), with the link led to B and back between any two of its waits, is all A's."""
    a, leads, f, _ = reached_by_a_link()
    spec = m._load_discovered(a)
    was = m._read_values(a, spec)
    eq(was["Video/ShadowQuality"], "High")
    expand, text, n = m._expand, m._its_text, []

    def looks(*x):
        n or leads("two")
        n.append(1)
        return expand(*x)

    def tried(*x):
        out = text(*x)
        leads("one")
        return out
    m._expand, m._its_text = looks, tried
    try:
        eq([m._read_values(a, spec), len(n) > 1], [was, True], "for a moment")
    finally:
        m._expand, m._its_text = expand, text
    leads("two")
    eq(m._read_values(a, spec), {}, "for good")
    leads("one")
    eq(m._read_values(a, spec), was)
    # it's made to open B just as it's been opened: what's told is B's, whose it is now
    b, opens, _, _ = two_known()
    theirs = m._load_discovered(b)
    eq(m._read_values(b, theirs)["Video/ShadowQuality"], "High")

    def changes():
        opens("B")
        m.Plugin()._settle_install(b)
    with AsOpened(lambda: None, changes, "_read_values") as x:
        eq([m._read_values(b, theirs)["Video/ShadowQuality"], x.done], ["Low", 1], "whose it is by the end")
    mine = told(look(a)[0])

    async def moment():
        leads("two")
        time.sleep(0.02)
        leads("one")

    async def two():
        leads("two")
    with Between(moment, nth=0) as x:
        look(a)
    assert x.n >= 10, x.n
    for nth in range(1, x.n + 1):
        with Between(moment, nth) as y:
            eq(told(look(a)[0]), mine, f"wait {nth}")
        assert y.n > x.n, f"wait {nth}: it's read again"
    # led there at one wait and back at the next one
    for nth in range(1, x.n, 3):
        async def back():
            leads("one")
        with Between(two, nth), Between(back, nth + 1):
            eq(told(look(a)[0]), mine, f"waits {nth} and {nth + 1}")


def places() -> list:
    """Three ways for a game's folder to lead to another's: → [(name, id, leads, its file, the other's)]"""
    a, link, f, _ = reached_by_a_link()
    out = [("a link", a, link, HOME / f"Juegos/one{a}/made{a}/settings.ini", HOME / f"Juegos/two{a}/made{a}/settings.ini")]
    n = next(IDS)
    b, d = steam(f"Now{n}", {f"Now{n}.x86_64": ELF, "settings.ini": INI})
    two = HOME / f"drive/two{n}"
    put(two / f"Now{n}.x86_64", ELF)
    out.append(("a Steam game's", b, swapped(d, two), d / "settings.ini", put(two / "settings.ini", INI.replace("High", "Low"))))
    h = next(IDS)
    one, other = HOME / f".config/Now{h}", HOME / f".config/Other{h}"
    put(one / "settings.ini", INI)
    shortcuts([(a, f"made{a}", HOME / f"Juegos/link{a}/made{a}/game.x86_64"), (h, f"Now{h}", put(HOME / f"Juegos/Now{h}/Now{h}.x86_64", ELF))])
    m._save_discovered(h, {"file": f"{{home}}/.config/Now{h}/settings.ini", **SPEC, "path": str(one / "settings.ini")}, "made up")
    out.append(("in the home", h, swapped(one, other), one / "settings.ini", put(other / "settings.ini", INI.replace("High", "Low"))))
    for _, x, *_ in out:
        look(x)
    return out


@contextlib.contextmanager
def led_as(reader, leads, for_good=False):
    """The place leads elsewhere from as `reader` itself looks for the file (not what it calls before), till its first try has ended (or for good: till this ends)"""
    expand, text, n = m._expand, m._its_text, []

    def by() -> bool:
        f = sys._getframe(2)
        while f and f.f_code.co_name in ("_its_text", "tried", "_own_text", "read", "<listcomp>", "<dictcomp>"):
            f = f.f_back
        return bool(f) and f.f_code.co_name in (reader, "compare" if reader == "_compare_applied" else reader)

    def looks(*x):
        if not n and by():
            n.append(1)
            leads("two")
        return expand(*x)

    def tried(*x):
        out = text(*x)
        if n and not for_good:
            leads("one")
        return out
    m._expand, m._its_text = looks, tried
    try:
        yield n
    finally:
        m._expand, m._its_text = expand, text
        leads("one")


@test
def nobody_who_reads_it_goes_by_the_others():
    """Each function that reads a game's settings by itself, with the place led elsewhere just as it does: for a moment, and it says what it always did; for good, and it says that it isn't known. Never what the other's file says."""
    for name, a, leads, own, other in places():
        spec, pr = m._load_profile(a)["capture"], m._load_profile(a)["presets"][GOAL]
        other.write_text(other.read_text() + "[FrameGeneration]\nEnabled=true\n")
        rec = {"changes": [{"file": spec["file"], "format": "ini", "key": "Video/ShadowQuality", "value": "High", "label": "x"}]}
        ways = {"_diff_rows": lambda: m._diff_rows(a, pr), "_fg_now": lambda: m._fg_now(a, {"capture": spec}), "_compare_applied": lambda: m._compare_applied(a, rec), "_gfx_now": lambda: m._gfx_now(a, GOAL),
                "_whole_now": lambda: m._whole_now(a, GOAL), "_read_values": lambda: m._read_values(a, spec)}
        for reader, says in ways.items():
            m._FG_SEEN.clear()
            was = says()
            m._FG_SEEN.clear()
            with led_as(reader, leads) as n:
                eq([says(), n], [was, [1]], f"{name}, {reader}")
            m._FG_SEEN.clear()
            with led_as(reader, leads, True):
                try:
                    out = says()
                except OSError:
                    out = None
            text = json.dumps(out, default=str)
            assert out in (None, {}, "ambiguous", {"state": "unknown"}) or "Low" not in text.replace('"new": "Low"', "").replace("Bajo", "Low").replace('"new": "Low"', ""), f"{name}, {reader}: {text[:300]}"
            eq(says(), was, f"{name}, {reader}: and nothing of it stays")


@test
def nor_is_it_kept_nor_written():
    """Capturing the game's settings, and Optimize, that works out what it writes from what's there: read elsewhere they're refused, and neither file's touched; it isn't taken for one that's missing, nor made anew. Gone just for the moment it's
    read, the same."""
    for name, a, leads, own, other in places():
        p, texts, caps = m.Plugin(), lambda own=own, other=other: [own.read_text(), other.read_text()], m._load_captures(a)
        was = texts()
        for what in ("capture_preset", "_apply_graphics"):
            ask = lambda: run(p.capture_preset(a, GOAL) if what == "capture_preset" else p.apply_graphics(a, GOAL))  # noqa: E731, B023
            with led_as(what, leads, True) as n:
                r = ask()
            eq([r["ok"], r.get("code"), n, texts(), m._load_captures(a), m._stamps(a)], [False, "outside", [1], was, caps, []], f"{name}, {what}")
        real = m._own_text
        files = m._load_profile(a)["presets"][GOAL]["files"]
        prof, create = m._load_profile, [{**f, "create": True} for f in files]
        for made in (False, True):
            m._own_text = lambda appid, token, raw=False: None if sys._getframe(1).f_code.co_name == "_apply_graphics" else real(appid, token, raw)
            if made:  # (one that may be made if it isn't there: it is)
                m._load_profile = lambda appid: {**prof(appid), "presets": {**prof(appid)["presets"], GOAL: {**prof(appid)["presets"][GOAL], "files": create}}}
            try:
                r = run(p.apply_graphics(a, GOAL))
            finally:
                m._own_text, m._load_profile = real, prof
            eq([r["ok"], r.get("code"), texts(), m._stamps(a)], [False, "file_missing", was, []], f"{name}, made: {made}")
        with led_as("_apply_graphics", leads) as n:
            r = run(p.apply_graphics(a, GOAL))
        if r["ok"]:
            now = texts()
            assert n == [1] and now[0] != was[0] and "Low" not in now[0].replace(was[0], ""), name
            eq(now[1], was[1], f"{name}: the other's")
            run(p.restore_last(a))
        eq(texts(), was, name)


@test
def the_copy_is_of_its_own_file():
    """What Restore goes back to: with the place led elsewhere only as the copy's made, before Optimize or "Learn this game" writes, that copy never holds the other's file. It's refused, or it's a copy of the game's own; and going back leaves
    each one as it was, byte for byte."""
    for name, a, leads, own, other in places():
        was, p = [own.read_bytes(), other.read_bytes()], m.Plugin()
        for what in ("copy2", "backup"):  # (as it's copied, that's compared next; and all through)
            where = m.filesafe.IO if what == "copy2" else m.filesafe
            real, n = getattr(where, what), []

            def copies(*x, real=real, n=n, **k):
                n.append(1)
                leads("two")
                try:
                    return real(*x, **k)
                finally:
                    leads("one")
            setattr(where, what, staticmethod(copies) if what == "copy2" else copies)
            try:
                r = run(p.apply_graphics(a, GOAL))
            finally:
                setattr(where, what, staticmethod(real) if what == "copy2" else real)
            assert n, name
            kept = [f.read_bytes() for f in (m.BACKUP_DIR / str(a)).rglob("*.bak")]
            eq([k == was[0] for k in kept], [True] * len(kept), f"{name}, {what}: what the copy holds")
            # by a link its own is still where it was seen to be, and it's copied from there; with its very folder led elsewhere there's no telling: nothing's written
            fine = name == "a link"
            eq([r["ok"], r.get("code"), len(kept), other.read_bytes()], [fine, None if fine else "backup_failed" if what == "copy2" else "file_changed", int(fine), was[1]], f"{name}, {what}: {r}")
            if fine:
                eq(run(p.restore_last(a))["ok"], True, name)
            eq([own.read_bytes(), other.read_bytes()], was, f"{name}, {what}: back")
            shutil.rmtree(m.BACKUP_DIR / str(a), True)
        # each of the learning's own steps
        spec = m._load_discovered(a)
        path = m._expand(spec["file"], a)
        for for_good in (False, True, "all through"):
            with led_as("_learn_backup", leads, for_good):
                for_good == "all through" and leads("two")
                try:
                    m._learn_backup(a, path, spec["file"])
                except OSError:
                    pass
            mark = m.LEARN_DIR / f"{a}.orig.json"
            assert not mark.exists() or bytes.fromhex(json.loads(mark.read_text())["hex"]) == was[0], f"{name}, {for_good}"
            eq([m._learn_restore(a), own.read_bytes(), other.read_bytes()], [True, *was], f"{name}, {for_good}")
        m._learn_backup(a, path, spec["file"])  # (the control)
        own.write_text("a run's")
        eq([m._learn_restore(a), own.read_bytes()], [True, was[0]], name)


@test
def an_automatic_way_back_is_to_its_own():
    """filesafe by itself, on plain files: a path that leads to A as it's checked and as it's written, and to B only as its copy's made (or to nothing at all). It's refused before anything's written, or the copy is A's, by its own name, and
    undoing it leaves A as it was. And Optimize, whole, undone halfway: the same."""
    fs, root = m.filesafe, HOME / f"plain{next(IDS)}"
    for elsewhere in ("B", "nowhere", "A"):
        d = root / elsewhere
        put(d / "a/f.ini", "A's\n")
        put(d / "b/f.ini", "B's\n")
        link, p = d / "link", d / "link/f.ini"

        def leads(x, d=d, link=link):
            link.unlink(missing_ok=True)
            link.symlink_to(d / {"A": "a", "B": "b", "nowhere": "none"}[x], target_is_directory=True)
        for given in (True, False):  # (told where it is, or not: then it's seen as it's written)
            leads("A")
            at, journal = d / f"copy{given}", d / f"journal{given}.json"
            lands = fs.landings({p: b"new A\n"})
            leads(elsewhere)
            fs.backup(at, [p], {"kind": "optimize"}, *([lands] if given else []))
            leads("A")
            try:
                fs.commit({p: b"new A\n"}, at, journal, real=lands, finish=False)
                wrote = True
            except fs.Failed as e:
                eq([e.code, e.rolled_back], ["file_changed", True], elsewhere)
                wrote = False
            eq(wrote, given or elsewhere == "A", f"{elsewhere}, {given}")
            man = json.loads((at / fs.PENDING).read_text())["files"]
            eq([e["path"] for e in man], [str(p)], "by its own name")
            if wrote:
                j = json.loads(journal.read_text())
                eq((d / "a/f.ini").read_text(), "new A\n")
                eq(fs.put_back([p], at, j["written"], j["real"])["restored"], [str(p)])
            eq([(d / "a/f.ini").read_text(), (d / "b/f.ini").read_text()], ["A's\n", "B's\n"], f"{elsewhere}, {given}")
    # what's put back goes where it was taken from, though the path leads elsewhere right after that's been looked at
    leads("A")
    at, lands = d / "last", fs.landings({p: b"new A\n"})
    fs.backup(at, [p], {"kind": "optimize"}, lands)
    fs.commit({p: b"new A\n"}, at, d / "last.json", real=lands, finish=False)
    j, real = json.loads((d / "last.json").read_text()), fs._elsewhere

    def looked(*x):
        out = real(*x)
        leads("B")
        return out
    fs._elsewhere = looked
    try:
        fs.put_back([p], at, j["written"], j["real"])
    finally:
        fs._elsewhere = real
    eq([(d / "a/f.ini").read_text(), (d / "b/f.ini").read_text()], ["A's\n", "B's\n"], "as it's put back")
    # Optimize, that writes and then can't be recorded
    for name, a, lead, own, other in places():
        was, copy, done = [own.read_bytes(), other.read_bytes()], fs.backup, fs.recorded

        def copies(*x, copy=copy, lead=lead, **k):
            lead("two")
            try:
                return copy(*x, **k)
            finally:
                lead("one")

        def fails(*x, **k):
            raise OSError(28, "No space left on device")
        fs.backup, fs.recorded = copies, fails
        try:
            r = run(m.Plugin().apply_graphics(a, GOAL))
        finally:
            fs.backup, fs.recorded = copy, done
        eq([r["ok"], own.read_bytes(), other.read_bytes(), m._stamps(a), m._journal(a).exists()], [False, *was, [], False], f"{name}: {r}")


@test
def what_its_changed_from_is_what_was_copied():
    """The file's written by the game between what Optimize works out from it and its copy: it isn't written over by something worked out from what isn't there any more, and nothing's left behind."""
    a, _, f, _ = two_known()
    own = HOME / f"Juegos/one{a}/settings.ini"
    real, now = m._snapshot, INI.replace("High", "Medium") + "Played=yes\n"

    def later(*x, **k):
        own.write_text(now)
        return real(*x, **k)
    m._snapshot = later
    try:
        r = run(m.Plugin().apply_graphics(a, GOAL))
    finally:
        m._snapshot = real
    eq([r["ok"], own.read_text(), m._stamps(a), list((m.BACKUP_DIR / str(a)).glob("2*"))], [False, now, [], []], str(r))


@test
def whats_queued_isnt_lost_for_a_file_saved_meanwhile():
    """Left for the close by Optimize, and the file's saved once more (its launcher, Steam's cloud) between its read and its copy: it's worked out again from what's there now. Saved every time, it goes on waiting, with nothing
    failed nor told, until it can be. A Steam game's and a shortcut's. A copy that can't be made at all is still a failure."""
    for name, a, leads, own, other in places():
        for times in (1, 99):
            p, told, n = m.Plugin(), [], []
            own.write_text(INI)

            async def notice(appid, what, told=told):
                told.append(what["kind"])
            p._notice = notice
            m._set_last(a, preset=None, gfx_pending=GOAL, gfx_id=f"made{times}")
            real = m._snapshot

            def later(*x, n=n, times=times, own=own, real=real, **k):
                n.append(1)
                if len(n) <= times:
                    own.write_text(INI + f"Played={len(n)}\n")
                return real(*x, **k)
            m._snapshot = later
            try:
                run(p._write_queued(a, GOAL))
            finally:
                m._snapshot = real
            last = m._get_last(a)
            what = f"{name}, {times}: {last}"
            eq(len(n), 2, what)
            if times == 99:
                eq([told, last.get("gfx_pending"), bool(last.get("gfx_waits")), own.read_text(), m._op_get(a).get("graphics"), m._stamps(a)],
                   [[], GOAL, True, INI + "Played=2\n", None, []], what)
                run(p._write_queued(a, GOAL))  # (the next look or close)
                last = m._get_last(a)
            eq([told, last.get("gfx_pending"), last.get("gfx_waits"), "ShadowQuality=High" in own.read_text(), f"Played={min(times, 2)}\n" in own.read_text()],
               [["gfx_applied"], None, None, False, True], what)
            eq(run(p.restore_last(a))["ok"], True, what)
            eq(own.read_text(), INI + f"Played={min(times, 2)}\n", what)
            shutil.rmtree(m.BACKUP_DIR / str(a), True)
        real = m.filesafe.IO.copy2
        for how, bad, end in (("saved as it's copied", 1, "gfx_applied"), ("a disk that fails once", 1, "gfx_applied"), ("saved each time it's copied", 99, None), ("a disk that fails", 99, "gfx_failed")):
            own.write_text(INI)
            m._set_last(a, preset=None, gfx_pending=GOAL, gfx_id=how)
            n = []

            def fails(src, dst, *x, how=how, bad=bad, n=n, own=own, real=real):
                n.append(1)
                if len(n) > bad:
                    return real(src, dst, *x)
                if how[0] == "a":
                    raise OSError(5, "made up")
                real(src, dst, *x)
                own.write_text(INI + f"Played=yes{len(n)}\n")
            m.filesafe.IO.copy2 = staticmethod(fails)
            told.clear()
            try:
                run(p._write_queued(a, GOAL))
            finally:
                m.filesafe.IO.copy2 = staticmethod(real)
            eq([told, m._get_last(a).get("gfx_pending"), len(n)], [[end] if end else [], None if end else GOAL, 2], f"{name}: {how}")
            eq(m._op_get(a).get("graphics"), "backup_failed" if end == "gfx_failed" else None, f"{name}: {how}")  # (a real failure is told, once)
            eq("Played=yes" in own.read_text(), how[0] == "s", f"{name}: {how}")


@test
def tried_again_only_for_the_request_that_waits():
    """The queued write is tried again, and the player cancels it or asks again for the same priority (another request): right after the first refusal, as the second try makes its copy, or right after that's refused too. The old one doesn't
    write, nor leaves the new one waiting, nor removes it, nor says anything failed."""
    for code in ("file_changed", "backup_failed"):
        for when in ("between", "copying", "after"):
            for new in (False, True):
                a, _, _, _ = two_known()
                own, p, told, tries, copies = HOME / f"Juegos/one{a}/settings.ini", m.Plugin(), [], [], []
                what = f"{code}, {when}, {'asked again' if new else 'cancelled'}"

                async def notice(appid, x, told=told):
                    told.append(x["kind"])
                p._notice = notice
                m._set_last(a, goal=GOAL)
                eq(run(p.queue_graphics(a, GOAL)), True, what)
                old, was = m._get_last(a)["gfx_req"], own.read_bytes()

                async def changes(p=p, a=a, new=new):
                    eq(await p.queue_graphics(a, GOAL if new else None), True)
                tried, snapshot = p.apply_graphics, m._snapshot

                async def tries_it(*x, tried=tried, tries=tries, when=when, changes=changes, **k):
                    r = await tried(*x, **k)
                    tries.append(r.get("code"))
                    if (when, len(tries)) in (("between", 1), ("after", 2)):
                        await changes()
                    return r

                def snaps(*x, copies=copies, when=when, code=code, snapshot=snapshot, changes=changes, **k):
                    copies.append(1)
                    if len(copies) == 2 and when == "copying":
                        run(changes())  # (another thread than the loop's: its own)
                        return snapshot(*x, **k)
                    raise m.filesafe.Failed(code, "made up")
                p.apply_graphics, m._snapshot = tries_it, snaps
                try:
                    more = run(p._write_queued(a, GOAL))
                finally:
                    m._snapshot = snapshot
                last = m._get_last(a)
                eq([len(copies), tries], [1 if when == "between" else 2, {"between": [code], "copying": [code, "superseded"], "after": [code, code]}[when]], what)
                eq([own.read_bytes(), m._stamps(a), last.get("gfx_waits"), last.get("gfx_pending"), bool(last.get("gfx_req")), last.get("gfx_req") == old],
                   [was, [], None, GOAL if new else None, new, False], what)
                eq([told, m._op_get(a).get("graphics")], [[], None], what)
                if new:
                    eq(bool(more), True, f"{what}: the new one is still to be written")
                    p.apply_graphics = tried
                    run(p._write_queued(a, GOAL))
                    eq([told, own.read_bytes() != was, m._get_last(a).get("gfx_pending")], [["gfx_applied"], True, None], what)


@test
def one_asked_for_meanwhile_is_written_whatever_stopped_the_other():
    """The old request ends with nothing known (whose it is, or what's right now), or with its shortcut changed meanwhile, and the player had asked again: the new one is written then, not left for some later close. And what somebody else noted as
    left to do isn't taken back with the first refusal."""
    for r in ({"code": "context_unknown"}, {"code": "x", "unsettled": True}, {"code": "outside", "rolled_back": True}):
        for new in (True, False):
            a, _, _, _ = two_known()
            own, p, n = HOME / f"Juegos/one{a}/settings.ini", m.Plugin(), []

            async def notice(*x):
                pass
            p._notice = notice
            m._set_last(a, goal=GOAL)
            run(p.queue_graphics(a, GOAL))
            was, tried, changed = own.read_bytes(), p.apply_graphics, m._changed_since

            async def once(*x, r=r, n=n, tried=tried, p=p, a=a, new=new, **k):
                n.append(1)
                if len(n) > 1:
                    m._changed_since = changed
                    return await tried(*x, **k)
                if new:
                    eq(await p.queue_graphics(a, GOAL), True)
                if r["code"] == "outside":
                    m._changed_since = lambda *x: {"ok": False}
                return {"ok": False, **r}
            p.apply_graphics = once
            try:
                run(p._apply_queued(a, GOAL))
            finally:
                m._changed_since = changed
            last = m._get_last(a)
            eq([len(n), own.read_bytes() != was, last.get("gfx_pending"), bool(last.get("gfx_waits"))], [2, True, None, False] if new else [1, False, GOAL, True], f"{r}, {new}")
    a, _, _, _ = two_known()
    p, real = m.Plugin(), m._snapshot
    m._set_last(a, goal=GOAL)
    run(p.queue_graphics(a, GOAL))
    tried = p.apply_graphics

    async def noted(*x, **k):
        r = await tried(*x, **k)
        eq(r.get("code"), "file_changed")
        m._set_last(a, **m.NO_QUEUE)
        m._op_set(a, "graphics", "queue_failed")
        return r

    def snaps(*x, **k):
        raise m.filesafe.Failed("file_changed", "made up")
    p.apply_graphics, m._snapshot = noted, snaps
    try:
        run(p._write_queued(a, GOAL))
    finally:
        m._snapshot = real
    eq(m._op_get(a).get("graphics"), "queue_failed")


@test
def one_left_halfway_is_never_tried_again():
    """A write that failed with some file holding the new contents: once, told, and its copy kept."""
    a, _, _, _ = two_known()
    own, p, told, n, real = HOME / f"Juegos/one{a}/settings.ini", m.Plugin(), [], [], m.filesafe.commit

    async def notice(appid, x):
        told.append(x["kind"])
    p._notice = notice
    m._set_last(a, goal=GOAL)
    run(p.queue_graphics(a, GOAL))
    was = own.read_text()

    def half(targets, *x, **k):
        n.append(1)
        own.write_bytes(targets[next(iter(targets))])
        raise m.filesafe.Failed("partial", "made up", rolled_back=False)
    m.filesafe.commit = half
    try:
        run(p._write_queued(a, GOAL))
    finally:
        m.filesafe.commit = real
    eq([len(n), told, m._op_get(a).get("graphics"), m._get_last(a).get("gfx_pending")], [1, ["gfx_failed"], "partial", None])
    eq([(x / "0.bak").read_text() for x in (m.BACKUP_DIR / str(a)).glob("2*")], [was], "the way back")


@test
def unreals_with_its_file_elsewhere():
    """Its proposals go by the settings that its file has: with the prefix led elsewhere, for a moment they're the same ones, and for good there's none, instead of some with a section that isn't the game's."""
    n = next(IDS)
    shortcuts([(n, f"Ue{n}", put(HOME / f"Juegos/Ue{n}/Ue{n}.exe", b"MZ"))])
    pfx, at = m.STEAM / f"steamapps/compatdata/{n}/pfx", "AppData/Local/Made/Saved/Config/Windows/GameUserSettings.ini"
    groups = "".join(f"sg.{x}Quality=3\n" for x in ("ViewDistance", "Shadow", "Texture", "Effects", "PostProcess"))
    for x in ("one", "two"):
        put(HOME / f"prefixes/{x}{n}/drive_c/users/steamuser/{at}", f"[ScalabilityGroups]\nsg.ResolutionQuality=100\n{groups}\n[/Script/{'Made.Made' if x == 'one' else 'Other.Other'}UserSettings]\nResolutionSizeX=1920\nResolutionSizeY=1080\nFullscreenMode={0 if x == 'one' else 1}\nbUseVSync=True\n")
    pfx.parent.mkdir(parents=True, exist_ok=True)

    def leads(x):
        pfx.unlink(missing_ok=True)
        pfx.symlink_to(HOME / f"prefixes/{x}{n}", target_is_directory=True)
    leads("one")
    sec = "/Script/Made.MadeUserSettings"
    m._save_discovered(n, {"file": f"{{user}}/{at}", "format": "ini", "engine": "Unreal Engine", "keys": ["ScalabilityGroups/sg.ShadowQuality", *(f"{sec}/{k}" for k in ("ResolutionSizeX", "ResolutionSizeY", "FullscreenMode", "bUseVSync"))], "path": str(pfx)}, "made up")
    look(n)
    offers = lambda: {g: sorted((x["key"], str(x["value"])) for x in q.get("files") or []) for g, q in m._load_profile(n)["presets"].items()}  # noqa: E731
    was = offers()
    assert was[GOAL] and all(sec in k or k.startswith("ScalabilityGroups/") for k, _ in was[GOAL]), was[GOAL]
    for reader in ("_truly_unreal", "_read_values"):
        with led_as(reader, leads) as seen:
            eq([offers(), seen], [was, [1]], reader)
        with led_as(reader, leads, True):
            eq([v for v in offers().values() if v], [], f"{reader}, for good")
    # only who tells whether it's Unreal's can't read it: it isn't taken for a game of any other engine
    real = m._own_text
    m._own_text = lambda *x, **k: (_ for _ in ()).throw(m._NotItsOwn("made up")) if sys._getframe(1).f_code.co_name == "_truly_unreal" else real(*x, **k)
    try:
        eq([v for v in offers().values() if v], [], "whose engine isn't known")
    finally:
        m._own_text = real
    eq(offers(), was)


@test
def an_optimize_half_done_isnt_told_as_the_players():
    """There was no copy as it was looked for, and as it's read an Optimize has written the file, and its copy isn't confirmed yet: what's told is what's in the copy."""
    a, _, f, mine = two_known()
    real, n = m._read_raw, []

    def reads(path, *more):
        if not n and more:
            n.append(1)
            with Busy():
                eq(run(m.Plugin().apply_graphics(a, "bateria"))["ok"], True)
            d = m.BACKUP_DIR / str(a) / m._stamps(a)[0]
            (d / "manifest.json").rename(d / m.filesafe.PENDING)
        return real(path, *more)
    m._read_raw = reads
    try:
        got = m._baseline(a, m._load_discovered(a))
    finally:
        m._read_raw = real
    eq([n, got, f.exists()], [[1], mine, False])


@test
def reached_by_a_link_that_stays():
    """The control: the link leads where it did, whatever's looked at meanwhile, and they're kept at the first read."""
    a, leads, f, mine = reached_by_a_link()
    for at in (AsRead(lambda: leads("one"), before=True), AsRead(lambda: leads("one")), AsOpened(lambda: leads("one"), lambda: leads("one"))):
        with at:
            m._load_profile(a)
        eq([bool(at.done), json.loads(f.read_text())["values"]], [True, mine])
        f.unlink()


@test
def optimized_just_before_its_read():
    """It had no copy as it was looked for, and an Optimize is done, or half done, before the file itself is read: what it wrote isn't taken for the player's."""
    for half in (False, True):
        a, _, f, mine = two_known()
        real, n = m._first_copy, []

        def looks(appid, path):
            out = real(appid, path)
            n.append(out)
            if len(n) == 1:
                eq(out, (None, True))
                with Busy():  # (nor does it keep them itself)
                    eq(run(m.Plugin().apply_graphics(a, "bateria"))["ok"], True)
                if half:
                    d = m.BACKUP_DIR / str(a) / m._stamps(a)[0]
                    (d / "manifest.json").rename(d / m.filesafe.PENDING)
            return out
        m._first_copy = looks
        try:
            m._load_profile(a)
        finally:
            m._first_copy = real
        eq([m._baseline(a, m._load_discovered(a)), f.exists()], [mine, not half], f"half done: {half}")
        assert not half or real(a, m._expand(m._load_discovered(a)["file"], a))[1] is False


def free(lock) -> bool:
    """Whether another thread could take it now"""
    out = []

    def tries():
        out.append(lock.acquire(blocking=False))
        out[0] and lock.release()
    x = threading.Thread(target=tries)
    x.start()
    x.join()
    return out[0]


class Busy:
    """_INSTALLS_LOCK, that somebody else has whenever it's asked for without waiting"""

    def __enter__(self):
        self.real = real = m._INSTALLS_LOCK

        class Lock:
            def acquire(self, blocking=True, timeout=-1):
                return real.acquire(blocking, timeout) if blocking else False

            def release(self):
                real.release()

            def __enter__(self):
                return real.__enter__()

            def __exit__(self, *x):
                return real.__exit__(*x)
        m._INSTALLS_LOCK = Lock()

    def __exit__(self, *x):
        m._INSTALLS_LOCK = self.real


@test
def not_kept_before_its_first_optimize():
    """They couldn't be kept, for the lock was busy, and then the game is optimized twice. The next one that reads them takes them from its first copy: neither what was written since nor the other game's, that has its own copies. And
    what it's offered is still bound by them: the player had shadows at Medium and vsync off, and no priority goes over that."""
    a = next(IDS)
    names = {"A": f"one{a}", "B": f"two{a}"}
    point, ini = two_programs(a, *names.values())
    chosen = ini[names["A"]].read_text().replace("ShadowQuality=High", "ShadowQuality=Medium").replace("VSync=true", "VSync=false")
    ini[names["A"]].write_text(chosen)
    ini[names["B"]].write_text(ini[names["B"]].read_text().replace("High", "Low"))
    f, p = m.DISCOVERED_DIR / f"{a}.baseline.json", m.Plugin()

    def offered():
        return {g: {x["key"]: x["value"] for x in q.get("files") or []} for g, q in m._load_profile(a)["presets"].items()}
    point(names["B"])  # (the other one has been optimized too, and has its copies)
    look(a)
    eq(run(p.apply_graphics(a, "bateria"))["ok"], True)
    point(names["A"])
    look(a)
    mine, was = json.loads(f.read_text())["values"], offered()
    f.unlink()
    with Busy():
        eq([m._load_profile(a) is None, f.exists()], [False, False])
        eq([run(p.apply_graphics(a, g))["ok"] for g in ("bateria", GOAL)], [True, True])
        eq(f.exists(), False, "nor meanwhile")
    now = ini[names["A"]].read_text()
    assert now != chosen and len(m._stamps(a)) == 2, "it's been optimized, and there's a copy of each time"
    eq(offered(), was, "the same as before it was optimized")
    eq(json.loads(f.read_text())["values"], mine, "the player's, not what was written since")
    order = ["Low", "Medium", "High"]
    for g, x in offered().items():
        got = x.get("Video/ShadowQuality", "Medium")
        assert order.index(got) <= order.index("Medium"), (g, got)
        assert str(x.get("Video/VSync", "false")).lower() == "false", (g, x)
    # and the same with B there and back in between
    f.unlink()
    for x in "BA":
        point(names[x])
        look(a)
    eq([json.loads(f.read_text())["values"], offered()], [mine, was])


@test
def a_steam_games_are_kept_as_ever():
    a, _ = steam("Made up", {"dl.x86_64": ELF, "settings.ini": INI})
    f = m.DISCOVERED_DIR / f"{a}.baseline.json"
    look(a)
    was = f.read_text()
    f.unlink()
    with AsRead(lambda: shortcuts([])):
        m._load_profile(a)
    eq(f.read_text(), was, "whatever Steam writes of its shortcuts")


@test
def nobody_waits_for_nobody():
    """(The last one: if they did, the locks would stay taken.) Nothing's locked as the file's read. Read by who has _LAST_LOCK (_commit does), while a change of hands has _INSTALLS_LOCK and waits for that one: neither waits for the other. They aren't kept then, and the next one does."""
    a, _, f, mine = two_known()
    seen = []
    with AsRead(lambda: seen.append([free(x) for x in (m._INSTALLS_LOCK, m._PROFILES_LOCK, m._TUNE_LOCK, m._LAST_LOCK, m._HISTORY_LOCK)])):
        m._load_profile(a)
    eq([seen, f.exists()], [[[True] * 5], True])
    f.unlink()
    has, done = threading.Event(), []

    def hands():
        with m._INSTALLS_LOCK:
            has.set()
            with m._LAST_LOCK:
                done.append("hands")

    def reads():
        with m._LAST_LOCK:
            one.start()
            assert has.wait(10)
            done.append(m._baseline(a, m._load_discovered(a)))
    one, two = threading.Thread(target=hands, daemon=True), threading.Thread(target=reads, daemon=True)
    two.start()
    for x in (two, one):
        x.join(10)
        assert not x.is_alive(), "each waits for the other"
    eq([done, f.exists()], [[mine, "hands"], False], "what they are is told all the same")
    m._load_profile(a)
    eq(json.loads(f.read_text())["values"], mine)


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
