"""Optimize pressed with an answer to a test halfway: noted, and not carried through nor put back yet, for it couldn't be written (docs/design/b06/PENDING.md, "Optimize with an answer halfway").
Pressed as it is today, what's noted is carried through afterwards, over what they've just asked for. Two ways are compared, and a third made of both: seeing to the answer first, or writing nothing while there is one.
A bench: nothing here is in the plugin, nor connected. Made-up games in a folder of the run's own. Usage: python3 tests/test_optimize_halfway.py"""
import contextlib
import copy
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import kept, told  # noqa: E402
from test_late_answer import for_now  # noqa: E402
from test_answer_cut import NEW, Cut, as_in, cut_at, photo, put_in_file, read_note, when, wont  # noqa: E402
from test_silent_accept import HERE_ARE, SILENCES, Quiet, learned, over as silent, says  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq  # noqa: E402
from advisor import filesafe  # noqa: E402
from watch_bench import B, GOAL, R, S, T, m  # noqa: E402

TESTS, DO, DAYS = [], ("back", "keep", "mine"), 14


def test(f):
    TESTS.append(f)
    return f


class Pressed(Quiet):
    """way: "today", as #165 leaves it: it's written, whatever's halfway. "first": the answer's seen to and then it's written, whatever comes of it. "wait": nothing's written, nor seen to, while there's one.
    "both": it's seen to first, with this press as the newer answer if it is one; it's written only if there's nothing halfway any more, and it's still what they saw."""
    way, asleep = "both", False

    def resume(self):
        return None if self.asleep else super().resume()

    def would(self) -> dict:
        """What it'd write now"""
        return {f["key"]: f["value"] for f in m._load_profile(self.a)["presets"][GOAL]["files"]}

    def says_so(self) -> bool:
        """What it'd write has the test's step in it, whole: pressing it is an answer"""
        w, e = self.would(), self.x["exp"]
        return all(k in w and m._same_value(w[k], e["to"]) for k in e["keys"])

    def pending(self) -> bool:
        """An answer's halfway, or the note still says there is one though it's been left: it'd be taken up again after a restart"""
        d, lost = read_note(self.store())
        return bool(self.doing) or lost or bool(d and d["doing"])

    def note_again(self) -> str | None:
        """It couldn't be told. Read again: it's there and it can't be yet → "unread". Damaged: nobody will ever take it up, and it's as if there were none. It isn't there any more: there's none"""
        if os.path.lexists(self.store()) and told(lambda: self.store().read_bytes()) is None:
            return "unread"
        if read_note(self.store())[1]:
            return None
        self.asleep = True  # (what it was doing isn't gone on with before knowing whether this press is newer)
        self.__dict__.update(self.again().__dict__, asleep=False)
        HERE_ARE[self.a] = self
        return None

    def see_to(self) -> str | None:
        """→ None: nothing's halfway, here nor in the note"""
        if self.lost and (why := self.note_again()):
            return why
        if not self.x:
            return None  # (nor is there one if its note's damaged)
        if self.doing:
            if self.says_so() and told(self.nothing_begun):
                self.finish(None, None)  # (nothing of it was written: the newer one takes its place, as with any other answer)
            else:
                self.resume()
        if not self.doing and self.pending():
            self.save()  # (left, and it couldn't be noted)
        return "halfway" if self.pending() else None

    def press(self) -> str | None:
        """→ why nothing was written"""
        saw = m._proposal(m._load_profile(self.a), GOAL)  # what's on the screen as they press
        if self.way == "wait" and (self.doing or not self.lost and self.x and self.pending()):
            return "halfway"
        if self.way == "first":
            self.resume()
        if self.way == "both" and (why := self.see_to()):
            return why
        r = B.run(m.Plugin().apply_graphics(self.a, GOAL, saw if self.way == "both" else None))
        if not r["ok"]:
            return r["code"]
        self.pressed = self.lost or self.unanswered() and self.x["state"] == "ended" and self.says_so()
        if not self.lost:
            self.asks()
        return None


def over(way="both", key=S):
    """A test that's over with its change in the file, not answered. S: the very step that was waiting"""
    p = silent(key=key)
    p.__class__, p.way = Pressed, way
    return p


def halfway(p, do, begun=False, note=True):
    """It's answered and it can't be written. begun: what's learned was, and it couldn't be put back"""
    with wont(p.file(), p.theirs(), (m.TUNE_FILE, 1)) if begun else wont(m.TUNE_FILE, (p.store(), 1)):
        eq(p.choice(do), "halfway")
    eq([p.doing["do"], p.given, read_note(p.store())[0]["doing"]["do"]], [do, None, do])
    return p


def restarted(p):
    """And whatever may come with nobody saying anything: the panel's opened, and a session. (With two, the check of a step that's taken is over, and it says what it finds, as ever)"""
    q = p.again()
    for look in ("the panel", "a session", "the panel"):
        SILENCES[look](q)
    return q.again()


def full(p, *but):
    """There's no room: nothing of its own can be written"""
    return wont(*(f for f in (m.TUNE_FILE, p.store(), p.file(), p.theirs()) if f not in but))


def ruled(p) -> list:
    """Whether S is taken by its name: in the file, not on offer any more, nobody's own, and nothing left to ask"""
    return [p.values()[S], says(p)[0][S], says(p)[1], S in (kept(p.theirs(), {}).get(GOAL) or {}), p.given]


TAKEN = ["2", "2", None, False, "taken"]


@contextlib.contextmanager
def optimize_fails():
    def f(*_, **__):
        raise filesafe.Failed("write_failed", "no room")
    with for_now(m, "_commit", f):
        yield


@test
def the_conflict():
    """As it is today. "Back" is noted and couldn't be begun; they press Optimize, that has that step in it. After a restart the older one is carried through: it's undone, or made theirs and out of what's recommended.
    And with what's learned half changed, it writes by that: another value than the one they'd have seen before, or after"""
    p = halfway(over("today"), "back")
    eq([p.press(), p.values()[S]], [None, "2"])
    q = restarted(p)
    eq([q.values()[S], q.given, says(q)[0][S]], ["3", "answered", "3"], "undone")
    p = halfway(over("today"), "mine")
    eq(p.press(), None)
    q = restarted(p)
    eq([S in kept(q.theirs(), {})[GOAL], says(q)[0][S], q.given], [True, "3", "answered"])
    for do in ("back", "mine"):
        p = halfway(over("today"), do, begun=True)
        eq([p.press(), p.values()[S]], [None, "3"])
        q = p.again()
        eq([says(q)[0][S], says(q)[1], q.values()[S]], ["2", [S], "3"], "what it wrote was in nobody's recommendation")
    # CONTROL: with nothing halfway it's taken, and it stays so
    p = over("today")
    eq([p.press(), ruled(restarted(p))], [None, TAKEN])


@test
def compared():
    """The same press the two ways, and both. First, whatever comes of it: "back" wins over the newer one, or, if it can't be seen to, it's written and undone later. Waiting never undoes anything, and doesn't let them say it,
    though it could be written by now. Both: the newer one is followed, or it's said that it wasn't"""
    ends = {}
    for way in ("first", "wait", "both"):
        p = halfway(over(way), "back")
        why = p.press()
        q = restarted(p)
        ends[way, "room"] = [why, q.values()[S], q.given]
        p = halfway(over(way), "back")
        with full(p):
            why = p.press()
        q = restarted(p)
        ends[way, "none"] = [why, q.values()[S], q.given]
        p = halfway(over(way), "back", begun=True)
        was = photo(p)
        with full(p):
            why = p.press()
            same = photo(p) == was
        ends[way, "begun"] = [why, same]
    eq(ends, {("first", "room"): [None, "3", "answered"], ("first", "none"): [None, "3", "answered"], ("first", "begun"): [None, False],
              ("wait", "room"): ["halfway", "3", "answered"], ("wait", "none"): ["halfway", "3", "answered"], ("wait", "begun"): ["halfway", True],
              ("both", "room"): [None, "2", "taken"], ("both", "none"): ["halfway", "3", "answered"], ("both", "begun"): ["halfway", True]})


@test
def nothing_begun_the_newer_one():
    """Whatever the older answer was, it's as if they had thought better of it: the step's taken, by its name, and no restart, session nor look changes that"""
    for do in DO:
        p = halfway(over(), do)
        eq([p.press(), p.doing, ruled(p)[4]], [None, None, "taken"], do)
        eq(read_note(p.store())[0]["given"], "taken")
        q = restarted(p)
        eq(ruled(q), TAKEN, do)
        eq([[q.choice(d) for d in DO], q.values()[S]], [["taken"] * 3, "2"], do)
        # and also if what comes next is the restart
        p = halfway(over(), do)
        eq(p.press(), None)
        eq(ruled(p.again())[0], "2", do)


@test
def begun_it_goes_first():
    """What's learned was changed already. It's put right, and then what Optimize would write isn't what they saw: nothing's written, and it says so. Seen again and pressed, it's followed; or they answer, and that is"""
    for do in ("back", "mine"):
        p = halfway(over(), do, begun=True)
        was = p.values(), kept(p.theirs(), {})
        eq([p.press(), (p.values(), kept(p.theirs(), {})), p.doing, p.given], ["proposal_changed", was, None, None], do)
        eq(says(p)[1], [S], "there to be answered, as before")
        q = restarted(p)
        eq([q.given, says(q)[1], q.values()[S]], [None, [S], "2"], "and nobody's taken for having said it")
        eq([q.press(), ruled(restarted(q))], [None, TAKEN], do)
        p = halfway(over(), do, begun=True)
        eq([p.press(), p.choice(do), p.given, p.values()[S]], ["proposal_changed", None, "answered", "3" if do == "back" else "2"], do)


@test
def all_of_it_but_saying_so():
    """"Keep" is done, and only that it is couldn't be noted. It's too late for another to take its place: it's seen to, and it leaves what they saw"""
    p = over()
    with wont((p.store(), 1)):
        eq(p.choice("keep"), "halfway")
    eq([p.doing["do"], p.says_so(), says(p)[1]], ["keep", True, None])
    eq([p.press(), p.given, p.values()[S]], [None, "answered", "2"])
    q = restarted(p)
    eq([q.given, q.values()[S], says(q)[0][S]], ["answered", "2", "2"])


@test
def of_another_step():
    """The answer is about R, and Optimize has S in it, and R as it was before the test. That's no answer to it: it's seen to first. If it leaves what they saw, it's written; if not, it isn't"""
    for do in DO:
        p = halfway(over(key=R), do)
        why = p.press()
        there = {"back": [None, "3", "2"], "keep": ["proposal_changed", "2", "3"], "mine": ["proposal_changed", "2", "3"]}[do]
        eq([why, p.values()[R], p.values()[S], p.given], [*there, "answered"], do)
        q = restarted(p)
        eq([q.values()[R], q.given, R in (kept(q.theirs(), {}).get(GOAL) or {})], [there[1], "answered", do == "mine"], do)


@test
def it_cant_be_written():
    """No room, for the note or for anything: nothing's written, however many times it's pressed, and it says so. The older answer is the only one there is, and it's carried through when it can be. Then it's pressed again"""
    for do in DO:
        for begun in (False, True) if do != "keep" else (False,):
            p = halfway(over(), do, begun)
            was = photo(p)
            with full(p):
                eq([p.press(), p.press(), photo(p), p.pressed], ["halfway", "halfway", was, False], (do, begun))
                q = p.again()
                eq([q.press(), photo(q), q.given, says(q)[1]], ["halfway", was, None, None if begun else [S]], (do, begun))
            q = restarted(q)
            eq([q.doing, "taken" == q.given, q.values()[S]], [None, False, "3" if do == "back" and not begun else "2"], (do, begun))
    # only the note can be written: what's learned isn't needed to take back what wasn't begun
    p = halfway(over(), "back")
    with full(p, p.store()):
        eq([p.press(), p.given], [None, "taken"])
    eq(ruled(restarted(p)), TAKEN)


@test
def optimize_itself_fails():
    """The older answer has given way and then Optimize can't write, or the game's running: nobody's taken for having said it, that step isn't noted as in place, and it's asked again. After a restart too, and the older one doesn't come back"""
    async def running(*_):
        return False
    for fails, code in ((optimize_fails, "write_failed"), (lambda: for_now(m.Plugin, "_wait_closed", running), "running")):
        for do in DO:
            p = halfway(over(), do)
            was = p.values()
            with fails():
                eq([p.press(), p.pressed, p.given, p.doing, p.values()], [code, False, None, None, was], (code, do))
            q = restarted(p)
            eq([q.values(), says(q)[1], says(q)[4], q.given], [was, [S], [], None], (code, do))
            eq([q.choice(do), q.given], [None, "answered"], (code, do))
    p = halfway(over(), "back")
    with optimize_fails():
        p.press()
    eq([p.press(), ruled(restarted(p))], [None, TAKEN], "or it's pressed again")


@test
def an_answer_left():
    """14 days with no way to write it. Left for good, there's nothing halfway: pressed, it's taken. Left only till there's another restart, for not even that could be noted: pressed today, the restart carries the older one through. It's noted first, or nothing's written"""
    def left(way, noted):
        p = halfway(over(way), "back")
        p.t += DAYS * 86400 + 1
        with wont(m.TUNE_FILE, p.file()) if noted else full(p):
            if noted:
                p.finish("left", "left")  # (as resume does when nothing else could be)
            else:
                p.resume()
        eq([p.given, p.doing, bool(read_note(p.store())[0]["doing"])], ["left", None, not noted])
        return p
    for noted in (True, False):
        p = left("both", noted)
        eq([p.press(), ruled(restarted(p))], [None, TAKEN], noted)
    p = left("today", False)
    with wont(p.store()):
        eq(p.press(), None)
    q = p.again()
    eq([q.values()[S], q.given], ["3", "answered"], "undone")
    p = left("both", False)
    was = photo(p)
    with wont(p.store()):
        eq([p.press(), photo(p), p.pressed], ["halfway", was, False])
    p = left("both", False)  # what the note says can't even be looked at: it had that one halfway
    there = p.values()
    p.store().rename(p.store().with_name("elsewhere"))
    p.store().mkdir()
    eq([p.press(), p.values(), p.pressed], ["halfway", there, False])
    p = left("wait", False)
    was = photo(p)
    eq([p.press(), photo(p)], ["halfway", was])
    # in silence, left or not, it isn't accepted
    for noted in (True, False):
        p = left("both", noted)
        SILENCES["both"](p)
        eq([says(p)[1], p.given], [[S], "left"], noted)


def unwritten(p, *keys):
    """The priority has nothing to say of them (it's another one by now, or the profile was made again): Optimize doesn't write them"""
    f = m.PROFILES_DIR / f"{p.a}.json"
    d = json.loads(f.read_text())
    d["presets"][GOAL]["files"] = [e for e in d["presets"][GOAL]["files"] if e["key"] not in keys]
    f.write_text(json.dumps(d))


@test
def one_that_optimize_doesnt_write():
    """The test's setting isn't in what Optimize writes. Pressing it says nothing of it: its answer isn't given way nor lost, it's seen to first, and after it its value is the one they answered. Nor is it one, with nothing halfway: it goes on being asked"""
    for do in DO:
        p = halfway(over(key=R), do)
        unwritten(p, R)
        assert R not in p.would()
        why = p.press()
        eq([why, p.given, p.values()[R]], [None if do == "back" else "proposal_changed", "answered", "3" if do == "back" else "2"], do)
        if why:
            eq([p.would().get(R), p.would()[S], p.press()], ["2" if do == "keep" else None, "3", None], "S isn't on offer after that: they see it, and press")
        q = restarted(p)
        eq([q.given, q.values()[R]], ["answered", "3" if do == "back" else "2"], do)
        # it can't be seen to
        p = halfway(over(key=R), do)
        unwritten(p, R)
        was = photo(p)
        with full(p):
            eq([p.press(), photo(p)], ["halfway", was], do)
    p = over(key=R)
    unwritten(p, R)
    eq([p.press(), p.pressed, p.given, p.values()[R], p.values()[S]], [None, False, None, "2", "2"])
    q = restarted(p)
    eq([q.given, q.unanswered(), R in (says(q)[0] or {})], [None, True, False], "nor taken in silence, nor put into what's recommended")
    eq([q.choice("back"), q.values()[R], q.values()[S]], [None, "3", "2"])
    # today: the file's another once it's written, and the answer that had begun can't be told from done
    p = halfway(over("today", R), "mine", begun=True)
    unwritten(p, R)
    eq(p.press(), None)
    eq(p.again().given, None, "it has to be answered again")


@test
def cut_at_any_place():
    """There's no plugin from any place on: seeing to the answer, right before Optimize writes, right after, or as it's noted. What's in the file by pressing it is never undone afterwards; and if it wasn't written, nobody's taken for having said so"""
    seen = set()
    for do in DO:
        for begun in (False, True) if do != "keep" else (False,):
            first = halfway(over(), do, begun)
            for f, _ in photo(first):
                f.with_name(f.name + NEW).unlink(missing_ok=True)  # (what couldn't be written, that's taken away as the plugin comes back)
            was, fresh = photo(first), copy.deepcopy(first)
            n = []
            with when(lambda *x: n.append(x)):
                first.press()
            for i in [*range(len(n)), "before", "after"]:
                p = as_in(fresh, was)
                HERE_ARE[p.a] = p
                real, wrote = m._commit, []

                def commit(*a, **k):
                    if i == "before":
                        raise Cut
                    out = real(*a, **k)
                    wrote.append(1)
                    if i == "after":
                        raise Cut
                    return out
                with contextlib.suppress(Cut), for_now(m, "_commit", commit), cut_at(i) if type(i) is int else contextlib.nullcontext():
                    p.press()
                q = restarted(p)
                seen.add((begun, bool(wrote), q.given))
                eq(q.doing, None, (do, begun, i))
                if wrote:
                    eq([q.values()[S], q.given in ("taken", None), S in (kept(q.theirs(), {}).get(GOAL) or {})], ["2", True, False], (do, begun, i))
                else:
                    assert q.given in (None, "answered"), (do, begun, i, q.given)
                    eq(q.values()[S], "3" if q.given and do == "back" else "2", (do, begun, i))
                if q.given is None:
                    eq([says(q)[1], says(q)[4]], [[S], []], (do, begun, i))
    assert {(False, True, None), (False, True, "taken"), (False, False, None), (False, False, "answered"), (True, False, None)} <= seen, seen


@test
def its_note_cant_be_told():
    """It couldn't be read for once, as the plugin came back: what's halfway isn't known, and today it's carried through over what they press then. It's read again first. Not yet: nothing's written. Damaged for good: nobody'll take it up, and it's followed"""
    def blind(way, do="back"):
        p = halfway(over(way), do)
        f = p.store()
        f.rename(f.with_name("elsewhere"))
        f.mkdir()
        q = p.again()
        eq([q.lost, q.doing], [True, None])
        return q

    def back(q):
        q.store().rmdir()
        q.store().with_name("elsewhere").rename(q.store())
    q = blind("today")
    eq(q.press(), None)
    back(q)
    eq(q.again().values()[S], "3", "undone")
    q = blind("both")
    there = q.values()
    eq([q.press(), q.values(), q.pressed], ["unread", there, False])
    back(q)
    eq([q.press(), q.lost, ruled(restarted(q))], [None, False, TAKEN])
    q = blind("both")
    back(q)
    with full(q):
        eq([q.press(), q.lost, q.doing["do"], q.values()], ["halfway", False, "back", there])
    p = halfway(over(), "back")
    p.store().write_text("{")
    q = p.again()
    eq([q.press(), q.values()[S], q.store().read_text()], [None, "2", "{"])
    SILENCES["the panel"](q)
    eq(says(q)[1], None, "they've asked for it by its name")
    q = q.again()
    SILENCES["the panel"](q)
    eq([q.values()[S], q.store().read_text()], ["2", "{"])
    # damaged as the plugin came back, and gone since: there's no note, nor anything to wait for
    p = halfway(over(), "back")
    p.store().write_text("{")
    q = p.again()
    q.store().unlink()
    eq([q.lost, q.press(), q.lost, q.x, q.values()[S]], [True, None, False, None, "2"])


@test
def somebody_elses_meanwhile():
    """The step isn't as it was left: it's the player's own by now, or has another value. The older answer isn't carried through over it, and Optimize respects whose it is, as ever"""
    for begun in (False, True):
        p = halfway(over(), "back", begun)
        own(p.a, S, "1")
        put_in_file(p, {S: "1", T: "1"})
        eq([p.press(), p.values(), p.given], [None, {S: "1", R: "3", T: "3"}, "the player's"], begun)
        q = restarted(p)
        eq([q.values()[S], kept(q.theirs(), {})[GOAL][S], q.given, q.doing], ["1", "1", "the player's", None], begun)
    # another value, and nobody's own: what they press now is newer than that too
    p = halfway(over(), "back")
    put_in_file(p, {S: "1"})
    eq([p.press(), ruled(restarted(p))], [None, TAKEN])
    p = halfway(over(), "back", begun=True)
    put_in_file(p, {S: "1"})
    eq([p.press(), p.values()[S], p.given], ["proposal_changed", "1", None])
    eq(restarted(p).values()[S], "1")


@test
def nothing_halfway():
    """CONTROL: with no test, one that's running, or one that's over and nobody's answered or they have, it's as in #165"""
    p = Pressed()
    p.play(2)
    eq([p.press(), p.values()[S], p.given], [None, "2", None])
    for before in (None, *DO):
        ends = []
        for way in ("today", "both"):
            p = over(way)
            if before:
                eq(p.choice(before), None)
            why = p.press()
            q = restarted(p)
            ends.append([why, q.values(), says(q), q.given, kept(q.theirs(), {})])
        eq(ends[1], ends[0], before)
    p = Pressed()
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.session(2)
    assert p.apply()
    eq([p.press(), p.pressed, p.given, p.x["state"]], [None, False, None, "applied"])
    assert learned(p) and HERE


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
