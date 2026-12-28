"""Optimize pressed with the game open: it's written once it's closed, by the plugin's own queue. By then a test's answer may be halfway, or have been given since (docs/design/b06/PENDING.md, "An Optimize that waits").
The queue is the plugin's, driven as it is, with a session that's opened and closed in the bench. What's added is only what it has to look at as it's written, and that an answer that says otherwise takes it away.
A bench: nothing here is in the plugin, nor connected; no game is opened. Made-up games in a folder of the run's own. Usage: python3 tests/test_optimize_queued.py"""
import asyncio
import contextlib
import copy
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import kept, told, whose  # noqa: E402
from test_late_answer import for_now  # noqa: E402
from test_answer_cut import NEW, Cut, as_in, cut_at, put_in_file, read_note, when, wont  # noqa: E402
from test_answer_cut import photo as photo_of  # noqa: E402
from test_silent_accept import HERE_ARE, SILENCES, learned, over as silent, says  # noqa: E402
from test_optimize_halfway import TAKEN, Pressed, halfway, ruled, unwritten  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from advisor import experiment, filesafe  # noqa: E402
from watch_bench import B, GOAL, R, S, T, m  # noqa: E402

TESTS, DO, DAYS = [], ("back", "keep", "mine"), 14


def test(f):
    TESTS.append(f)
    return f


NAMES = itertools.count(1)
_apply, _closed, _moved_on, _offer = m.Plugin.apply_graphics, m.Plugin._wait_closed, m._moved_on, experiment.offer
experiment.offer = lambda _, *a, **k: _offer(f"t{next(NAMES)}", *a, **k)  # (each test has its own name, as it will)


def queued(appid):
    """The bench's, if what's being written of that game is what was queued"""
    p = HERE_ARE.get(int(appid))
    return p if isinstance(p, Queued) and p.at != "today" and m._QUEUED.get() and not p.direct else None


async def apply_graphics(self, appid, preset, seen=None, asked=None):
    p = HERE_ARE.get(int(appid))
    if not isinstance(p, Queued) or not m._QUEUED.get() or p.direct:
        return await _apply(self, appid, preset, seen, asked)
    p.unsure, p.closed, mark = None, False, p.mark()
    r = await _apply(self, appid, preset, seen, asked)
    if r.get("code") == "moved_on" and p.unsure:
        r = {**r, "code": "context_unknown"}  # (what the plugin says of what can't be told yet: it goes on waiting)
    p.said.append("written" if r["ok"] else p.unsure or r.get("code"))
    if r["ok"]:
        p.written(mark)
    return r


async def wait_closed(self, appid):
    """The game's closed for sure, and only then may an answer that's halfway be seen to: it may have to write its file"""
    out = await _closed(self, appid)
    if out and (p := queued(appid)):
        p.unsure, p.closed = p.door(), True
    return out


def moved_on(appid, asked):
    """The plugin asks it before waiting for the close, after, and at the write: whether they've chosen something else since"""
    p = queued(appid)
    return _moved_on(appid, asked) or bool(p and p.closed and (p.unsure or p.at == "both" and p.overtaken()))


m.Plugin.apply_graphics, m.Plugin._wait_closed, m._moved_on = apply_graphics, wait_closed, moved_on


def same(a, b) -> bool:
    """None: it isn't in the file"""
    return a is b if a is None or b is None else m._same_value(a, b)


class Queued(Pressed):
    """at: "today", the plugin's queue, and it's an answer once it's written as #165 has it. "close": as it's written it's looked at as if it was being pressed then (test_optimize_halfway). "both": what can be is seen to as they press; an answer
    given since that says otherwise ends the request before it's begun; and as it's written the rest is looked at again."""
    at, answering, direct, unsure, closed = "both", False, False, None, False

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.said = []

    def again(self):
        q = super().again()
        q.said = []
        return q

    def note_again(self):
        said = self.said
        try:
            return super().note_again()
        finally:
            self.said = said

    def last(self) -> dict:
        return m._get_last(self.a) or {}

    def request(self) -> str | None:
        return self.last().get("gfx_req")

    def mark(self) -> dict:
        return (self.last().get("gfx_for") or {}).get("test") or {}

    # as they press

    def queue(self, saw=None, asked=None):
        """→ None, or why it isn't queued"""
        saw, asked = saw or m._proposal(m._load_profile(self.a), GOAL), asked or m._accepted_for(self.a)
        if self.at == "both":
            if m._moved_on(self.a, asked) or saw != m._proposal(m._load_profile(self.a), GOAL):
                return "changed"  # (as queue_graphics says it: no answer gives way to one that isn't going to be queued)
            if (why := self.give_way()):
                return why
        with for_now(m, "_game_running", lambda *_: True):
            out = B.run(m.Plugin().queue_graphics(self.a, GOAL, saw, asked))
        if out is not True:
            return out or "queue_failed"
        if self.at == "both":
            mark = self.as_pressed()
            m._change_last(self.a, lambda x: x["gfx_for"].update(test=mark))  # (in the plugin, in the same write as the request. Without it, it's nobody's answer)
        return None

    def give_way(self) -> str | None:
        """An answer of which nothing had begun gives way to this one now, and not at the close: what's halfway by then is newer, or had begun. The game's file isn't touched, for it's open"""
        if self.lost and (why := self.note_again()):
            return why
        if not self.x:
            return None
        if self.doing and self.says_so() and told(self.nothing_begun):
            self.finish(None, None)
            return "halfway" if self.pending() else None
        if not self.doing and self.pending():
            self.save()  # (left, and it couldn't be noted)
            return "halfway" if self.pending() else None
        return None

    def as_pressed(self) -> dict:
        """What there was of the test as they pressed: which one, how it stood, its settings, and what they'd be by this press"""
        x, w = self.x, self.would()
        if self.lost or not x:
            return {"id": None, "lost": self.lost}
        keys, there = x["exp"]["keys"], told(self.values) if told(lambda: self.file().read_bytes()) is not None else None
        there = {k: x["exp"]["to"] for k in keys} if there is None else {k: there.get(k) for k in keys}  # (it isn't there for now, or can't be read: what the test left. None: it wasn't in the file)
        return {"id": x["id"], "lost": False, "given": self.given, "open": self.open(), "there": there, "wants": {k: w[k] for k in keys if k in w},
                "says": self.unanswered() and x["state"] == "ended" and self.says_so()}

    def open(self) -> bool:
        """It may still be written, or answered: not even tried yet, being tried, or over and nobody's said anything"""
        return self.x["state"] != "ended" or self.unanswered()

    def press(self):
        """With the game closed, and one that still waits: this one takes its place, in the same write (as the plugin takes off the one it's writing; tests/test_queue_replaced.py is the plugin's own, if it's there)"""
        if self.at != "both":
            return super().press()
        token, self.direct = m._QUEUED.set(self.request()), True
        try:
            return super().press()
        finally:
            m._QUEUED.reset(token)
            self.direct = False

    # as they answer, with a request waiting

    def choice(self, do):
        self.answering = True
        try:
            if self.doing and (do == self.doing["do"] or not told(self.nothing_begun)) and not self.gives_up():
                return "halfway"  # (they say it again, newer than what was queued since; or it's too late for another, and the one that had begun is the one there'll be)
            return super().choice(do)
        finally:
            self.answering = False

    def save(self) -> bool:
        """An answer's about to be noted, and nothing's begun: first the request goes, if it says otherwise. It can't be: no answer is begun. No plugin right after: neither's followed, and it's asked again"""
        if self.answering and self.doing and not self.gives_up():
            return False
        return super().save()

    def gives_up(self) -> bool:
        """→ False: the request that says otherwise than the answer that's being noted is still there"""
        qid, e = self.request(), self.x["exp"]
        leaves = self.x["reference"] if self.doing["do"] == "back" else {k: e["to"] for k in e["keys"]}
        if self.at != "both" or not qid or self.doing.get("undo") or self.mark().get("id") == self.x["id"] and all(m._same_value(leaves[k], v) for k, v in self.mark()["wants"].items()):
            return True
        try:
            m._queue_end(self.a, qid)
        except OSError:
            return False
        return self.request() != qid

    # as it's written

    def door(self) -> str | None:
        """→ why it goes on waiting: an answer that's halfway can't be seen to, or its note can't be read"""
        if self.at == "close":
            return self.see_to()
        if self.lost and (why := self.note_again()):
            return why
        if self.doing:
            self.resume()  # (whoever's older: what it leaves is looked at next)
        if self.x and not self.doing and self.pending():
            self.save()
        return "halfway" if self.x and self.pending() else None

    def overtaken(self) -> bool:
        """Something else has been done of the test since they pressed, and this isn't what they want any more"""
        was = self.mark()
        if not was or self.lost != was["lost"]:
            return True
        if self.lost:
            return False
        if (self.x or {}).get("id") != was["id"]:
            return True  # another test has been accepted since
        if not self.x or not was["open"] or told(lambda: self.file().read_bytes()) is None:
            return False  # (answered already as they pressed, its settings are any others. With no file to read, the plugin says so: it's over, and it's told)
        there = self.values()  # (by hand, in the game or out of it: neither what it was nor what was asked for)
        return any(not same(there.get(k), was["there"][k]) and not same(there.get(k), v) for k, v in was.get("wants", {}).items())

    def written(self, was: dict):
        """It's in the file. It's an answer if it was one as they pressed, nobody's given another since, and the step is still nobody's own"""
        if self.at != "both":
            self.pressed = self.lost or self.unanswered() and self.x["state"] == "ended" and self.says_so()
        elif was and self.lost:
            self.pressed = was["lost"]
        elif was and self.x and was.get("says") and self.x["id"] == was["id"] and self.given == was["given"]:
            self.pressed = whose(self.x["exp"]["keys"], self.a) is None
        if not self.lost:
            self.asks()


# opened and closed, and what may happen meanwhile

def over(at="both", key=S):
    """A test that's over with its change in the file, not answered. S: the very step that was waiting"""
    p = silent(key=key)
    p.__class__, p.at, p.way, p.said = Queued, at, "both", []
    return p


async def _queues_end():
    while (t := [x for x in asyncio.all_tasks() if x is not asyncio.current_task() and "_apply_queued" in repr(x.get_coro())]):
        await asyncio.gather(*t)


def closes(p):
    """A session of the bench is opened and closed, by the backend's own steps, and what was queued is written after it → p"""
    async def f():
        B.LAUNCH[p.a] = f"q{next(NAMES)}"
        await B.play(B.plugin(), p.a, fps=round(m._game_fps(p.a, GOAL) * p.share()))
        await _queues_end()
    with_said(p, f)
    return p


def looked_at(p):
    """It waits, and the plugin looks at it again: with the game closed, or as it starts → p"""
    async def f():
        if (goal := p.last().get("gfx_pending")):
            await B.plugin()._apply_queued(p.a, goal)
    with_said(p, f)
    return p


def with_said(p, f):
    HERE_ARE[p.a] = p
    B.run(f())


def starts(p):
    """There's plugin again: first the answers, and then what was queued → as it's known now"""
    return looked_at(p.again())


def cancel(p):
    eq(B.run(m.Plugin().queue_graphics(p.a, None)), True)


def silence(p):
    q = p.again()
    for look in ("the panel", "a session", "the panel"):
        SILENCES[look](q)
    return q.again()


def photo(p) -> list:
    return photo_of(p) + [(f, f.read_bytes() if f.exists() else None) for f in (m._last_file(p.a),)]


@contextlib.contextmanager
def write_fails(code):
    def f(*_, **__):
        raise filesafe.Failed(code, "no room")
    with for_now(m, "_commit", f):
        yield


def stuck(p):
    """The game's closed and it couldn't be written then: another process has its files. It goes on waiting"""
    with write_fails("busy"):
        closes(p)
    assert p.request() and p.last()["gfx_waits"], p.last()
    return p


@test
def the_conflicts():
    """The plugin's queue, as it is: it looks at the proposal, the priority and the target, and knows nothing of a test"""
    # an answer that was halfway as they pressed is carried through afterwards, over what they pressed
    p = halfway(over("today"), "back")
    eq([p.queue(), closes(p).values()[S], p.request()], [None, "2", None])
    eq(p.again().values()[S], "3", "undone")
    # they press, it can't be written yet; they go back, and learning offers that step again: the old order writes it
    p = over("today")
    p.queue()
    stuck(p)
    was = m.TUNE_FILE.read_text()
    eq([p.choice("back"), p.values()[S]], [None, "3"])
    m.TUNE_FILE.write_text(was)
    eq([looked_at(p).values()[S], p.given], ["2", "answered"], "gone back from, and there it is")
    # and looked at only as it's written, as if they were pressing then, an answer that's newer gives way to an older order
    p = over("close")
    p.queue()
    halfway(p, "back")
    closes(p)
    eq(ruled(silence(p)), TAKEN, "they had said to go back")
    # or it's taken as an answer to a test that wasn't even over
    p = Queued()
    p.at = "close"
    p.play(2)
    p.queue()
    stuck(p)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.run()
    eq([p.given, looked_at(p).given], [None, "taken"], "by silence")


@test
def followed():
    """CONTROL: nothing happens meanwhile. It's written as it's closed, once, and it's the answer they gave. The same with no test, or with one of another step"""
    p = over()
    eq([p.queue(), p.values()[S], p.given, p.request() is None], [None, "2", None, False])
    eq(says(p)[1], [S], "waiting it isn't an answer yet")
    closes(p)
    eq([p.said, p.request(), ruled(p)[4]], [["written"], None, "taken"])
    q = silence(p)
    eq(ruled(q), TAKEN)
    f = p.file().stat().st_mtime_ns
    starts(q)
    eq(p.file().stat().st_mtime_ns, f, "and not again")
    p = Queued()
    p.play(2)
    eq([p.queue(), closes(p).values()[S], p.given, p.said], [None, "2", None, ["written"]])
    p = over(key=R)
    eq([p.queue(), closes(p).values(), p.given], [None, {S: "2", R: "3", T: "3"}, None], "R's as before the test, and going back may still be answered")


@test
def an_older_answer_not_begun():
    """Noted and nothing of it written as they press: it gives way then, and not at the close. If that can't be noted, it isn't queued, and it's said"""
    for do in DO:
        p = halfway(over(), do)
        eq([p.queue(), p.doing, p.given, read_note(p.store())[0]["doing"]], [None, None, None, None], do)
        eq(ruled(closes(p.again()))[4], "taken", do)
        eq(ruled(silence(p)), TAKEN, do)
        p = halfway(over(), do)
        with wont(p.store()):
            eq([p.queue(), p.request()], ["halfway", None], do)
            eq([p.queue(), p.request()], ["halfway", None], "pressed again: " + do)
        eq(p.again().values()[S], "3" if do == "back" else "2", do)
        p = halfway(over(), do)
        with wont(p.store()):
            eq(p.queue(), "halfway", do)
        eq([p.queue(), read_note(p.store())[0]["doing"]], [None, None], "and once it can be noted, it's queued: " + do)
        eq(ruled(closes(p.again()))[4], "taken", do)
    # left for good, and that couldn't be noted: the note still says that there's one, and it'd be taken up again after a restart
    p = halfway(over(), "back")
    with wont(p.store()):
        p.finish("left", "left")
        p.given, p.doing = "left", None  # (as resume does when nothing else could be)
        eq([p.pending(), p.queue(), p.request()], [True, "halfway", None])
    eq([p.queue(), p.pending(), bool(p.request())], [None, False, True])
    eq([closes(p.again()).said, p.values()[S]], [["written"], "2"])


@test
def an_older_answer_begun():
    """What's learned was half changed as they pressed, and what they saw came of that. As it's closed it's put right first, and it isn't what they saw any more: it isn't written. It can't be put right: it waits"""
    for do in ("back", "mine"):
        p = halfway(over(), do, begun=True)
        eq([p.queue(), bool(p.doing)], [None, True])
        closes(p)
        eq([p.said, p.values()[S], p.doing, p.given, p.request(), says(p)[1]], [["proposal_changed"], "2", None, None, None, [S]], do)
        p = halfway(over(), do, begun=True)
        p.queue()
        with wont(m.TUNE_FILE, p.store(), p.file(), p.theirs()):
            closes(p)
            eq([p.said, p.values()[S], bool(p.request()), p.last()["gfx_waits"]], [["halfway"], "2", True, True], do)
        q = starts(p)
        eq([q.said, q.values()[S], q.request(), q.given], [["proposal_changed"], "2", None, None], do)


@test
def answered_since():
    """They press, and answer before it's written: the answer's newer. If what they pressed says otherwise of that step, the request ends there, before the answer's begun: whatever comes of it, and though what's recommended is the same again.
    If it says the same, it's written, after the answer"""
    for key in (S, R):
        for do in DO:
            for how in ("whole", "halfway"):
                p = over(key=key)
                p.queue()
                stuck(p)
                p.said.clear()
                was = m.TUNE_FILE.read_text()
                left = "3" if do == "back" else "2"
                agrees = (left == "2") == (key == S)
                if how == "whole":
                    eq(p.choice(do), None)
                    m.TUNE_FILE.write_text(was)  # (and learning comes to the very same step)
                    if do == "mine":
                        p.theirs().unlink()  # (and they give it back)
                else:
                    halfway(p, do)
                case = (key, do, how)
                eq(bool(p.request()), agrees, case)
                looked_at(p)
                eq([p.said if how == "whole" or not agrees else p.said[1:], p.request()], [["written"] if agrees and how == "whole" else [], None], case)
                if how == "whole":
                    eq([p.values()[key], p.given], [left, "answered"], case)
                    eq(p.values()[S], "2" if agrees else "3", case)
                q = silence(p)
                eq([q.values()[key], q.given, q.doing], [left, "answered", None], case)


@test
def the_answer_isnt_begun_if_the_order_stays():
    """The request that says otherwise can't be taken away: the answer isn't begun, and it's said. It's as it was, and it's given again. And one that was cut or put back afterwards doesn't bring the old order back"""
    def no(*_, **__):
        raise OSError("no room")
    p = over()
    p.queue()
    was = photo(p)
    with for_now(m, "_change_last", no):
        eq([p.choice("back"), p.doing, p.given, photo(p) == was], ["unwritten", None, None, True])
        eq([p.choice("keep"), p.given], [None, "answered"], "that one says the same")
    p = over()
    p.queue()
    with wont(p.file()):
        eq([p.choice("back"), p.given, p.request()], ["unwritten", None, None], "put back, to be answered again")
    eq([closes(p).said, p.values()[S], p.given], [[], "2", None])
    q = silence(p)
    eq([says(q)[1], q.given], [[S], None])
    # they had answered, and it was being put back; they press; and they say it again: it's put back first, and that ends nothing. Said once more, it's a new answer
    p = halfway(over(key=R), "mine", begun=True)
    p.queue()
    assert p.request() and p.doing["undo"]
    with for_now(m, "_change_last", no):
        eq([p.choice("mine"), p.doing, bool(p.request())], ["unwritten", None, True])
    eq([p.choice("mine"), p.request(), p.values()[R]], [None, None, "2"])
    # "mine" had begun and can still be carried through, they press, and they say it again: the request says otherwise. It can't be ended, and the answer's left as it was
    p = over(key=R)
    with wont(p.theirs(), p.file(), (p.store(), 1)):
        eq([p.choice("mine"), "undo" in p.doing], ["halfway", False])
    p.queue()
    with for_now(m, "_change_last", no):
        eq([p.choice("mine"), p.given, p.doing and p.doing["do"], bool(p.request())], ["halfway", None, "mine", True])
    eq([p.choice("mine"), p.given, p.request()], [None, "answered", None])
    # and if they say another by then, it's too late: "mine" is the one there'll be, and the one that ends the request
    p = over(key=R)
    with wont(p.theirs(), p.file(), (p.store(), 1)):
        eq(p.choice("mine"), "halfway")
    p.queue()
    with for_now(m, "_change_last", no):
        eq([p.choice("back"), p.given, p.doing and p.doing["do"], bool(p.request())], ["halfway", None, "mine", True])
    eq([p.choice("back"), p.given, p.request(), p.values()[R]], ["answered", "answered", None, "2"])
    # "keep" is all done but saying so, they press, and it's too late for "back": "keep" says the same as what's queued, and that stays
    p = over()
    with wont((p.store(), 1)):
        eq(p.choice("keep"), "halfway")
    p.queue()
    eq([p.choice("back"), bool(p.request())], ["answered", True])
    eq([looked_at(p).said, p.values()[S], p.given], [["written"], "2", "answered"])
    # "mine" had begun, and says the same as what's queued; it's too late for "back", and "mine" can't be carried through: neither's done, and what's queued stays
    p = halfway(over(), "mine", begun=True)
    p.queue()
    with wont(p.file(), p.theirs()):
        eq([p.choice("back"), p.doing, p.given, bool(p.request())], ["unwritten", None, None, True])


@test
def an_answer_that_cant_be_seen_to():
    """Given since, it says the same, it's halfway, and there's no way to write it as the game's closed: what was queued waits behind it, however many times it's looked at. Left after 14 days it isn't an answer, and what they pressed is written as nobody's"""
    p = over()
    p.queue()
    halfway(p, "keep")
    with wont(m.TUNE_FILE, p.store(), p.file(), p.theirs()):
        closes(p)
        looked_at(p)
        eq([p.said, p.values()[S], bool(p.request()), p.given], [["halfway"] * 2, "2", True, None])
    q = starts(p)
    eq([q.values()[S], q.given, q.request(), q.said], ["2", "answered", None, ["written"]])
    p = over()
    p.queue()
    halfway(p, "keep")
    p.t += DAYS * 86400 + 1
    with wont(m.TUNE_FILE, p.file()):
        p.finish("left", "left")
    looked_at(p)
    eq([p.said, p.given, says(p)[1], p.request()], [["written"], "left", [S], None])
    # left before they pressed, and noted: this one's newer
    p = halfway(over(), "back")
    p.finish("left", "left")
    p.queue()
    eq([closes(p).said, ruled(silence(p))], [["written"], TAKEN])


@test
def what_they_choose_since():
    """Another priority, another target, or what's recommended is another: it isn't written, and nobody's taken for having said it. Back as it was before it's closed: it is"""
    def priority(p, goal=None):
        m._choose_goal(p.a, goal or next(g for g in m.PRESETS if g != GOAL))

    def target(p, fps=45):
        m._set_last(p.a, fps_target=fps)

    def proposal(p):
        d = kept(m.TUNE_FILE, {})
        d[str(p.a)][HERE]["gfx"] = {S: "1"}
        m.TUNE_FILE.write_text(json.dumps(d))
    for change, code in ((priority, "moved_on"), (target, "moved_on"), (proposal, "proposal_changed")):
        p = over()
        p.queue()
        change(p)
        was = p.values()
        looked_at(p)
        eq([p.said, p.values(), p.given, p.pressed, p.request()], [[code], was, None, False, None], code)
        eq(starts(p).values(), was, "nor later")
    p = over()
    p.queue()
    priority(p)
    priority(p, GOAL)
    eq([closes(p).said, p.given], [["written"], "taken"])
    # what they saw was another already as they pressed
    p = over()
    saw = m._proposal(m._load_profile(p.a), GOAL)
    proposal(p)
    eq([p.queue(saw), p.request()], ["changed", None])
    p = halfway(over(), "back")
    asked = m._accepted_for(p.a)
    priority(p)
    eq([p.queue(asked=asked), p.request(), p.doing["do"]], ["changed", None, "back"], "nothing's queued, and the older answer doesn't give way")
    eq(p.values()[S], "2")


@test
def cancelled():
    """Before it's closed, while it waits, or right as it's about to be written: it isn't, nor after a restart. Nobody's taken for having said it, and the step's still on offer. An older answer that gave way to it doesn't come back: it's asked again"""
    for older in (None, *DO):
        for wait in (False, True):
            p = over() if older is None else halfway(over(), older)
            p.queue()
            if wait:
                stuck(p)
            p.said.clear()
            cancel(p)
            was = p.values()
            closes(p)
            eq([p.said, p.values(), p.given, p.pressed, says(p)[1]], [[], was, None, False, [S]], (older, wait))
            q = silence(starts(p))
            eq([q.values(), q.given, says(q)[1], q.unanswered()], [was, None, [S], True], (older, wait))
            eq([q.choice("back"), q.values()[S]], [None, "3"])
    p = over()
    p.queue()
    real = m.Plugin._wait_closed

    async def closing(self, appid):
        m._set_last(appid, **m.NO_QUEUE)
        return await real(self, appid)
    put_in_file(p, {T: "1"})
    with for_now(m.Plugin, "_wait_closed", closing):
        closes(p)
    eq([p.said, p.values()[T], p.given], [["superseded"], "1", None])


@test
def pressed_again():
    """A later press takes the first one's place, with what there is by then: only that one's written, and only it says whether it's an answer"""
    p = over()
    p.queue()
    one = p.request()
    d = kept(m.TUNE_FILE, {})
    d[str(p.a)][HERE].update(gfx={S: "1"}, new=[S])
    m.TUNE_FILE.write_text(json.dumps(d))
    p.queue()
    eq([one != p.request(), p.mark()["says"], p.mark()["wants"]], [True, False, {S: "1"}])
    closes(p)
    eq([p.said, p.values()[S], p.pressed, p.given], [["written"], "1", False, "changed"])
    # answered since the first, and pressed again: it's newer than the answer
    p = over()
    p.queue()
    eq(p.choice("back"), None)
    d = kept(m.TUNE_FILE, {})
    d[str(p.a)][HERE].update(gfx={S: "2"}, new=[S], dir="down")
    m.TUNE_FILE.write_text(json.dumps(d))
    p.queue()
    eq([closes(p).said, p.values()[S], p.given], [["written"], "2", "answered"])
    # pressed with the game closed, and one still waiting: it's written now, and that one isn't later. If it can't be, the one that waits is still there
    p = over()
    p.queue()
    stuck(p)
    with write_fails("write_failed"):
        eq([p.press(), bool(p.request()), p.given], ["write_failed", True, None])
    eq([p.press(), p.request(), p.given], [None, None, "taken"])
    p.said.clear()
    put_in_file(p, {T: "1"})
    eq([starts(p).values()[T], closes(p).values()[T], p.said], ["1", "1", []])
    # pressed again as the first is being written: the first isn't, and the second is
    p = over()
    p.queue()
    real, n = m.Plugin._wait_closed, []

    async def closing(self, appid):
        if not n:
            n.append(1)
            m._change_last(appid, lambda x: x.update(gfx_req="another"))
        return await real(self, appid)
    with for_now(m.Plugin, "_wait_closed", closing):
        closes(p)
    eq([p.said, p.request(), p.given], [["superseded", "written"], None, "taken"])


@test
def after_a_restart():
    """There's no plugin as it's closed: it's written as it starts, after what was halfway, and with the same looks. What's asked of the test is kept with the request, and not in whoever noted it"""
    p = over()
    p.queue()
    q = starts(p)
    eq([q.said, ruled(silence(q))], [["written"], TAKEN])
    for do in DO:
        p = over()
        p.queue()
        halfway(p, do)
        q = starts(p)
        eq([q.values()[S], q.given, q.request()], ["3" if do == "back" else "2", "answered", None], do)
        eq(q.said, [] if do == "back" else ["written"], do)
    # one queued by a version that noted nothing of the test: nobody knows what they've said since
    p = over()
    p.queue()
    m._change_last(p.a, lambda x: x["gfx_for"].pop("test"))
    q = starts(p)
    eq([q.said, q.given, says(q)[1], q.request()], [["moved_on"], None, [S], None])


@test
def it_cant_be_written():
    """As it's closed the write fails. For good: it's over, it isn't tried later, and nobody's taken for having said it. For now: it waits, and it's looked at whole again before it's written"""
    for older in (None, "back"):
        p = halfway(over(), older) if older else over()
        p.queue()
        with write_fails("write_failed"):
            closes(p)
        eq([p.said, p.request(), p.pressed, p.given, p.values()[S], m._op_get(p.a)["graphics"]["reason"] if isinstance(m._op_get(p.a).get("graphics"), dict) else m._op_get(p.a).get("graphics")],
           [["write_failed"], None, False, None, "2", "write_failed"])
        q = silence(starts(p))
        eq([q.given, says(q)[1], q.values()[S], q.said], [None, [S], "2", []])
    p = over()
    p.queue()
    with write_fails("backup_failed"):
        closes(p)
    eq([p.said, p.request(), p.given], [["backup_failed"] * 2, None, None], "the plugin tries it twice")
    p = stuck_after(over(), "busy")
    eq([p.given, says(p)[1]], [None, [S]], "waiting, nobody's said it")
    eq(p.choice("back"), None)
    looked_at(p)
    eq([p.values()[S], p.given, p.request()], ["3", "answered", None])
    # the game's open again before it's written: it's kept for its next close
    p = over()
    p.queue()
    with for_now(m, "_game_running", lambda *_: True), for_now(m, "CLOSED_WAIT_S", 0):
        looked_at(p)
    eq([p.said, p.given, bool(p.request())], [["running"], None, True])
    q = halfway(over(), "back", begun=True)  # and nothing of an answer's written in its file with it open
    q.queue()
    was = photo(q)
    with for_now(m, "_game_running", lambda *_: True), for_now(m, "CLOSED_WAIT_S", 0):
        looked_at(q)
    eq([q.said, photo(q) == was, bool(q.doing)], [["running"], True, True])
    eq([closes(p).said[-1], p.given], ["written", "taken"])
    # written, and that it's taken can't be noted: it's asked again after a restart, and not undone
    p = over()
    p.queue()
    with wont(p.store()):
        closes(p)
    q = silence(p)
    eq([q.values()[S], q.given in ("taken", None), q.request()], ["2", True, None])


def stuck_after(p, code):
    p.queue()
    with write_fails(code):
        closes(p)
    eq([bool(p.request()), p.given], [True, None], code)
    return p


@test
def whose_it_is_by_then():
    """Whose the step is, is looked at as it's written. The player's or the game's since: it's theirs, with the same value too, and it isn't an answer. It can't be told: it isn't one yet"""
    p = over()
    p.queue()
    own(p.a, S, "1")
    was = p.values()
    closes(p)
    eq([p.said, p.values(), p.given, p.pressed], [["proposal_changed"], was, None, False])
    for change, why in ((lambda p: own(p.a, S, "2"), "the player's"), (lambda p: by_the_game(p.a, S), "the game's")):
        p = over()
        p.queue()
        change(p)
        looked_at(p)
        eq([p.said, p.values()[S], p.given, p.pressed, silence(p).given], [["written"], "2", why, False, why])
    # by hand, in the game's file: that's since they pressed. The test's own step isn't written over; what's not of the test is the plugin's to say, as ever
    p = over()
    p.queue()
    put_in_file(p, {S: "1"})
    looked_at(p)
    eq([p.said, p.values()[S], p.pressed], [["moved_on"], "1", False])
    p = over()
    p.queue()
    put_in_file(p, {T: "1"})
    looked_at(p)
    eq([p.said, p.values()[T], p.given], [["written"], "3", "taken"])


@test
def another_test_since():
    """A test's accepted after pressing, and what was queued is still waiting: it isn't written over it, nor is it an answer to it. Pressed while it's being tried: it's written, and it's no answer either"""
    p = Queued()
    p.play(2)
    p.queue()
    stuck(p)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    looked_at(p)
    eq([p.said[-1], p.values()[S], p.request(), p.x["state"]], ["moved_on", "3", None, "accepted"])
    p = Queued()
    p.play(2)
    p.queue()
    stuck(p)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.run()
    assert p.save()
    looked_at(p)
    eq([p.said[-1], p.given, says(p)[1]], ["moved_on", None, [S]])
    p = Queued()
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.session(2)
    assert p.apply()
    p.queue()
    stuck(p)
    for _ in range(3):
        if p.x["state"] == "applied":
            p.session()
    assert p.save()
    looked_at(p)
    eq([p.said[-1], p.x["state"], p.given, p.pressed], ["written", "ended", None, False])
    q = silence(p)
    eq([says(q)[1], q.given], [[S], None])
    # accepted before they pressed, and tried since: what was queued isn't written over it, neither while it's being tried nor once it's over
    for ended in (False, True):
        p = Queued()
        p.play(2)
        eq(p.accept(p.ask({"kind": "gfx", "key": R, "dir": "down"})), None)
        p.queue()
        stuck(p)
        p.session(2)
        assert p.apply()
        for _ in range(3 if ended else 0):
            if p.x["state"] == "applied":
                p.session()
        assert p.save()
        looked_at(p)
        eq([p.said[-1], p.values()[R], p.request(), p.given, p.x["state"]], ["moved_on", "2", None, None, "ended" if ended else "applied"])
    # by the time it's all written, the test there is isn't the one there was as they pressed: it's no answer to it. CONTROL: the same one, and it is
    for same_one in (False, True):
        p = over()
        p.queue()
        p.written({**p.mark(), **({} if same_one else {"id": "another"})})
        eq(p.given, "taken" if same_one else None)


@test
def one_that_optimize_doesnt_write():
    """The test's setting isn't in what's queued: that says nothing of it. Its answer is seen to first and stays, and it's asked if there's none"""
    for do in (None, *DO):
        p = over(key=R)
        unwritten(p, R)
        p.queue()
        eq([p.mark()["wants"], p.mark()["says"]], [{}, False])
        if do:
            halfway(p, do)
        closes(p)
        left = "3" if do == "back" else "2"
        eq([p.values()[R], p.given, p.pressed], [left, "answered" if do else None, False], (do, p.said))
        q = silence(p)
        eq([q.values()[R], q.given, q.unanswered()], [left, "answered" if do else None, do is None], do)
        eq(p.said, ["written"] if do in (None, "back") else ["proposal_changed"], do)


@test
def its_note_cant_be_told():
    """As it's written nobody knows what they've said since. It can't be read for once: it waits. Damaged: it isn't written, for they may have answered; pressed again it is, for that's now. Damaged as they pressed already: it's written"""
    p = over()
    p.queue()
    halfway(p, "keep")
    f = p.store()
    f.rename(f.with_name("elsewhere"))
    f.mkdir()
    q = starts(p)
    eq([q.lost, q.said, q.values()[S], bool(q.request())], [True, ["unread"], "2", True])
    f.rmdir()
    f.with_name("elsewhere").rename(f)
    looked_at(q)
    eq([q.values()[S], q.given, q.request(), q.said], ["2", "answered", None, ["unread", "written"]])
    p = over()
    p.queue()
    p.store().write_text("{")
    q = starts(p)
    eq([q.said, q.values()[S], q.request(), says(q)[1]], [["moved_on"], "2", None, [S]])
    SILENCES["both"](q)
    eq(says(q)[1], [S])
    q.queue()
    closes(q)
    SILENCES["the panel"](q)
    eq([q.said, says(q)[1], q.store().read_text()], [["moved_on", "written"], None, "{"])


@test
def its_file_isnt_as_it_was():
    """The game's own file isn't there, or can't be read: the plugin says so, it's over, and nobody's said anything. A setting that's gone from it is another change if the test's still open; if it was answered already, it's nothing to do with this"""
    p = over()
    p.queue()
    f = p.file()
    f.rename(f.with_name("elsewhere"))
    looked_at(p)
    f.with_name("elsewhere").rename(f)
    eq([p.said, p.request(), p.given, p.pressed, m._op_get(p.a).get("graphics") is not None], [["file_missing"], None, None, False, True])
    eq([says(p)[1], p.press(), p.given], [[S], None, "taken"])

    def without(p, key):
        p.file().write_text("".join(x for x in p.file().read_text().splitlines(True) if not x.startswith(key.split("/")[1])))
    p = over()
    p.queue()
    without(p, S)
    eq([looked_at(p).said, S in p.values(), p.given], [["moved_on"], False, None])
    p = over()  # it wasn't there as they pressed either: nothing has changed since, and it goes as if it were pressed then
    without(p, S)
    p.queue()
    looked_at(p)
    q = over()
    without(q, S)
    eq([p.said, p.request(), p.values().get(S)], [[q.press() or "written"], None, q.values().get(S)])
    p = over()  # it's there, and empty: nothing of it is as it was
    p.queue()
    p.file().write_text("")
    eq([looked_at(p).said, p.file().read_text(), p.given], [["moved_on"], "", None])
    for do in ("back", "mine"):
        p = over(key=R)
        eq(p.choice(do), None)
        p.queue()
        without(p, R)
        if do == "back":
            unwritten(p, R)
            p.queue()
        looked_at(p)
        eq([p.said, p.request()], [["written"], None], do)
    p = over()  # answered long ago, and changed by hand since: as any other
    eq(p.choice("keep"), None)
    p.queue()
    put_in_file(p, {S: "1"})
    eq([looked_at(p).said, p.values()[S], p.given], [["written"], "2", "answered"])
    for key in (S, R):  # it wasn't there for a moment as they pressed: nobody's changed anything
        p = over(key=key)
        f = p.file()
        f.rename(f.with_name("elsewhere"))
        p.queue()
        wants = p.mark()["wants"][key]
        f.with_name("elsewhere").rename(f)
        eq([looked_at(p).said, p.values()[key], p.given], [["written"], wants, "taken" if wants == "2" else None], key)


@test
def cut_at_any_place():
    """There's no plugin from any place on: as they press, or as it's written. Afterwards it starts: what was queued is written once or not at all, never over an answer given since, and nobody's taken for having said what they didn't"""
    seen = set()
    for older, newer in ((None, None), ("back", None), (None, "back"), (None, "keep"), (None, "mine")):
        first = halfway(over(), older) if older else over()
        if newer:
            first.queue()
            stuck(first)
        for f, _ in photo(first):
            f.with_name(f.name + NEW).unlink(missing_ok=True)  # (what couldn't be written, that's taken away as the plugin comes back)
        was, fresh = photo(first), copy.deepcopy(first)

        def go(p):
            if newer:
                p.choice(newer)
                looked_at(p)
            else:
                p.queue()
                closes(p)
        n = []
        with when(lambda *x: n.append(x)):
            go(first)
        for i in [*range(len(n)), "queued", "ended", "before", "after"]:
            p = as_in(fresh, was)
            HERE_ARE[p.a] = p
            real, end = m._commit, m._queue_end

            def commit(*a, **k):
                if i == "before":
                    raise Cut
                out = real(*a, **k)
                if i == "after":
                    raise Cut
                return out

            def ends(*a, **k):
                out = end(*a, **k)
                if i == "ended":
                    raise Cut
                return out
            with contextlib.suppress(Cut), for_now(m, "_commit", commit), for_now(m, "_queue_end", ends), cut_at(i) if type(i) is int else contextlib.nullcontext():
                if i == "queued" and not newer:
                    p.queue()
                else:
                    go(p)
            q = silence(starts(p))
            case = (older, newer, i, q.given)
            eq([q.doing, q.request()], [None, None], case)
            seen.add((older, newer, q.given))
            if newer == "back":
                assert q.given in ("answered", None), case
                eq(q.values()[S], "3" if q.given else "2", case)
            else:
                assert q.given in ({"taken", None} | ({"answered"} if older or newer else set())), case
                eq(q.values()[S], "3" if older and q.given == "answered" else "2", case)
            if q.given is None:
                eq([says(q)[1], says(q)[4]], [[S], []], case)
    assert {(None, None, "taken"), (None, None, None), ("back", None, "answered"), ("back", None, "taken"), (None, "back", "answered"), (None, "back", None)} <= seen, seen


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
            print("FAIL ", f.__name__, line[1:], type(e).__name__, str(e)[:900], flush=True)
    print(f"{ran - bad}/{ran} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
