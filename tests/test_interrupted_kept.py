"""A write of the graphics that's cut short and can't be undone leaves the game as "incomplete" till it's known that its files are right: as the plugin
starts too, and also if another priority is written that doesn't touch them. Made-up games and files. Run: python3 tests/test_interrupted_kept.py"""
import asyncio
import contextlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from advisor import filesafe  # noqa: E402
from test_tune_hands import Two  # noqa: E402

m, GOAL, OTHER = B.m, B.GOAL, "calidad"
REPLACE, UNLINK = filesafe.IO.replace, filesafe.IO.unlink
TESTS, HALF = [], {"graphics": "interrupted"}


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


@contextlib.contextmanager
def disk(cut_after=None, stuck=()):
    """cut_after: the plugin stops right after that file's replaced. stuck: those that can't be written"""
    def replace(src, dst):
        if Path(dst) in stuck:
            raise OSError(5, "it can't be written")
        out = REPLACE(src, dst)
        if cut_after and Path(dst) == cut_after:
            raise Cut
        return out
    filesafe.IO.replace = replace
    try:
        yield
    finally:
        filesafe.IO.replace = REPLACE


SHADOWS, TEXTURES = "Video/ShadowQuality", "Video/TextureQuality"
WAS_A, WAS_B = "[Video]\nShadowQuality=0\nReflectionQuality=0\n", "[Video]\nShadowQuality=0\nTextureQuality=0\n"


class Game:
    """Two files. This priority (GOAL) only has settings of the first one; the other has both of the second one's too"""

    def __init__(self):
        with ThreadPoolExecutor(1) as apart:  # (it runs a loop of its own)
            self.id = apart.submit(B.game, WAS_A).result()
        self.a, self.b = B.file_of(self.id), B.file_of(self.id).with_name("b.ini")
        self.b.write_text(WAS_B)
        self.files(GOAL, {"a.ini": {SHADOWS: "2"}})
        self.files(OTHER, {"a.ini": {SHADOWS: "3"}, "b.ini": {SHADOWS: "3", TEXTURES: "3"}})

    def files(self, preset, what):
        f = m.PROFILES_DIR / f"{self.id}.json"
        d = json.loads(f.read_text())
        d["presets"].setdefault(preset, {"tdp_w": 15})["files"] = [
            {"file": "{user}/Docs/" + name, "format": "ini", "key": k, "value": v, "label": k} for name, x in what.items() for k, v in x.items()]
        f.write_text(json.dumps(d))

    async def press(self, preset) -> dict:
        p = m.Plugin()
        await p.set_game_goal(self.id, preset)
        return await p.apply_graphics(self.id, preset)

    async def cut_short(self, preset=OTHER):
        """The plugin stops with both files written, and nothing recorded"""
        with disk(cut_after=self.b), contextlib.suppress(Cut):
            await self.press(preset)
        eq([m._journal(self.id).exists(), "ShadowQuality=0" in self.b.read_text(), self.mark()], [True, False, {}], "cut short")

    async def halfway(self, preset=OTHER):
        """And as it starts again, the second one can't be put back"""
        await self.cut_short(preset)
        with disk(stuck=[self.b]):
            await started()
        eq([self.a.read_text() == self.before, self.b.read_text() == WAS_B, self.mark()], [True, False, HALF], "left halfway")

    before = WAS_A

    def mark(self) -> dict:
        return m._op_get(self.id)

    def texts(self) -> list:
        return [self.a.read_text(), self.b.read_text()]

    def copies(self) -> list:
        return m._stamps(self.id)


async def started() -> list:
    """What the plugin does as it starts with what was left. The one before isn't there any more"""
    with for_now(filesafe, "busy", lambda journal: False):
        return await m.Plugin()._recover_pending({})


def run(coro):
    return asyncio.run(coro)


@test
def noted_as_the_plugin_starts():
    """It can't be undone as it starts: it's noted then, for nothing will find it later. It's still there after starting again, and it's what the panel's told"""
    async def go():
        g = Game()
        await g.halfway()
        eq([m._journal(g.id).exists(), list(m._op_half(g.id)), m._op_half(g.id)[str(g.b)]["copy"]], [False, [str(g.b)], g.copies()[0]])
        for _ in range(2):
            eq([await started(), g.mark()], [[], HALF])
        eq((await asyncio.to_thread(m._game_eval, g.id, None, False))["state"]["code"], "incomplete")
    run(go())


@test
def nothing_noted_if_its_undone():
    """Put back whole, as the plugin starts or as they press: nothing's told. Nor if its folder isn't there for now (a card), nor once it's back and it's undone"""
    async def go():
        g = Game()
        await g.cut_short()
        r = await started()
        eq([r[0][1]["rolled_back"], g.texts(), g.mark(), m._op_file(g.id).exists()], [True, [WAS_A, WAS_B], {}, False], "as it starts")
        g = Game()
        await g.cut_short()
        eq([(await g.press(GOAL))["ok"], g.b.read_text(), g.mark(), m._op_file(g.id).exists()], [True, WAS_B, {}, False], "as they press")
        g = Game()
        await g.cut_short()
        folder, away = g.a.parent, g.a.parent.with_name("away")
        folder.rename(away)
        r = await started()
        eq([r[0][1]["waiting"], g.mark()], [True, {}], "waiting")
        away.rename(folder)
        await started()
        eq([g.texts(), g.mark(), m._op_file(g.id).exists()], [[WAS_A, WAS_B], {}, False], "and back")
        # changed since, by the game or by them: it isn't what was being written, and there's nothing to undo
        g = Game()
        await g.cut_short()
        g.b.write_text(WAS_B.replace("=0", "=1"))
        await started()
        eq([g.a.read_text(), g.mark()], [WAS_A, {}], "changed since")
    run(go())


@test
def another_priority_doesnt_settle_it():
    """This one's written, and it's right; the other file hasn't been touched, or not all that was being written in it. It's told as it was, whatever else fails meanwhile. The one that was cut short, whole at last, does settle it; and so
    does another with all of that file's"""
    async def go():
        for what, mine, settled in (
                ("not its file", {"a.ini": {SHADOWS: "2"}}, False),
                ("only one of its settings", {"a.ini": {SHADOWS: "2"}, "b.ini": {SHADOWS: "2"}}, False),
                ("all of them", {"a.ini": {SHADOWS: "2"}, "b.ini": {SHADOWS: "2", TEXTURES: "1"}}, True)):
            for again in (False, True):
                g = Game()
                g.files(GOAL, mine)
                await g.halfway()
                if again:
                    await started()
                eq([(await g.press(GOAL))["ok"], "ShadowQuality=2" in g.a.read_text(), g.mark()], [True, True, {} if settled else HALF], what)
                m._op_set(g.id, "graphics", "queue_failed")
                m._op_set(g.id, "power", "rejected")
                eq([(await g.press(GOAL))["ok"], g.mark()], [True, {"power": "rejected", **({} if settled else HALF)}], (what, "after another failure"))
                m._op_set(g.id, "power")
                eq([(await g.press(OTHER))["ok"], g.b.read_text().count("=3"), g.mark(), m._op_file(g.id).exists()], [True, 2, {}, False], (what, "the same one, whole"))
        # with one that the game sets by itself: it's not SweetSpot's to write any more
        g = Game()
        await g.halfway()
        m._set_last(g.id, game_sets=["{user}/Docs/b.ini::" + TEXTURES])
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, {}], "the game's own")
    run(go())


@test
def restoring_settles_it():
    """"Restore my settings" right after: both files are back, in one step. After another priority was written: its copy has nothing of that file, or has it as it was left, and it's still told; the next one's from before"""
    async def go():
        g = Game()
        await g.halfway()
        eq([(await m.Plugin().restore_last(g.id))["ok"], g.texts(), g.mark(), m._op_file(g.id).exists()], [True, [WAS_A, WAS_B], {}, False], "at once")
        for what, mine in (("not in its copy", {"a.ini": {SHADOWS: "2"}}), ("as it was left", {"a.ini": {SHADOWS: "2"}, "b.ini": {SHADOWS: "2"}})):
            g = Game()
            g.files(GOAL, mine)
            await g.halfway()
            left = g.b.read_text()
            eq([(await g.press(GOAL))["ok"], len(g.copies()), g.mark()], [True, 2, HALF], what)
            eq([(await m.Plugin().restore_last(g.id))["ok"], g.texts(), g.mark()], [True, [WAS_A, left], HALF], what)
            await started()
            eq([(await m.Plugin().restore_last(g.id))["ok"], g.texts(), g.mark()], [True, [WAS_A, WAS_B], {}], (what, "the one from before"))
    run(go())


@test
def restoring_cut_short():
    """It's a restore that's cut short and can't be undone: writing a priority says nothing of it, for it isn't known what was being written. Restored again, it's settled"""
    async def go():
        g = Game()
        eq((await g.press(OTHER))["ok"], True)
        with disk(cut_after=g.b), contextlib.suppress(Cut):
            await m.Plugin().restore_last(g.id)
        with disk(stuck=[g.b]):
            await started()
        eq([g.a.read_text().count("=3"), g.b.read_text(), g.mark(), m._op_half(g.id)[str(g.b)]["keys"]], [1, WAS_B, HALF, None])
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, HALF])
        eq([(await m.Plugin().restore_backup(g.id, g.copies()[0]))["ok"], g.texts(), g.mark()], [True, [WAS_A, WAS_B], {}])
    run(go())


@test
def the_copy_from_before_isnt_thrown_away():
    """However many are made after it. Once it's settled, it goes as any other"""
    async def go():
        g = Game()
        g.before = WAS_A.replace("ShadowQuality=0", "ShadowQuality=2")
        eq((await g.press(GOAL))["ok"], True)  # (the oldest one is always kept, and it hasn't that file)
        await g.halfway()
        mine = g.copies()[1]
        for n in range(m.KEEP_BACKUPS + 2):
            g.files(GOAL, {"a.ini": {SHADOWS: str(n % 3)}})
            eq((await g.press(GOAL))["ok"], True)
        eq([mine in g.copies(), g.mark(), len(g.copies())], [True, HALF, m.KEEP_BACKUPS + 2])
        left = g.b.read_text()
        eq([(await m.Plugin().restore_backup(g.id, g.copies()[0]))["ok"], g.b.read_text() == left, g.mark()], [True, True, HALF], "the oldest one's from before, but it hasn't that file")
        eq([(await m.Plugin().restore_backup(g.id, mine))["ok"], g.b.read_text(), g.mark()], [True, WAS_B, {}])
        eq((await g.press(GOAL))["ok"], True)
        eq([mine in g.copies(), len(g.copies())], [False, m.KEEP_BACKUPS + 1])
    run(go())


@test
def twice_on_the_same_file():
    """Two priorities, one after the other, both left halfway there: only what settles both does. The copy that counts is the first one's"""
    async def go():
        g = Game()
        g.files(GOAL, {"a.ini": {SHADOWS: "2"}, "b.ini": {SHADOWS: "2"}})
        await g.halfway()
        first = g.copies()[0]
        with disk(cut_after=g.b), contextlib.suppress(Cut):
            await g.press(GOAL)
        with disk(stuck=[g.b]):
            await started()
        x = m._op_half(g.id)[str(g.b)]
        eq([x["copy"], [k.rpartition("::")[2] for k in x["keys"]], len(g.copies())], [first, [SHADOWS, TEXTURES], 2])
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF])
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, {}])
    run(go())


@test
def each_game_its_own():
    """Two of them left halfway, and one that's right: as the plugin starts each is told of its own, and settling one says nothing of the other"""
    async def go():
        one, two, fine = Game(), Game(), Game()
        for g in (one, two, fine):
            await g.cut_short()
        with disk(stuck=[one.b, two.b]):
            await started()
        eq([g.mark() for g in (one, two, fine)], [HALF, HALF, {}])
        eq([list(m._op_half(g.id)) for g in (one, two)], [[str(one.b)], [str(two.b)]])
        was = m._op_file(two.id).read_bytes()
        eq([(await one.press(OTHER))["ok"], (await fine.press(GOAL))["ok"]], [True, True])
        eq([one.mark(), m._op_file(two.id).read_bytes() == was, fine.mark()], [{}, True, {}], "one's whole")
        eq([(await m.Plugin().restore_last(two.id))["ok"], two.mark(), one.b.read_text().count("=3")], [True, {}, 2], "and the other's put back")
    run(go())


@test
def as_they_press_and_nobody_knows_which():
    """Found out as they press, and not as it starts: it's the same. A journal that can't be read says neither which files nor what of: no priority settles it, and restoring does"""
    async def go():
        g = Game()
        await g.cut_short()
        with disk(stuck=[g.b]):
            r = await g.press(GOAL)
        eq([r["ok"], r["code"], g.mark()], [False, "interrupted", HALF])
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF])
        g = Game()
        eq((await g.press(GOAL))["ok"], True)
        m._journal(g.id).write_text("{not whole")
        await started()
        eq([g.mark(), list(m._op_half(g.id))], [HALF, [m.HALF_UNKNOWN]])
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, HALF])
        eq([(await m.Plugin().restore_backup(g.id, g.copies()[-1]))["ok"], g.mark()], [True, HALF], "a copy from after it")
        eq([(await m.Plugin().restore_backup(g.id, g.copies()[0]))["ok"], g.mark()], [True, {}], "and from before")
    run(go())


@test
def theres_always_a_way_out():
    """The game's folder is another by then, and the copy's of no use: the same priority written whole settles it all the same, and another doesn't. The copy itself is what's damaged: the same"""
    async def go():
        g = Game()
        await g.halfway()
        f = m._op_file(g.id)
        f.write_text(f.read_text().replace("/compatdata/", "/where it was/"))
        eq([len(m._op_half(g.id)), str(g.b) in m._op_half(g.id)], [1, False])
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF], "moved")
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, {}], "moved")
        g = Game()
        await g.cut_short()
        for x in m._journal(g.id).parent.glob("*/manifest*.json"):
            x.write_text("{")
        await started()
        eq([sorted(m._op_half(g.id)), g.mark()], [sorted([str(g.a), str(g.b)]), HALF], "the copy's damaged")
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF], "the copy's damaged")
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, {}], "the copy's damaged")
    run(go())


@test
def no_room_to_note_it():
    """The very reason why it couldn't be undone: it's noted the next time that there's room, as the plugin starts or as they press, and only then"""
    async def go():
        for how in ("starts", "presses", "restores"):
            g = Game()
            await g.cut_short()

            def write(path, *a, **k):
                if path == m._op_file(g.id):  # noqa: B023
                    raise OSError(28, "no room")
                return real(path, *a, **k)  # noqa: B023
            with for_now(m, "_write_atomic", write) as real, disk(stuck=[g.b]):
                for _ in range(2):
                    await started()
            eq([g.mark(), g.b.read_text() == WAS_B, m._journal(g.id).exists()], [{}, False, False], how)
            if how == "starts":
                await started()
                eq([g.mark(), sorted(m._op_half(g.id))], [HALF, sorted([str(g.a), str(g.b)])], how)
                m._op_file(g.id).unlink()
                await started()
                eq(g.mark(), {}, "it's noted once")
            elif how == "presses":
                eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF], how)
            else:
                eq([(await m.Plugin().restore_last(g.id))["ok"], g.texts(), g.mark()], [True, [WAS_A, WAS_B], {}], how)
    run(go())


@test
def only_its_record_isnt_back():
    """Every file is as it was, and it's a record that can't be put back for now: nothing's told of the graphics"""
    async def go():
        def stop(*_, **__):
            raise Cut

        def taken(*_, **__):
            raise OSError(16, "another process has them")
        g = Game()
        with for_now(filesafe, "done", stop), contextlib.suppress(Cut):
            await g.press(OTHER)
        with for_now(m, "_last_turn", taken):
            r = await started()
        eq([r[0][1]["rolled_back"], len(r[0][1]["result"]["failed"]) > 0, g.texts(), g.mark()], [False, True, [WAS_A, WAS_B], {}])
    run(go())


@test
def its_folder_never_came_back():
    """It has waited for the card for as long as it's waited for, and nobody will try again: it's told from then on"""
    async def go():
        g = Game()
        await g.cut_short()
        folder, away = g.a.parent, g.a.parent.with_name("away")
        folder.rename(away)
        await started()
        eq(g.mark(), {}, "waiting")
        (w,) = m._journal(g.id).parent.glob("journal.waiting-*.json")
        old = time.time() - (filesafe.WAIT_DAYS + 1) * 86400
        os.utime(w, (old, old))
        await started()
        eq([g.mark(), sorted(m._op_half(g.id))], [HALF, sorted([str(g.a), str(g.b)])], "given up")
        away.rename(folder)
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF])
        eq([(await m.Plugin().restore_backup(g.id, g.copies()[0]))["ok"], g.texts(), g.mark()], [True, [WAS_A, WAS_B], {}])
    run(go())


@test
def something_else_took_its_place():
    """Another program puts its own file there right as it's written: what's in it isn't SweetSpot's to undo, and nobody tries again. It isn't settled by a priority without that file"""
    async def go():
        g = Game()

        def replace(src, dst):
            REPLACE(src, dst)
            if Path(dst) == g.b:
                other = g.b.with_name("theirs")
                other.write_text("[Video]\nShadowQuality=9\n")
                REPLACE(other, g.b)
        filesafe.IO.replace = replace
        try:
            r = await g.press(OTHER)
        finally:
            filesafe.IO.replace = REPLACE
        eq([r["ok"], r["code"], m._journal(g.id).exists(), g.mark()], [False, "partial", False, {"graphics": "partial"}])
        eq([(await g.press(GOAL))["ok"], g.mark()], [True, HALF])
        eq([(await g.press(OTHER))["ok"], g.mark()], [True, {}])
    run(go())


@test
def a_shortcuts_goes_with_its_game():
    """It opens another game by then: that one's told nothing, and the first one's is there as it's back"""
    t = Two()
    t.to("A")
    t.plays_its_own()
    f = next((m.STEAM / f"steamapps/compatdata/{t.a}").rglob("GameUserSettings.ini"))
    was = f.read_bytes()
    with disk(cut_after=f), contextlib.suppress(Cut):
        run(m.Plugin().set_game_goal(t.a, OTHER))
        run(m.Plugin().apply_graphics(t.a, OTHER))
    eq([m._journal(t.a).exists(), f.read_bytes() == was, m._op_get(t.a)], [True, False, {}])
    with disk(stuck=[f]):
        run(started())
    eq([m._op_get(t.a), list(m._op_half(t.a))], [HALF, [str(f)]], "its own")
    t.to("B")
    eq([m._op_get(t.a), m._op_half(t.a)], [{}, {}], "the other one's")
    t.to("A")
    eq([m._op_get(t.a), list(m._op_half(t.a))], [HALF, [str(f)]], "back")


@test
def an_older_mark_and_a_damaged_one():
    """A mark noted by an earlier version, or for something else, goes as ever. With what's halfway not as it's written, it's as if there was none, and the mark's still read"""
    async def go():
        for half in (None, [], {"x": 1}, {"x": {"copy": 1, "keys": None}}, {"x": {"copy": None, "keys": 3}}, {"x": {"copy": None, "keys": [["y"]]}}):
            g = Game()
            m.APPLIED_DIR.mkdir(parents=True, exist_ok=True)
            m._op_file(g.id).write_text(json.dumps({"graphics": "write_failed", **({} if half is None else {"half": half})}))
            eq([g.mark(), m._op_half(g.id)], [{"graphics": "write_failed"}, {}], half)
            eq([(await g.press(GOAL))["ok"], g.mark(), m._op_file(g.id).exists()], [True, {}, False], half)
    run(go())


if __name__ == "__main__":
    only, bad = sys.argv[1:], 0
    for t in [t for t in TESTS if not only or t.__name__ in only]:
        try:
            t()
            print("ok   ", t.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            at, tb = [], e.__traceback__
            while tb:
                at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", t.__name__, at, type(e).__name__, e)
    n = len([t for t in TESTS if not only or t.__name__ in only])
    print(f"{n - bad}/{n} passed")
    sys.exit(1 if bad else 0)
