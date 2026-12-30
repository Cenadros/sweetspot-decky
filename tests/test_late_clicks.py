"""What the panel asks for with a game's view on screen, once the shortcut opens another one: the same id, and nothing of it's for this one. Every order says whose view it was given on (main.py's Plugin.order), and it's looked at before
anything's done and up to what's written. Made-up programs, simulated calls and files of the run's own.  Usage: python3 tests/test_late_clicks.py"""
import asyncio
import contextvars
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from origin_bench import m, saved  # noqa: E402
from test_origin_real import GOAL, eq, game  # noqa: E402
from test_tune_hands import OTHER, Two, options, other_account  # noqa: E402

TESTS = []
S1 = "ScalabilityGroups/sg.ShadowQuality"



def test(f):
    TESTS.append(f)
    return f


def state(t) -> dict:
    """All that's kept under the id, and the settings file the two share."""
    a = t.a
    f = next((m.STEAM/f"steamapps/compatdata/{a}").rglob("GameUserSettings.ini"))
    last=saved(m._get_last(a) or {})
    return {"file":f.read_text(),"last":{k:v for k,v in last.items() if k not in ("panel","obs","obs_epoch")},"copies":m._stamps(a),"edits": m._load_overrides(a),"captured":m._load_captures(a),"limit waiting":(json.loads(m.PDC_PENDING.read_text()) if m.PDC_PENDING.exists() else {}).get(str(a)),"tune":t.file(),"applied":(m._get_applied(a) or {}).get("at")}


def on_screen(like="the same") -> Two:
    """A's data on the panel, and B by the time the button's pressed, that nobody's looked at yet. like: B's own, "the same" as A's (two games on one engine), of "another priority", or with "other values" for it."""
    t, p = Two(), m.Plugin()

    def as_b():
        if like == "another priority":
            B.run(p.set_game_goal(t.a, "calidad"))
            B.run(p.apply_graphics(t.a, "calidad"))
        if like == "other values":
            B.run(p.set_override(t.a, GOAL, S1, "0"))
            B.run(p.apply_graphics(t.a, GOAL))
    t.to("B")
    t.plays_its_own(True)
    as_b()
    t.to("A")
    t.plays_its_own()
    B.run(p.apply_graphics(t.a, GOAL))
    t.view, t.copy_ = B.run(p.get_game(t.a)), m._stamps(t.a)[-1]
    t.asked = {"goal": GOAL, "target": m._game_fps(t.a, GOAL)}
    t.to("B")
    t.plays_its_own()
    as_b()
    t.its = state(t)
    t.to("A")
    t.opens("B")
    return t


def ordered(name, *args, whose=None):
    """What the panel sends for a button of A's view."""
    return lambda p, t: p.order(t.a, t.view["whose"] if whose is None else whose(t), name, [x(t) if callable(x) else x for x in args])


def pressed(t, *orders) -> tuple:
    """→ (what each answered, what's another in B's)"""
    out = [B.run(f(m.Plugin(), t)) for f in orders]
    now = state(t)
    return out, sorted(k for k in now if now[k] != t.its[k])


SEEN, ASKED = (lambda t: t.view["proposals"].get(GOAL)), (lambda t: t.asked)
ALL = {  # every order there is, with something that would show in B's
    "view_stands": [], "set_game_goal": ["bateria"], "set_fps_target": [40], "set_fps_cap": [45, ASKED], "set_override": [GOAL, S1, "1"], "clear_overrides": [GOAL], "clear_capture": [GOAL], "set_tdp_pending": [None, 11, None, ASKED],
    "asked_stands": [ASKED, None], "tdp_pending_done": [lambda t: {"key": "x", "watts": 9}], "panel_intent": [{"watts": 9, "fps": None}], "panel_left": [{"watts": 9, "fps": None}], "record_apply": [{"power": {"ok": False, "reason": "x"}}],
    "dismiss_live": [], "save_launch_original": ["-a"], "launch_original": [], "drop_launch_original": ["x"], "learn_cancel": [], "capture_preset": [GOAL], "learn_start": [], "learn_finish": [], "set_native_tdp": [9, ASKED], "discard_research": [],
    "trial_prepare": [None, True, None], "trial_set_limit": [9], "trial_cancel": [], "trial_retry": [], "trial_keep": [], "apply_graphics": [GOAL, SEEN, ASKED], "graphics_as_asked": [GOAL, SEEN, ASKED], "restore_last": [], "restore_backup": [lambda t: t.copy_],
    "queue_graphics": [GOAL, SEEN, ASKED], "forget_detection": [], "learn_presets": [], "research_game": ["Made", "x"], "cancel_research": [], "presets_cancel": []}
NO = {"done": False, "why": "changed", "maybe": False}  # (it's been seen that it opens another one)
UNKNOWN = {**NO, "why": "unknown"}


@test
def nothing_pressed_on_the_other_ones_view_gets_here():
    """Each order, one by one, with the two as alike as they can be: refused, with nothing of B's another and nobody told it's done. Whether somebody looked at the change before or it's this very order that finds it."""
    eq(set(ALL), set(m.ORDERS), "a new one has to be told here")
    t = on_screen()
    for looked in (False, True):
        if looked:
            t.look()
            t.its = state(t)
        for name, args in ALL.items():
            eq(pressed(t, ordered(name, *args)), ([NO], []), f"{name}, {looked}")


@test
def what_the_bench_found():
    """The thirteen that got into B's, each on its own."""
    for like, orders in (("the same", [ordered("restore_last")]), ("other values", [ordered("restore_last")]), ("the same", [ordered("apply_graphics", GOAL, SEEN, ASKED)]), ("the same", [ordered("queue_graphics", GOAL, SEEN, ASKED)]),
                         ("another priority", [ordered("set_game_goal", GOAL), ordered("apply_graphics", GOAL, SEEN, ASKED)]), ("another priority", [ordered("set_game_goal", GOAL), ordered("queue_graphics", GOAL, SEEN, ASKED)]),
                         ("the same", [ordered("set_fps_cap", None)]), ("the same", [ordered("set_fps_cap", 45, ASKED)])):
        eq(pressed(on_screen(like), *orders), ([NO] * len(orders), []), like)
    # the queue that B had isn't A's to take back
    t = on_screen()
    t.look()
    m._set_last(t.a, gfx_pending=GOAL, gfx_want="w", gfx_req="r")
    t.its = state(t)
    eq(pressed(t, ordered("queue_graphics", None)), ([NO], []))


@test
def a_copy_with_the_same_stamp():
    """B has one of its own named just as A's: it isn't what the player saw, and neither goes nor is put back. All of both's copies are there, byte for byte."""
    t = on_screen()
    t.look()
    root, other = m.BACKUP_DIR / str(t.a), m._stamps(t.a)[-1]
    (root / other).rename(root / t.copy_)
    kept = {f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}
    t.its = state(t)
    assert t.copy_ in t.its["copies"]
    for name, args in (("restore_backup", [t.copy_]), ("restore_last", [])):
        eq(pressed(t, ordered(name, *args)), ([NO], []), name)
    eq({f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}, kept)
    t.to("A")
    assert t.copy_ in m._stamps(t.a), "and A's own is with A's"


@test
def on_its_own_view_its_done():
    """The same orders on B's own view, and on a Steam game's, that has nothing to say whose it is: as ever, with what each answers."""
    t = on_screen()
    t.look()
    mine = lambda t: t.look()["whose"]  # noqa: E731
    t.its = state(t)
    out, other = pressed(t, ordered("set_override", GOAL, S1, "0", whose=mine), ordered("set_game_goal", "bateria", whose=mine), ordered("restore_last", whose=mine))
    eq([[x["done"] for x in out], out[2]["out"]["ok"], other], [[True] * 3, True, ["applied", "copies", "edits", "file", "last"]])
    a = game()
    p = m.Plugin()
    for whose in ("", None):
        eq(B.run(p.order(a, whose, "set_game_goal", ["bateria"])), {"done": True, "out": True}, repr(whose))
    eq([B.run(p.order(a, "", x, []))["done"] for x in ("get_game", "_restore", "order", "x")], [False] * 4, "and only orders")


@test
def the_launch_options_it_had():
    """The player's own, kept as SweetSpot puts its own in Steam: the first ones, byte for byte and also after a restart, that stay until it's said which copy goes. Having had none isn't having nothing kept, and another game's are its own."""
    a, b = game(), game()
    ask = lambda g, name, *args: B.run(m.Plugin().order(g, "", name, list(args)))  # noqa: E731  (each on a plugin that has just started)
    has = lambda g: B.run(m.Plugin().has_launch_original(g))  # noqa: E731
    NOTHING, YES, NOT = ({"done": True, "out": x} for x in (None, True, False))
    eq([has(a), ask(a, "launch_original"), ask(a, "drop_launch_original", "x")], [False, NOTHING, NOT])
    old = None
    for first in ('FOO="a b"  wrap %command% -novid -ñ', "", "-a\r\n", ""):
        for x in (first, "MADE=1 %command%", ""):
            eq(ask(a, "save_launch_original", x), {"done": True, "out": True}, first)
        eq([has(a), has(b), ask(b, "launch_original")], [True, False, NOTHING], first)
        c = ask(a, "launch_original")["out"]
        eq([c["text"], ask(a, "launch_original")["out"], has(a)], [first, c, True], first)
        eq([ask(a, "drop_launch_original", old), ask(b, "drop_launch_original", c["id"]), has(a)], [NOT, NOT, True], "another copy's, though it says the same, or another game's")
        eq([ask(a, "drop_launch_original", c["id"]), has(a), ask(a, "drop_launch_original", c["id"]), ask(a, "launch_original")], [YES, False, NOT, NOTHING], first)
        old = c["id"]


@test
def the_launch_options_cut_short():
    """If they can't be kept whole there's no copy that says less, or none; and if the copy can't be taken away, it's still there."""
    a, d = game(), m.BACKUP_DIR
    ask = lambda name, *args: B.run(m.Plugin().order(a, "", name, list(args)))  # noqa: E731

    def no(*_x, **_k):
        raise OSError(28, "made up")
    real = m.os.replace
    m.os.replace = no
    try:
        ask("save_launch_original", "-a")
        raise AssertionError("it was said to be kept")
    except OSError:
        pass
    finally:
        m.os.replace = real
    eq([ask("launch_original")["out"], [f.name for f in (d / str(a)).iterdir() if "launch" in f.name]], [None, []])
    ask("save_launch_original", "-a")
    c, unlink = ask("launch_original")["out"], m.Path.unlink
    m.Path.unlink = no
    try:
        ask("drop_launch_original", c["id"])
        raise AssertionError("it was said to be gone")
    except OSError:
        pass
    finally:
        m.Path.unlink = unlink
    eq(ask("launch_original")["out"], c)


@test
def not_known_which_game_it_is():
    """A view that doesn't say whose it was, or a shortcut that isn't known to open the same (its file cut, options nobody knows): nothing's done, and it's said why when there's something to say. Only searching again goes on: it's the
    player's word on which game it is."""
    f, wait = m.STEAM / "userdata/1/config/shortcuts.vdf", m.SHORTCUTS_WAIT
    m.SHORTCUTS_WAIT = 0
    try:
        for name, breaks in {"cut": lambda t: f.write_bytes(f.read_bytes()[:40]), "other options": lambda t: options(t, "-something new")}.items():
            t = on_screen()
            t.look()
            t.view = t.look()
            breaks(t)
            t.its = state(t)
            for order in ("set_game_goal", "apply_graphics", "restore_last", "queue_graphics", "trial_prepare"):
                (out,), other = pressed(t, ordered(order, *ALL[order]))
                eq([out, other], [UNKNOWN, []], f"{name}: {order}")
            for order in ("set_game_goal", "restore_last", "forget_detection"):
                eq(pressed(t, ordered(order, *ALL[order], whose=lambda t: "")), ([UNKNOWN], []), f"{name}: {order}, with nobody's view")
            if name == "other options":
                eq(pressed(t, ordered("forget_detection"))[0][0]["done"], True)
    finally:
        m.SHORTCUTS_WAIT = wait


@test
def changed_while_its_on_its_way():
    """The shortcut changes hands between the look and what the order does: at each of its waits, wherever main.py lets something else run. Held orders make the change wait; the others stop. Never a word of it in B's."""
    for name in ("trial_prepare", "trial_keep", "set_native_tdp", "discard_research", "capture_preset", "learn_start", "queue_graphics", "learn_presets", "learn_finish", "research_game", "trial_set_limit", "trial_cancel", "trial_retry", "apply_graphics", "restore_last", "restore_backup"):
        t = on_screen()
        t.opens("A")
        t.look()
        p, real, did = m.Plugin(), asyncio.to_thread, []
        if name == "learn_finish":
            B.run(p.order(t.a, t.view["whose"], "learn_start", []))

        async def to_thread(fn, *x, **k):
            if not did:
                did.append(1)
                t.opens("B")
                asking = asyncio.get_running_loop().create_task(p.get_game(t.a), context=contextvars.Context())  # (the panel looks: it's what changes hands)
                for _ in range(20):
                    await asyncio.sleep(0)
                did.append(asking)
            return await real(fn, *x, **k)

        async def all_of_it():
            asyncio.to_thread = to_thread
            try:
                out = await ordered(name, *ALL[name])(p, t)
                if len(did) > 1:
                    await asyncio.wait_for(did[1], 30)
                return out
            finally:
                asyncio.to_thread = real
        out = B.run(all_of_it())
        assert did, f"{name}: it has to wait for something"
        if name in ("learn_presets", "queue_graphics", "research_game"):
            eq(out, NO, f"{name}: it stopped by itself, and it's told as that")
        t.look()
        eq([k for k, v in state(t).items() if v != t.its[k]], [], f"{name}: B's, {out}")
        t.to("A")
        assert t.copy_ in m._stamps(t.a) or name == "restore_last", f"{name}: A's copy"


@test
def changed_while_it_waits_its_turn():
    """Another operation of the game's files is under way as it's pressed, still A's, and the shortcut is changed before its turn comes: it's looked at again then."""
    for name in ("trial_prepare", "capture_preset", "set_native_tdp", "discard_research", "learn_start", "apply_graphics", "restore_last", "restore_backup"):
        t = on_screen()
        t.opens("A")
        t.look()
        p = m.Plugin()

        async def all_of_it():
            async with p.__dict__.setdefault("_file_locks", {}).setdefault(t.a, asyncio.Lock()):
                asked = asyncio.get_running_loop().create_task(ordered(name, *ALL[name])(p, t))
                for _ in range(20):
                    await asyncio.sleep(0)
                assert not asked.done(), f"{name}: it waits"
                t.opens("B")
            return await asyncio.wait_for(asked, 30)
        eq(B.run(all_of_it()), NO, name)
        t.look()
        eq([k for k, v in state(t).items() if v != t.its[k]], [], name)


@test
def what_an_order_leaves_running():
    """"Learn this game" isn't started when it's another's by the time it's known how; and what's started goes on by its own checks, not as an order of whoever pressed."""
    t = on_screen()
    t.opens("A")
    t.look()
    p, plan, run, quiet, ran = m.Plugin(), m._learn_plan, m.Plugin._learn_run, m.QUEUE_QUIET_S, []

    def changed(appid):
        t.opens("B")
        m._change_hands(appid)
        return {"ok": True, "words": ["low"], "path": "/nowhere"}

    async def started(self, *a):
        ran.append(a)
    def there_and_back(appid):
        out = changed(appid)
        t.opens("A")
        m._change_hands(appid)
        return out
    m._learn_plan, m.Plugin._learn_run = there_and_back, started
    try:
        eq([B.run(ordered("learn_presets")(p, t))["out"], ran, p._learn], [{"ok": False, "error": "error"}, [], None], "A's again, and the plan may be B's")
        m._learn_plan = changed
        eq([B.run(ordered("learn_presets")(p, t)), ran, p._learn], [NO, [], None])
    finally:
        m._learn_plan, m.Plugin._learn_run = plan, run
    seen = []

    class Q(m.Plugin):
        async def _apply_queued(self, *a):
            seen.append([x.get() for x in (m._ORDERED, m._MEANT_FOR, m._IN_OPERATION)])

    async def follow():
        for x, v in ((m._ORDERED, t.a), (m._MEANT_FOR, "A"), (m._IN_OPERATION, True)):
            x.set(v)
        q = Q()
        q._following = {}
        await asyncio.get_running_loop().create_task(q._follow_queue(t.a))
    m._set_last(t.a, gfx_pending=GOAL)
    m.QUEUE_QUIET_S = 0
    try:
        contextvars.Context().run(B.run, follow())
    finally:
        m.QUEUE_QUIET_S = quiet
    eq(seen, [[None, None, False]])


@test
def when_its_data_cant_be_put_away():
    """The shortcut opens B and there's no room to put A's data away: they're still what's under the id, and A's view says so; but nothing asked for on it is done, for B is what would get it. The panel doesn't write in Steam either (view_stands)."""
    t = on_screen()
    t.opens("A")
    t.look()
    view, real = t.view["whose"], m._change_hands
    t.opens("B")

    def full(*x):
        raise OSError("no room, made up")
    m._change_hands = full
    try:
        t.its = state(t)
        for name, args in ALL.items():
            eq(pressed(t, ordered(name, *args)), ([NO], []), name)
        eq(m._whose(t.a), view)
    finally:
        m._change_hands = real


@test
def each_kind_is_what_it_says():
    """A "held" one is done with its shortcut's lock taken, whatever it waits for, and an "own" one without it (it takes it itself). A "now" one waits for nothing: it couldn't, for nobody's holding anything. A Steam game's takes no lock and
    waits for none: it goes on as if it had been called."""
    import ast
    tree = ast.parse((Path(__file__).resolve().parent.parent / "main.py").read_text())
    fns = {f.name: f for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "Plugin" for f in c.body if isinstance(f, ast.AsyncFunctionDef)}
    waits = {n for n in m.ORDERS if any(isinstance(x, (ast.Await, ast.AsyncWith, ast.AsyncFor)) for x in ast.walk(fns[n]))}
    eq(sorted(n for n, how in m.ORDERS.items() if how == "now" and n in waits), [])
    t, steam = on_screen(), game()
    t.look()
    mine, seen = t.look()["whose"], []

    async def probe(self, appid, *x):
        seen.append(self.__dict__.setdefault("_file_locks", {}).setdefault(appid, asyncio.Lock()).locked())
    for name, how in m.ORDERS.items():
        real = getattr(m.Plugin, name)
        setattr(m.Plugin, name, probe)
        try:
            seen.clear()
            eq([B.run(m.Plugin().order(t.a, mine, name, []))["done"], seen], [True, [how == "held"]], name)

            async def busy(name=name):
                p = m.Plugin()
                async with p.__dict__.setdefault("_file_locks", {}).setdefault(steam, asyncio.Lock()):
                    return await asyncio.wait_for(p.order(steam, "", name, []), 5)
            eq(B.run(busy())["done"], True, name)
        finally:
            setattr(m.Plugin, name, real)


@test
def searching_again_waits_its_turn():
    """"Search now" on A's view, with options nobody knows, and something of its files under way; by its turn it's B's: B isn't started over, nor its file forgotten."""
    t = on_screen()
    t.opens("A")
    t.look()
    options(t, "-something new")
    view, p = t.look()["whose"], m.Plugin()

    async def all_of_it():
        async with p.__dict__.setdefault("_file_locks", {}).setdefault(t.a, asyncio.Lock()):
            asked = asyncio.get_running_loop().create_task(p.order(t.a, view, "forget_detection", []))
            for _ in range(20):
                await asyncio.sleep(0)
            assert not asked.done()
            t.opens("B")
        return await asyncio.wait_for(asked, 30)
    eq(B.run(all_of_it()), NO)
    t.look()
    eq([k for k, v in state(t).items() if v != t.its[k]], [])


@test
def a_failure_to_queue_isnt_the_others():
    """The profile can't be read just as the shortcut changes hands: that it couldn't be queued isn't noted in B's."""
    t = on_screen()
    t.opens("A")
    t.look()
    real = m._load_profile

    def fails(appid):
        m._load_profile = real
        t.opens("B")
        m.Plugin()._settle_install(appid)
        raise OSError("made up")

    async def ask():
        p = m.Plugin()
        whose = (await p.get_game(t.a))["whose"]
        m._load_profile = fails
        return await p.order(t.a, whose, "queue_graphics", [GOAL, SEEN(t), t.asked])
    try:
        eq(B.run(ask()), NO)
    finally:
        m._load_profile = real
    t.look()
    eq([k for k, v in state(t).items() if v != t.its[k]], [])


@test
def changed_or_not_known():
    """"It opens another game now" is said only of what's been seen: a view whose game gave way to another one. A view nobody knows of, two accounts that disagree, or the player starting over with the same program, aren't that."""
    t = on_screen()
    t.look()
    a, b = t.view["whose"], t.look()["whose"]
    eq([m._why_refused(t.a, x) for x in (a, "0" * 16, "", None)], ["changed", "unknown", "unknown", "unknown"])
    # what it opens is a link that leads nowhere for now (a card taken out): it isn't known what's behind
    away = t.second.with_name("away")
    t.second.rename(away)
    t.second.symlink_to(t.second.with_name("not there.exe"))
    eq([m._unknown_owner(t.a), m._why_refused(t.a, a)], [True, "unknown"])
    t.second.unlink()
    away.rename(t.second)
    eq(m._why_refused(t.a, a), "changed")
    t.to("A")
    eq([m._why_refused(t.a, b), pressed(t, ordered("set_game_goal", "bateria", whose=lambda t: b))[0]], ["changed", [NO]], "B's view, once it's A's again")
    # one that began and stopped halfway may have left something; one that says it was put back, or never began, not
    for (out, maybe), name in ((x, name) for name in ("apply_graphics", "graphics_as_asked")
                               for x in (({"ok": False, "code": "outside", "rolled_back": True}, False), ({"ok": False, "code": "unexpected"}, True))):
        t.to("A")
        real = getattr(m.Plugin, name)

        async def stops(self, appid, *x, out=out):
            t.opens("B")
            self._settle_install(appid)
            return out
        setattr(m.Plugin, name, stops)
        try:
            eq(B.run(m.Plugin().order(t.a, a, name, [GOAL])), {**NO, "maybe": maybe}, name)
        finally:
            setattr(m.Plugin, name, real)
    t.to("A")
    # the same program with other options, that the player started over with, and as it was again: it may well be the same game
    whole = (m.STEAM / "userdata/1/config/shortcuts.vdf").read_bytes()
    options(t, "-something new")
    B.run(m.Plugin().forget_detection(t.a))
    other = t.look()["whose"]
    (m.STEAM / "userdata/1/config/shortcuts.vdf").write_bytes(whole)
    back = t.look()["whose"]
    assert other not in (a, back)
    eq([m._why_refused(t.a, x) for x in (other, b)], ["unknown", "changed"])
    # two accounts that disagreed, and don't any more: nobody knew which one it was
    other_account(t)
    both = t.look()["whose"]
    OTHER.unlink()
    assert t.look()["whose"] != both
    eq(m._why_refused(t.a, both), "unknown")


class Native:
    """SweetSpot's own power limit, with nothing of the console's: `then` is done on the event loop as _native_ok is waited for, the once. What's written to the hardware or asked of Steam is only noted."""

    def __init__(self, a, then=None, backend="helper"):
        self.a, self.then, self.backend, self.wrote, self.n = a, then, backend, [], 0

    def __enter__(self):
        P = m.Plugin
        self.real = {k: P.__dict__[k] for k in ("_native_ok", "_native_write", "_power_off", "_power_backend", "_steam_want")}
        self.p = P()
        self.p._sessions = {self.a: {"power_w": 15}}

        def ok(p):
            self.n += 1
            if self.then and self.n == 1:
                asyncio.run_coroutine_threadsafe(self.then(self.p), self.loop).result(30)
            return True
        P._native_ok, P._power_backend = ok, lambda p: self.backend
        P._native_write = lambda p, w, a: self.wrote.append((a, w)) or True
        P._power_off = lambda p, a: self.wrote.append((a, None))
        P._steam_want = lambda p, a, **k: self.wrote.append((a, k.get("watts")))
        return self

    def __exit__(self, *x):
        for k, v in self.real.items():
            setattr(m.Plugin, k, v)

    def asks(self, whose, *args):
        async def go():
            self.loop = asyncio.get_running_loop()
            return await self.p.order(self.a, whose, "set_native_tdp", list(args))
        return B.run(go())

    def left(self):
        return m._native_get().get(str(self.a)), self.p._sessions[self.a]["power_w"], self.wrote


@test
def a_limit_accepted_for_something_else_by_then():
    """SweetSpot's own limit waits to know whether it can write it, and the player chooses another priority or FPS target meanwhile: it isn't kept, nor written, nor told as done. With the same ones, or the limit taken away, it is."""
    async def goal(p):
        assert await p.set_game_goal(a, "bateria")

    async def fps(p):
        assert await p.set_fps_target(a, 40)

    async def same(p):
        assert await p.set_game_goal(a, GOAL) and await p.set_fps_target(a, 60)
    for backend in ("helper", "steamos-manager"):
        for then, kept in ((goal, False), (fps, False), (same, True), (None, True)):
            a = game()
            B.run(m.Plugin().set_game_goal(a, GOAL))
            B.run(m.Plugin().set_fps_target(a, 60))
            at = f"{backend}, {then and then.__name__}"
            with Native(a, then, backend) as x:
                was, last = m._native_get().get(str(a)), (m._get_last(a) or {}).get("watts_for")
                eq(x.asks("", 9, {"goal": GOAL, "target": 60}), {"done": True, "out": kept}, at)
                eq(x.left(), (9, 9, [(a, 9)]) if kept else (was, 15, []), at)
                kept or eq((m._get_last(a) or {}).get("watts_for"), last, f"{at}: nor what it was accepted for")
        # taken away: it's the player's word, whatever they choose next
        for then in (goal, fps):
            a = game()
            with Native(a, None, backend) as x:
                x.asks("", 9)
                x.then, x.n, x.wrote[:] = then, 0, []
                eq([x.asks("", None), x.left()], [{"done": True, "out": True}, (None, None, [(a, None)])], f"{backend}, {then.__name__}")


@test
def a_limit_taken_away_while_another_waits():
    """The one pressed last is the one that stays: a limit that was still waiting doesn't come back over it."""
    async def away(p):
        assert await p.set_native_tdp(a, None)

    async def another(p):
        assert await p.set_native_tdp(a, 11)
    for then, want in ((away, None), (another, 11)):
        a = game()
        with Native(a, then) as x:
            eq([x.asks("", 9), x.left()], [{"done": True, "out": False}, (want, want, [(a, want)])], then.__name__)
    a = game()
    with Native(a, another) as x:
        eq([x.asks("", None)["out"], x.left()], [False, (11, 11, [(a, 11)])], "nor is the last one taken away by one from before")


@test
def a_limit_for_a_shortcut_that_changes_while_it_waits():
    """It opens B by the time it could be written, or it can't be told what it opens: nothing's kept nor written of either, whether it's a limit or none; and it's said why."""
    f, wait = m.STEAM / "userdata/1/config/shortcuts.vdf", m.SHORTCUTS_WAIT
    m.SHORTCUTS_WAIT = 0
    try:
        for watts in (9, None):
            for name, out in (("B", NO), ("cut", UNKNOWN), (None, None)):
                t = on_screen()
                t.opens("A")
                t.look()

                async def then(p):
                    t.opens("B") if name == "B" else f.write_bytes(f.read_bytes()[:40]) if name else None
                with Native(t.a, then) as x:
                    m.NATIVE_TDP.write_text(json.dumps({**m._native_get(), str(t.a): 13}))
                    eq(x.asks(t.view["whose"], watts), out or {"done": True, "out": True}, f"{name}, {watts}")
                    eq(x.left(), (13, 15, []) if name else (watts, watts, [(t.a, watts)]), f"{name}, {watts}")
                t.opens("A")
    finally:
        m.SHORTCUTS_WAIT = wait


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", type(e).__name__, str(e)[:300])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
