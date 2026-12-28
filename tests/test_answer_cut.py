"""An answer cut short: the plugin's gone between one file and the next, or one can't be written nor what was done put back (docs/design/b06/PENDING.md, "Cut short"). It's kept with its test what was being done, and it's looked at when there's plugin again. A bench: nothing here is in the plugin, nor connected.
Made-up games in a folder of the run's own. Usage: python3 tests/test_answer_cut.py"""
import contextlib
import copy
import hashlib
import json
import math
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import kept, limit, told, unread  # noqa: E402
from test_answers_learning import SAME, Told, tell  # noqa: E402
from test_late_answer import played, tune_unread  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq, updated  # noqa: E402
from test_plan_exit import saved  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from advisor import experiment  # noqa: E402
from watch_bench import B, GOAL, IO, R, S, T, m  # noqa: E402

TESTS, DO, DAYS = [], ("back", "keep", "mine"), 14
NEW = ".sweetspot-new"


def test(f):
    TESTS.append(f)
    return f


class Cut(BaseException):
    """There's no plugin any more: nothing it has catches it"""


def at(stage: str, f: Path, text: str):
    """Where it may be cut, or fail. The tests put theirs here"""


def put(f: Path, text: str):
    """The only way anything's written: what there is or what there'll be, never half. Not written: OSError"""
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_name(f.name + NEW)
    at("before", f, text)
    new.write_text(text[:len(text) // 2], newline="")
    at("half", f, text)
    new.write_text(text, newline="")
    at("ready", f, text)
    os.replace(new, f)
    at("after", f, text)


def print_of(f: Path) -> list | None:
    """Of a file nobody has written since: what it says, and which one it is. Put back by somebody to the letter, it's another"""
    if not f.exists():
        return None
    s = f.stat()
    return [hashlib.sha256(f.read_bytes()).hexdigest(), s.st_ino, s.st_mtime_ns]


def differences(was: dict, now: dict, keeps: bool) -> dict:
    """{field: [what it said, what it'll say]}, each in a list: an empty one is not being there. keeps: what's kept is noted in "gfx", so it has to be there though it said so already"""
    same = {"gfx": [[now["gfx"]]] * 2} if keeps else {}
    return same | {k: [[was[k]] if k in was else [], [now[k]] if k in now else []] for k in sorted({*was, *now}) if was.get(k) != now.get(k) or (k in was) != (k in now)}


def stands(diff: dict, gt: dict) -> str:
    """Of what's learned: "none" (there was nothing to note), "before", "after", or "other": it's gone on since, and it's nobody's to touch"""
    here = {k: [gt[k]] if k in gt else [] for k in diff}
    return "none" if not diff else "after" if all(here[k] == b for k, (_, b) in diff.items()) else "before" if all(here[k] == a for k, (a, _) in diff.items()) else "other"


NOTED = ("x", "before", "given", "doing", "notes", "answers", "rows")  # a note's fields: all of them, and no other
GIVEN = ("answered", "changed", "the player's", "the game's", "left", "taken")  # (taken: by pressing Optimize, tests/test_silent_accept.py)
TOUCHES = ("gfx", "watts", "raised", "lowered", "spent", "dir", "new", "unspent", "mirrors", "check", "votes")  # what an answer may change of what's learned


def plain(v) -> bool:
    """What a setting may say: in some files, yes or no too"""
    return isinstance(v, (str, bool)) or experiment._time(v)


def names(v) -> bool:
    return isinstance(v, list) and all(isinstance(k, str) for k in v)


def sound_step(y, x: dict) -> bool:
    """What was being done of an answer (doing), against its test. It's what'll be written: a field that isn't one an answer changes, or isn't what's kept there, and none of it is taken"""
    if not isinstance(y, dict) or not {"do", "at", "learned", "print"} <= {*y} <= {"do", "at", "learned", "print", "undo"}:
        return False
    if y["do"] not in DO or not experiment._time(y["at"]) or "undo" in y and y["undo"] not in ("elsewhere", "unsure", "unwritten"):
        return False
    f, own_ = y["print"], [k for k in x["exp"]["keys"]]
    if f is None and y["do"] == "back" or f is not None and (y["do"] == "keep" or not isinstance(f, list) or len(f) != 3 or not isinstance(f[0], str) or not re.fullmatch("[0-9a-f]{64}", f[0]) or any(type(n) is not int for n in f[1:])):
        return False
    if not isinstance(y["learned"], dict) or not {*y["learned"]} <= {*TOUCHES}:
        return False
    for k, v in y["learned"].items():
        if not isinstance(v, list) or len(v) != 2 or any(not isinstance(e, list) or len(e) > 1 or e and e[0] and not m._ENTRY[k](e[0]) for e in v) or v[0] == v[1] and (k, y["do"]) != ("gfx", "keep"):
            return False
    return y["do"] != "keep" or all(m._same_value(y["learned"]["gfx"][1][0][k], x["exp"]["to"]) for k in own_)


def sound_known(n) -> bool:
    """What's known in one way of playing, as gains.conclude leaves it: with what was known of another version ("before") and what's only a hint, if there's any"""
    def steps(v):
        return isinstance(v, dict) and all(isinstance(s, dict) and all(isinstance(e, dict) for e in s.values()) for s in v.values())
    hints = n.get("hints", {"build": None, "keys": {}})
    return {"build", "keys", "seen"} <= {*n} <= {"build", "keys", "seen", "before", "hints"} and steps(n["keys"]) and steps(n.get("before", {})) and {*hints} == {"build", "keys"} and steps(hints["keys"]) \
        and all(b is None or plain(b) for b in (n["build"], hints["build"])) and isinstance(n["seen"], dict) and all(isinstance(e, str) for e in n["seen"].values())


def sealed(d: dict) -> dict:
    """With its seal, of all it says: one that's well formed and isn't what was kept (a part of what's learned that's missing) can't be told by its shape"""
    d = {k: d[k] for k in d if k != "seal"}
    return {**d, "seal": hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()}


def sound_note(d) -> bool:
    """All of a note is as it's kept, and its parts agree: only then is any of it taken. The test by experiment.read, that judges it again: one it'd mend, or leave only the way back of, isn't what was kept"""
    if not isinstance(d, dict) or {*d} != {*NOTED, "seal"} or d["seal"] != sealed(d)["seal"]:
        return False
    x, was = d["x"], d["before"]
    if experiment.read(x) != x or x is None or x["state"] == "offered":
        return False
    there = x["state"] == "applied" or x["state"] == "ended" and x["end"]["applied"]
    if was is not None and not (isinstance(was, dict) and all(plain(v) for v in was.values())) or there and not (was and all(m._same_value(was[k], v) for k, v in x["reference"].items())):
        return False
    if d["given"] is not None and (d["given"] not in GIVEN or not there or x["state"] != "ended" or d["doing"] is not None):
        return False
    if d["doing"] is not None and (not there or x["state"] != "ended" or not sound_step(d["doing"], x)):
        return False
    return isinstance(d["notes"], dict) and all(sound_known(n) for n in d["notes"].values()) \
        and isinstance(d["answers"], list) and all(isinstance(a, dict) and {*a} == {*SAME} and names(a["keys"]) and a["key"] in a["keys"] and a["dir"] in ("up", "down") and plain(a["from"]) and plain(a["to"])
                                                   and all(isinstance(a[k], str) for k in ("context", "print", "key")) for a in d["answers"]) \
        and isinstance(d["rows"], list) and all(isinstance(q, dict) and isinstance(q["key"], str) and names(q["also"]) for q in d["rows"])


def can_be_read(d) -> bool:
    try:
        return sound_note(d)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError, RecursionError):
        return False


def read_note(f: Path) -> tuple:
    """→ (the note, whether there's one that can't be taken). It never raises"""
    if not told(lambda: [os.path.lexists(f)])[0]:
        return None, False
    try:
        d = json.loads(f.read_text())
    except (OSError, ValueError, RecursionError):
        return None, True
    return (d, False) if can_be_read(d) else (None, True)


class Kept(Told):
    """Its test, what there was before, what it gave and how it was answered are in one file, changed in one go. doing: an answer being carried out, noted before anything's written.
    What's learned is written first and the settings last: if it's there, it had begun; if it isn't, nothing of it was written."""
    x = before = given = doing = None
    lost = False

    @property
    def held(self):
        return experiment.holds_learning(self.x) or bool(self.doing)

    @held.setter
    def held(self, _):
        pass

    def store(self) -> Path:
        return m.TUNE_FILE.with_name(f"bench-test-{self.a}.json")

    def theirs(self) -> Path:
        return m.OVERRIDES_DIR / f"{self.a}.json"

    def save(self) -> bool:
        """Never one that couldn't be read back: what it was doing would be left halfway for good"""
        d = sealed(saved({**{k: getattr(self, k) for k in NOTED if k != "rows"}, "rows": self.game["rows"]}))
        if not can_be_read(d):
            return False
        try:
            put(self.store(), json.dumps(d))
            return True
        except OSError:
            return False

    def again(self) -> "Kept":
        """There's plugin again, and all it knows of the test is what was kept"""
        q = copy.copy(self)
        q.x = q.given = q.doing = q.before = q.o = q.rows = None
        q.notes, q.answers, q.game = {}, [], {"rows": []}
        q.limit = ((m._get_last(q.a) or {}).get("steam") or {}).get("watts")
        q.t += 60
        d, q.lost = read_note(q.store())
        if q.lost:
            return q  # (nothing is touched: not the note, nor what may have been left halfway)
        for k in NOTED if d else ():
            if k == "rows":
                q.game = {"rows": d[k]}
            else:
                setattr(q, k, d[k])
        for f in (q.store(), m.TUNE_FILE, q.file(), q.theirs()):  # (only its own, by its whole name)
            with contextlib.suppress(OSError):
                f.with_name(f.name + NEW).unlink(missing_ok=True)
        q.resume()
        return q

    def session(self, n=1):
        self.resume()
        if self.x is None:
            self.t += 3600 * n
            self.play(n)  # (there's no test, or none that can be told)
        else:
            super().session(n)

    def apply(self) -> bool:
        return self.x is not None and super().apply()

    def play(self, n=1):
        if self.given or self.doing:
            self.resume()
        return super().play(n)

    def accept(self, x, place="the harbour"):
        if self.lost:
            return "unread"  # (it'd be written over)
        if self.doing and self.resume() and self.doing:
            return "unknown"  # one test at a time: that one isn't over
        was = self.x, self.given
        why = super().accept(x, place)
        if why is None and not self.save():  # (or the one before would come back with its answer)
            self.x, self.given = was
            return "unwritten"
        return why

    # what's being done, against what there is

    def entry_now(self) -> dict:
        return (kept(m.TUNE_FILE, {}).get(str(self.a)) or {}).get(HERE) or {}

    def note_learned(self, i: int):
        """The noted fields, and no others, of this game's, played like this. i: 1, as they'll be; 0, as they were"""
        d = kept(m.TUNE_FILE, {})
        gt = d.setdefault(str(self.a), {}).setdefault(HERE, {})
        for k, v in self.doing["learned"].items():
            gt.pop(k, None)
            if v[i]:
                gt[k] = v[i][0]
        put(m.TUNE_FILE, json.dumps(d))

    def set_done(self) -> bool:
        """Whether the last part is as it should be: the settings, or whose they are"""
        if self.doing["do"] == "back":
            return self.is_back(self.values())
        if self.doing["do"] == "mine":
            o = kept(self.theirs(), {}).get(GOAL) or {}
            return all(k in o and m._same_value(o[k], self.x["exp"]["to"]) for k in self.x["exp"]["keys"])
        return True

    def last_file(self, do: str) -> Path | None:
        return {"back": self.file(), "mine": self.theirs()}.get(do)

    def set_it(self):
        e = self.x["exp"]
        if self.doing["do"] == "back":
            raw = self.file().read_bytes().decode()
            text = raw.replace("\r\n", "\n")
            for k, v in self.x["reference"].items():
                text = IO["ini"][1](text, k, v)
            put(self.file(), text.replace("\n", "\r\n") if "\r\n" in raw else text)  # (its line ends, as the plugin keeps them)
        else:
            o = kept(self.theirs(), {})
            o[GOAL] = {**(o.get(GOAL) or {}), **{k: e["to"] for k in e["keys"]}}
            put(self.theirs(), json.dumps(o))

    def finish(self, given: str | None, why: str | None) -> str | None:
        """It's over, or as if it had never been answered (given: None)"""
        was = self.doing
        self.given, self.doing = given, None
        if self.save():
            return why
        self.given, self.doing = None, was
        return "halfway"

    def back_out(self, why: str) -> str | None:
        """What was done of it is put back, and it's there to be answered again. It can't be: it stays noted, and it's looked at later. That it's being put back is noted first: from then on, what's learned being as before doesn't say that nothing had been written"""
        try:
            if stands(self.doing["learned"], self.entry_now()) == "after":
                if not self.doing.get("undo"):
                    self.doing = {**self.doing, "undo": why}
                    if not self.save():
                        del self.doing["undo"]
                        return "halfway"
                self.note_learned(0)
        except (OSError, ValueError):
            return "halfway"
        return self.finish(None, why)

    def resume(self) -> str | None:
        """What was being done, carried through or put back, by how it all is right now → None: nothing's left to do. Else why not (refused's), or "halfway": it couldn't be written nor put back, "unsure": somebody wrote there meanwhile and it can't be told whether after us.
        While it's left noted it holds learning, so it isn't for ever: then it's left as it is, and nothing more is done of it"""
        if not self.doing:
            return None
        why = self.carried()
        if not self.doing:
            return why
        if self.t < self.doing["at"]:  # (a clock that went back is the one to count from, after a restart too)
            self.doing["at"] = self.t
            self.save()
        if self.t - self.doing["at"] <= DAYS * 86400:
            return why
        self.finish("left", "left")
        self.given, self.doing = "left", None  # (kept, or only till there's another restart)
        return "left"

    def carried(self) -> str | None:
        y = self.doing
        gt = told(self.entry_now)
        done = told(self.set_done)
        if gt is None or done is None:
            return "unread"
        if y.get("undo"):
            return self.back_out(y["undo"])
        how = stands(y["learned"], gt)
        if y["do"] == "keep" and how == "other":
            return self.finish("changed", "changed")
        if done and how != "before":
            return self.finish("answered", None)
        why = self.refused(y["do"])
        if self.given:
            return self.finish(self.given, why)  # somebody else's by now: no setting's written. What's learned by then came of the answer, and it's still so
        if why in ("owner", "unread"):
            return why
        if why:
            return self.back_out(why)
        if not done and how != "before" and print_of(self.last_file(y["do"])) != y["print"]:
            return self.back_out("unsure")
        try:
            if how == "before":
                self.note_learned(1)
            if not done:
                self.set_it()
        except (OSError, ValueError):
            return self.back_out("unwritten")
        return self.finish("answered", None)

    def choice(self, do: str) -> str | None:
        if self.lost:
            return "unread"
        if self.x is None:
            return "nothing"
        if self.doing:
            was = self.doing
            if do != was["do"] and told(self.nothing_begun):  # they've thought better of it, in time
                if (why := self.finish(None, None)):
                    return why
            else:
                why = self.resume()
                if self.doing:
                    return why
                if self.given:
                    return None if self.given == "answered" and was["do"] == do else self.given
        if self.given:
            return self.given
        if self.x["state"] == "ended":
            self.notes = saved(experiment.remember(self.notes, self.x))
            self.answers = saved(tell(self.answers, self.x))
        if (why := self.refused(do)):
            if self.given:
                self.save()  # (why it won't be followed, whatever they put there later)
            return why
        gt, f = self.entry_now(), self.last_file(do)
        self.doing = saved({"do": do, "at": self.t, "learned": differences(gt, self.learned(do, gt), do == "keep"), "print": f and print_of(f)})
        if not self.save():
            self.doing = None
            return "unwritten"
        return self.resume()

    def nothing_begun(self) -> bool:
        how = stands(self.doing["learned"], self.entry_now())
        f = self.last_file(self.doing["do"])
        return how == "before" or how == "none" and not self.set_done() and print_of(f) == self.doing["print"]


# the bench's own

@contextlib.contextmanager
def away(p):
    """Its file isn't there for once, and then it's the same one"""
    f = p.file()
    f.rename(f.with_name("elsewhere"))
    try:
        yield
    finally:
        f.with_name("elsewhere").rename(f)


@contextlib.contextmanager
def when(f):
    """f(stage, file, text) at each place where it may be cut"""
    global at
    real, at = at, f
    try:
        yield
    finally:
        at = real


def writes(p, do) -> list:
    out = []
    with when(lambda stage, f, _: out.append((stage, f))):
        why = p.choice(do)
    return [why, out]


def cut_at(n: int):
    """There's no plugin from the nth place on"""
    seen = []

    def f(stage, *_):
        seen.append(stage)
        if len(seen) == n + 1:
            raise Cut
    return when(f)


def wont(*files):
    """They can't be written, however many times. A number: only from that time on"""
    n = {}

    def f(stage, path, _):
        if stage == "half":
            for q in files:
                q, first = q if isinstance(q, tuple) else (q, 0)
                if q == path:
                    n[q] = n.get(q, 0) + 1
                    if n[q] > first:
                        raise OSError("no room")
    return when(f)


def over(key=R, pair=False):
    """A test that's over, with its change in the file, kept, and not answered. S: the very step that was waiting"""
    p = Kept()
    if pair:
        f = m.PROFILES_DIR / f"{p.a}.json"
        d = json.loads(f.read_text())
        for e in d["presets"][GOAL]["files"]:
            if e["key"] in (S, R):
                e["label"] = "Same"
        f.write_text(json.dumps(d))
        p.optimize()
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": key, "dir": "down"})), None)
    p.run()
    eq([p.x["state"], p.held, {p.values()[k] for k in p.x["exp"]["keys"]}], ["ended", False, {"2"}])
    assert p.save()
    return p


CASES = {"alone": lambda: over(), "the one waiting": lambda: over(S), "two that go together": lambda: over(S, True)}


def files(p) -> list:
    return [p.file(), m.TUNE_FILE, p.theirs(), p.store()]


def photo(p) -> list:
    return [(f, f.read_bytes() if f.exists() else None) for f in files(p)]


def as_in(p, was) -> Kept:
    """The very same moment again"""
    for f, b in was:
        f.unlink(missing_ok=True) if b is None else f.write_bytes(b)
        assert not f.with_name(f.name + NEW).exists()
    return copy.deepcopy(p)


def all_of_it(p) -> list:
    return [p.values(), (kept(m.TUNE_FILE, {}).get(str(p.a)) or {}).get(HERE), kept(p.theirs(), {}), p.given, p.doing, p.answers, p.notes, p.held]


def untouched(p, was):
    """As if it had never been answered"""
    eq([p.given, p.doing, p.held], [None, None, False])
    eq([says(b) for _, b in photo(p)[:3]], [says(b) for _, b in was[:3]])


def says(b: bytes | None):
    """The game's file, to the letter. The plugin's own, whatever order it's in"""
    return json.loads(b) if b and b[:1] == b"{" else b


def nothing_more(p, msg=""):
    """Neither by itself, nor after another restart, nor answered again, is anything written"""
    was, given = all_of_it(p), p.given
    seen = []
    with when(lambda *a: seen.append(a)):
        eq(p.resume(), None, msg)
        q = p.again()
        eq([q.choice(do) for do in DO], [given] * 3, msg)
    eq([seen, all_of_it(q)], [[], was], msg)


@test
def as_answered_in_one_go():
    """CONTROL: with nothing in the way, the three answers leave the settings, what's learned and whose they are as the bench of answering late does"""
    for name, make in CASES.items():
        p = make()
        was = photo(p)
        for do in DO:
            p = as_in(p, was)
            eq(super(Kept, p).choice(do), None)
            there = all_of_it(p)[:3]
            q = as_in(p, was)
            q.given = None
            eq([q.choice(do), all_of_it(q)[:3], q.given], [None, there, "answered"], (name, do))
            nothing_more(q, (name, do))
            p.given = None


@test
def cut_anywhere():
    """There's no plugin from any place on, of any write. Back again it's either as if it had never been answered, and it can be, or all of it is done: and both end as in one go"""
    for name, make in CASES.items():
        p = make()
        was = photo(p)
        for do in DO:
            q = as_in(p, was)
            why, places = writes(q, do)
            eq(why, None)
            whole, ends = all_of_it(q), set()
            assert len(places) in (8, 12, 16), places
            for n in range(len(places)):
                q = as_in(p, was)
                try:
                    with cut_at(n):
                        q.choice(do)
                    raise AssertionError("it wasn't cut")
                except Cut:
                    pass
                q = q.again()
                assert not any(f.with_name(f.name + NEW).exists() for f in files(q)), "nothing's left lying about"
                eq(q.held, False, (name, do, places[n]))
                ends.add(q.given)
                if q.given is None:
                    untouched(q, was)
                    eq(q.choice(do), None, (name, do, places[n]))
                eq(all_of_it(q), whole, (name, do, places[n]))
                nothing_more(q, (name, do, places[n]))
            eq(ends, {None, "answered"}, "both were seen")


@test
def cut_twice():
    """And it's cut again while it's being put right, at any place"""
    p = over(S, True)
    was = photo(p)
    for do in DO:
        q = as_in(p, was)
        n = len(writes(q, do)[1])
        whole = all_of_it(q)
        for first in range(4, n):
            for then in range(n):
                q = as_in(p, was)
                with contextlib.suppress(Cut), cut_at(first):
                    q.choice(do)
                try:
                    with cut_at(then):
                        q.again()
                    done = True
                except Cut:
                    done = False
                q = q.again()
                eq(q.given or done, "answered" if q.given else False, (do, first, then))
                eq(all_of_it(q), whole, (do, first, then))


@test
def it_goes_on_the_same():
    """Two sessions later, what's waiting and what's learned are as with no cut: the step that was answered doesn't come back, and what waited goes on"""
    for key, do in ((S, "back"), (R, "back"), (R, "keep"), (S, "mine")):
        ends = []
        for n in (None, 5, 8, 11):
            p = over(key)
            if n is None:
                eq(p.choice(do), None)
            else:
                with contextlib.suppress(Cut), cut_at(n):
                    p.choice(do)
                p = p.again()
                eq(p.given, "answered")
            p.play(2)
            ends.append([p.waiting(), p.entry().get("gfx"), p.entry().get("new"), p.entry().get("dir"), [(a["key"], a["from"], a["to"]) for a in p.answers]])
        assert all(e == ends[0] for e in ends), (key, do, ends)
        if do == "back":
            assert (S in ends[0][0]) == (key != S), ends[0]


@test
def put_back_at_once():
    """The settings can't be written, or whose they are: what's learned is put back in the same turn, and any answer may be given"""
    for do, f in (("back", 0), ("mine", 2)):
        for then in DO:
            p = over(S)
            was = photo(p)
            with wont(files(p)[f]):
                eq(p.choice(do), "unwritten")
            untouched(p, was)
            untouched(p.again(), was)
            eq([p.choice(then), p.given], [None, "answered"])
    # nor can it be noted what's going to be done: nothing's begun
    p = over(S)
    was = photo(p)
    with wont(p.store()):
        eq([p.choice(do) for do in DO], ["unwritten"] * 3)
    eq(photo(p), was)


@test
def it_cant_be_put_back():
    """Nor can what's learned be put back: it stays noted, and learning waits. When it can be, it's put back, by itself or after a restart, and it's asked again; answered again, the same or another, that's what's done, and once"""
    for do, f in (("back", 0), ("mine", 2)):
        for then in ("same", "keep", "session", "restart", "still can't"):
            p = over(S)
            was = photo(p)
            wholes = {}
            for d in {do, "keep"}:
                q = as_in(p, was)
                eq(q.choice(d), None)
                wholes[d] = all_of_it(q)
            p = as_in(p, was)
            with wont(files(p)[f], (m.TUNE_FILE, 1)):
                eq([p.choice(do), p.given, p.held], ["halfway", None, True])
                before = photo(p)
                if then == "still can't":
                    with wont(files(p)[f], m.TUNE_FILE):
                        q = p.again()
                        eq([q.given, q.held, photo(q)[:3], q.choice(do)], [None, True, before[:3], "halfway"])
            if then in ("session", "restart", "still can't"):
                if then == "session":
                    p.resume()
                else:
                    p = p.again()
                untouched(p, was)
            last = "keep" if then == "keep" else do
            eq(p.choice(last), None)
            eq(all_of_it(p), wholes[last], (do, then))
            nothing_more(p, (do, then))


@test
def another_answer_too_late():
    """Part of it is written, and they answer something else: the first one is carried through"""
    for first, then in (("back", "keep"), ("mine", "back")):
        p = over(S)
        with contextlib.suppress(Cut), cut_at(8):
            p.choice(first)
        eq([p.choice(then), p.given, p.values()[S], bool(kept(p.theirs(), {}).get(GOAL))], ["answered", "answered", "3" if first == "back" else "2", first == "mine"])


@test
def its_last_note_cant_be_written():
    """All of it is done but saying so. It isn't done again, and what somebody changes later stays"""
    p = over(S)
    with wont((p.store(), 1)):
        eq([p.choice("back"), p.held, p.values()[S]], ["halfway", True, "3"])
    q = p.again()
    eq([q.given, q.held], ["answered", False])
    nothing_more(q)


@test
def never_put_back():
    """It can't be written nor put back, today nor ever: after 14 days learning is free all the same, and no answer's followed. A clock that goes back doesn't make it longer than from then on"""
    for which in ("what's learned", "its note"):
        p = over(S)
        bad = [p.file(), (m.TUNE_FILE, 1)] if which == "what's learned" else [(p.store(), 1)]
        with wont(*bad):
            eq([p.choice("back"), p.held], ["halfway", True], which)
        with wont(p.file(), m.TUNE_FILE, *([p.store()] if which == "its note" else [])):
            p.t -= 90 * 86400
            eq([p.resume(), p.held], ["halfway", True], which)
            if which == "what's learned":
                eq(kept(p.store(), {})["doing"]["at"], p.t, "kept, for the next restart")
            p.t += DAYS * 86400
            eq([p.resume(), p.held], ["halfway", True], which)
            was = all_of_it(p)[:3]
            p.t += 1
            eq([p.resume(), p.held, all_of_it(p)[:3], p.choice("back"), p.choice("keep")], ["left", False, was, "left", "left"], which)
        if which == "what's learned":
            eq([p.again().given, all_of_it(p)[:3]], ["left", was])


PLACES = {"nothing begun": 4, "learned": 8, "all but saying so": 12}


def cut_and(do, n, change, key=S, pair=False):
    p = over(key, pair)
    with contextlib.suppress(Cut), cut_at(n):
        p.choice(do)
    assert kept(p.store(), {})["doing"], "it was being done"
    change(p)
    was = all_of_it(p)
    return p.again(), was


def put_in_file(p, moves):
    f = p.file()
    text = f.read_text()
    for k, v in moves.items():
        text = IO["ini"][1](text, k, v)
    f.write_text(text)


@test
def somebody_elses_since():
    """With no plugin somebody changes one of its keys, or takes it, alone or of two that go together: it's as they have it, no setting is written, and it's closed"""
    for pair in (False, True):
        keys = (S, R) if pair else (S,)
        for do in ("back", "mine"):
            for name, n in PLACES.items():
                for change in (lambda p, k: put_in_file(p, {k: "1"}), lambda p, k: own(p.a, k, "1"), lambda p, k: by_the_game(p.a, k)):
                    q, was = cut_and(do, n, lambda p: change(p, keys[-1]), S, pair)
                    eq([q.values(), kept(q.theirs(), {}), q.doing, q.held], [was[0], was[2], None, False], (pair, do, name))
                    assert q.given, (pair, do, name)
                    nothing_more(q, (pair, do, name))
                    if name == "nothing begun":
                        eq(all_of_it(q)[1], was[1], "and nothing's noted either")
    for n, given in ((4, "changed"), (8, "answered")):  # kept: noted or not, what they put stays
        q, was = cut_and("keep", n, lambda p: put_in_file(p, {S: "1"}))
        eq([q.values(), q.given, q.held, all_of_it(q)[1]], [was[0], given, False, was[1]])


THERE_AGAIN = (("back", lambda p: put_in_file(p, {S: "2"})), ("back", lambda p: put_in_file(p, {S: "2", T: "1"})), ("mine", lambda p: B.run(m.Plugin().clear_overrides(p.a, GOAL))))


@test
def its_value_put_there_again():
    """All was done but saying so, and somebody puts the test's value there again, though the file's to the letter as before, or takes back what was theirs. It can't be told from never having been written: it isn't written over, and it's asked again. What's learned is as before"""
    for do, change in THERE_AGAIN:
        p = over(S)
        learned = all_of_it(p)[1]
        with contextlib.suppress(Cut), cut_at(12):
            p.choice(do)
        change(p)
        there = [p.values(), kept(p.theirs(), {})]
        q = p.again()
        eq([q.values(), kept(q.theirs(), {}), all_of_it(q)[1], q.given, q.held], [*there, learned, None, False], do)
        eq([q.choice("keep"), q.values()[S]], [None, "2"])


@test
def somebody_elses_and_cut_again():
    """The same, and it's cut again at each place while it's being put back, or that can't be written: their change isn't written over by any of the tries"""
    for do, change in THERE_AGAIN:
        p = over(S)
        learned = all_of_it(p)[1]
        with contextlib.suppress(Cut), cut_at(12):
            p.choice(do)
        change(p)
        there, was, seen = [p.values(), kept(p.theirs(), {})], photo(p), []
        times = {f: f.stat() for f, b in was if b is not None}

        def back_there(p=p, was=was, times=times):
            for f, b in was:
                f.unlink(missing_ok=True) if b is None else f.write_bytes(b)
                if f in times:
                    os.utime(f, ns=(times[f].st_atime_ns, times[f].st_mtime_ns))
            return copy.deepcopy(p)
        with when(lambda *a: seen.append(a)):
            back_there().again()
        eq(len(seen), 12, "that it's being put back, what's learned, and that it's over")
        for n in range(len(seen)):
            q = back_there()
            with contextlib.suppress(Cut), cut_at(n):
                q.again()
            q = q.again()
            eq([q.values(), kept(q.theirs(), {}), all_of_it(q)[1], q.given, q.held], [*there, learned, None, False], (do, n))
        for bad in ((p.store(), 0), (p.store(), 1), (m.TUNE_FILE, 0)):
            q = back_there()
            with wont(bad):
                q = q.again()
                eq([q.held, q.values(), kept(q.theirs(), {})], [True, *there], (do, bad))
            q = q.again()
            eq([q.values(), kept(q.theirs(), {}), all_of_it(q)[1], q.given, q.held], [*there, learned, None, False], (do, bad))


@test
def something_else_since():
    """Not of its keys: another setting, another game's learned, another priority's own, another limit or build. It's all there, and the answer's carried through. What's written is only its own keys, and not the file as it was"""
    def another_game(p):
        d = json.loads(m.TUNE_FILE.read_text())
        d["1"] = {HERE: {"gfx": {"a": "1"}}}
        d[str(p.a)]["elsewhere"] = {"gfx": {S: "0"}}
        d[str(p.a)][HERE]["seen_by"] = "somebody"
        m.TUNE_FILE.write_text(json.dumps(d))
    changes = {"another game": another_game, "another priority": lambda p: B.run(m.Plugin().set_override(p.a, "bateria", S, "0")), "limit": limit, "build": lambda p: updated(p.a)}
    for do in DO:
        for name, change in changes.items():
            for n in (4, 8):
                q, was = cut_and(do, n, change)
                again = do == "mine" and name == "another priority" and n == 8  # (the very file it was going to write)
                eq(q.given, None if again else "answered", (do, name, n))
                if again:
                    eq(q.choice(do), None)
                eq(q.values()[S], "3" if do == "back" else "2", (do, name, n))
                if name == "another game":
                    d = kept(m.TUNE_FILE, {})
                    eq([d["1"], d[str(q.a)]["elsewhere"], d[str(q.a)][HERE]["seen_by"]], [{HERE: {"gfx": {"a": "1"}}}, {"gfx": {S: "0"}}, "somebody"])
                if name == "another priority":
                    eq(kept(q.theirs(), {})["bateria"], {S: "0"})
                nothing_more(q, (do, name, n))
    # in the game's own file: nothing begun, it's told apart; begun, it's asked again. The other setting is theirs in both
    for n, given in ((4, "answered"), (8, None)):
        q, was = cut_and("back", n, lambda p: put_in_file(p, {T: "1"}))
        eq([q.values()[T], q.given, q.held], ["1", given, False])
        if given is None:
            eq([q.values()[S], q.choice("back")], ["2", None])
        eq([q.values()[S], q.values()[T]], ["3", "1"])


@test
def learned_went_on():
    """What's learned was started over, or it's gone on by itself: it isn't touched. The rest of the answer is"""
    for do in ("back", "mine"):
        for n in (4, 8, 12):
            for new in ({}, {"gfx": {T: "2"}, "new": [T], "dir": "down", "votes": [1]}):
                def change(p, new=new):
                    d = json.loads(m.TUNE_FILE.read_text())
                    d[str(p.a)][HERE] = new
                    m.TUNE_FILE.write_text(json.dumps(d))
                q, was = cut_and(do, n, change)
                eq([all_of_it(q)[1], q.given, q.held, q.values()[S]], [new, "answered", False, "3" if do == "back" else "2"], (do, n, new))
    q, was = cut_and("keep", 4, lambda p: m.TUNE_FILE.write_text("{}"))
    eq([kept(m.TUNE_FILE, {}), q.given, q.held], [{}, "changed", False])


@test
def why_not_is_kept():
    """An answer that isn't followed, for one of its keys is another's by now. After a restart it still isn't, though the test's value is there again: it was somebody else who put it"""
    for do in DO:
        p = over(S)
        put_in_file(p, {S: "1"})
        eq(p.choice(do), "changed")
        q = p.again()
        put_in_file(q, {S: "2"})
        was = all_of_it(q)
        eq([[q.choice(d) for d in DO], all_of_it(q)], [["changed"] * 3, was], do)


@test
def optimize_since():
    """Optimize pressed with it half done: what it wrote stays, and there's an end to it"""
    for do in DO:
        for n in (4, 8):
            p = over(S)
            with contextlib.suppress(Cut), cut_at(n):
                p.choice(do)
            p.optimize()
            there = p.values()
            q = p.again()
            if q.given is None:
                eq(q.held, False)
                eq(q.choice("back"), None)
                continue
            eq([q.held, q.values()], [False, there if do != "back" else {**there, S: "3"}], (do, n))
            nothing_more(q)


@test
def another_answer_in_time():
    """Nothing had been written, and it can't go on yet. They answer something else: that's what's done, and the first one doesn't come back after a restart"""
    for first, then in (("mine", "back"), ("back", "keep"), ("keep", "mine")):
        p = over(S)
        with contextlib.suppress(Cut), cut_at(4):
            p.choice(first)
        eq([p.choice(then), p.given], [None, "answered"])
        whole = all_of_it(p)
        eq(p.values()[S], "3" if then == "back" else "2")
        eq(bool((kept(p.theirs(), {}).get(GOAL) or {})), then == "mine")
        eq(all_of_it(p.again()), whole)
        # and if the new one can't be followed, neither is the first
        p = over(S)
        with contextlib.suppress(Cut), cut_at(4):
            p.choice(first)
        was = photo(p)[:3]
        with played(p, target=40):
            eq(p.choice(then), "elsewhere")
        q = p.again()
        eq([photo(q)[:3], q.given, q.held], [was, None, False])


@test
def it_cant_be_told_yet():
    """Back again, something can't be read for once: nothing's written, learning waits, and it's done when it can be. Not for ever"""
    for what in ("owner", "record", "file", "tune"):
        for n in (4, 8):
            p = over(S)
            with contextlib.suppress(Cut), cut_at(n):
                p.choice("back")
            with away(p) if what == "file" else tune_unread() if what == "tune" else unread(p, what):
                was = photo(p)
                q = p.again()
                eq([photo(q), q.given, q.held, q.choice("back") in ("owner", "unread")], [was, None, True, True], (what, n))
                r_ = copy.copy(q)
                r_.t += (DAYS + 1) * 86400
                if n == 4:
                    eq([r_.resume(), r_.held, photo(r_)[:3], r_.choice("back"), kept(r_.store(), {})["given"]], ["left", False, was[:3], "left", "left"], what)
                    q.store().write_bytes(was[3][1])
            q.resume()
            eq([q.given, q.held, q.values()[S]], ["answered", False, "3"], (what, n))


@test
def what_was_kept_cant_be_told_yet():
    """The same with an answer that's only noted as learned: not being able to read it isn't its having been started over"""
    for n in (4, 8):
        p = over(S)
        with contextlib.suppress(Cut), cut_at(n):
            p.choice("keep")
        with tune_unread():
            q = p.again()
            eq([q.given, q.held, q.choice("keep")], [None, True, "unread"], n)
        eq([q.choice("keep"), q.given, q.entry()["gfx"][S], q.held], [None, "answered", "2", False], n)


@test
def played_another_way_since():
    """Back again, it's played another way: what was begun is put back, learning is free, and it's asked again in its own"""
    for do in ("back", "mine"):
        for n in (4, 8):
            p = over(S)
            was = photo(p)
            with contextlib.suppress(Cut), cut_at(n):
                p.choice(do)
            with played(p, target=40):
                q = p.again()
                untouched(q, was)
                eq(q.choice(do), "elsewhere")
            eq([q.choice(do), q.given], [None, "answered"], (do, n))


@test
def another_test_waits():
    """While one's half done there's no other: nor learning, nor a new test. Once it's through, there may be"""
    p = over(R)
    x = p.x
    with contextlib.suppress(Cut), cut_at(4):
        p.choice("back")
    with unread(p, "owner"):
        q = p.again()
        eq([q.accept(x), q.x, q.held], ["unknown", x, True])
    q.play(2)
    eq([q.given, q.values()[R], q.held], ["answered", "3", False])


@test
def nothing_is_learned_meanwhile():
    """Half done and it can't be put back: the sessions played till then teach nothing. Done, they do"""
    p = over(S)
    with wont(p.file(), (m.TUNE_FILE, 1)):
        eq(p.choice("back"), "halfway")
        was = all_of_it(p)[1]
        p.play(3)
        eq([all_of_it(p)[1], p.held], [was, True])
    p.resume()
    eq([p.given, p.values()[S], p.held], [None, "2", False], "it's put back, and it's asked again")
    eq([p.choice("back"), p.values()[S]], [None, "3"])
    was = all_of_it(p)[1]
    p.play(2)
    assert all_of_it(p)[1] != was, "and by now it's learning again"


@test
def another_test_is_kept():
    """The next test takes the place of the one that was answered, in what's kept too: after a restart it's the one there is. If it can't be kept, it isn't accepted"""
    p = over(R)
    eq(p.choice("back"), None)
    p.play(2)
    y = p.ask({"kind": "gfx", "key": S, "dir": "down"})
    with wont(p.store()):
        eq([p.accept(y), p.given, p.x["exp"]["key"]], ["unwritten", "answered", R])
    eq(p.accept(y), None)
    q = p.again()
    eq([q.given, q.x["exp"]["key"], q.x["state"], q.held], [None, S, "accepted", True])


@test
def its_line_ends():
    """A file with Windows line ends keeps them, and only its own keys change"""
    p = over(S)
    f = p.file()
    f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    was = f.read_bytes()
    eq(p.choice("back"), None)
    eq(f.read_bytes(), was.replace(b"ShadowQuality=2", b"ShadowQuality=3"))


def refuses(p, note, msg=""):
    """A note that can't be taken: nothing's touched, there's no exception, and it can neither be answered nor another test accepted"""
    f = p.store()
    f.write_bytes(note) if isinstance(note, bytes) else f.write_text(json.dumps(note))
    f.with_name(f.name + NEW).write_text("half")  # (what may have been left lying about says something of it too)
    was = photo(p)
    q = p.again()
    eq([q.lost, q.x, q.given, q.doing], [True, None, None, None], msg)
    eq([[q.choice(do) for do in DO], q.accept(p.x), q.resume(), q.apply(), q.held], [["unread"] * 3, "unread", None, False, False], msg)
    eq([photo(q), f.with_name(f.name + NEW).read_text()], [was, "half"], msg)
    f.with_name(f.name + NEW).unlink()
    return q


@test
def its_note_is_damaged():
    """What's kept of the test isn't a note: cut, empty, or another thing. The two that raised (a step with nothing in it, and one that only says which answer) among them"""
    p = over(S)
    with contextlib.suppress(Cut), cut_at(8):
        p.choice("back")
    good = p.store().read_bytes()
    d = json.loads(good)
    for bad in (b"{", b"", b"\xff\xfe", b"[" * 100000, good[:-1], b"null", b"[]", b"1", {}, {"doing": {}}, {**d, "doing": {}}, {**d, "doing": {"do": "back"}}, {**d, "another": 1}, sealed({**d, "doing": {}}), sealed({**d, "doing": {"do": "back"}}), sealed({**d, "another": 1})):
        q = refuses(p, bad, str(bad)[:60])
    q.session(2)  # it goes on being played
    eq([p.store().read_text(), q.choice("back")], [json.dumps(sealed({**d, "another": 1})), "unread"])
    # CONTROL: the good one, there again, is carried through
    p.store().write_bytes(good)
    q = p.again()
    eq([q.lost, q.given, q.values()[S]], [False, "answered", "3"])


@test
def any_part_of_its_note():
    """Each of its fields missing, or with something else in it, and each part of what was being done: it isn't taken, or it's one that could have been kept"""
    p = over(S)
    with contextlib.suppress(Cut), cut_at(8):
        p.choice("back")
    d, was = json.loads(p.store().read_text()), photo(p)
    junk = [None, True, -1, 0.5, math.nan, "x", [], {}, [1], {"a": 1}, [[], []], [[1], [2]]]

    def parts(v, depth):
        """The way to each part of it"""
        yield ()
        if depth and isinstance(v, (dict, list)):
            for k in v if isinstance(v, dict) else range(len(v)):
                yield from ((k, *w) for w in parts(v[k], depth - 1))

    def with_(v, way, new):
        if not way:
            return new
        c = copy.copy(v)
        c[way[0]] = with_(v[way[0]], way[1:], new)
        return c

    def without(v, way):
        c = copy.copy(v)
        if len(way) == 1:
            del c[way[0]]
        else:
            c[way[0]] = without(v[way[0]], way[1:])
        return c
    ways, taken, tried = [w for w in parts(d, 2) if w] + [("doing", *w) for w in parts(d["doing"], 5) if len(w) > 1], set(), 0
    for way in ways:
        for new in [*junk, "gone"]:
            bad = without(d, way) if new == "gone" else with_(d, way, new)
            if json.dumps(bad) == json.dumps(d):
                continue
            p.store().write_text(json.dumps(bad))
            eq(read_note(p.store()), (None, True), "it isn't what was sealed")
            if way == ("seal",):
                continue
            bad = sealed(bad)  # by its shape alone, then
            tried += 1
            p.store().write_text(json.dumps(bad))
            if read_note(p.store())[1]:
                if tried % 7 == 0 or way[0] == "doing" and len(way) < 4:
                    refuses(p, bad, (way, new))
            else:
                taken.add(way)
                q = p.again()
                assert q.choice("back") in (None, "answered", "changed", "unsure", "left", "the player's", "the game's"), (way, new)
            as_in(p, was)
    assert tried > 700, tried
    fine = {("doing",), ("notes",), ("answers",), ("rows",), ("before", R), ("before", T), ("doing", "at"), ("rows", 0), ("rows", 1), ("rows", 2), ("answers", 0),
            ("x", "seen"), ("x", "gone"), ("x", "before"), ("notes", next(iter(d["notes"])))}  # (another time, none of the sessions from before, nothing known)
    odd = {w for w in taken if w not in fine and w[:2] != ("doing", "learned") and w[:2] != ("doing", "print")}
    eq(odd, set(), "nothing else may be another thing and still be a note")


@test
def a_good_note_is_taken():
    """CONTROL: each one there may be, of any answer, cut anywhere, or of a test that isn't over, is taken as it was"""
    for name, make in CASES.items():
        p = make()
        was = photo(p)
        for do in DO:
            n = len(writes(as_in(p, was), do)[1])
            for i in range(n):
                q = as_in(p, was)
                with contextlib.suppress(Cut), cut_at(i):
                    q.choice(do)
                d, lost = read_note(q.store())
                eq([lost, d], [False, json.loads(q.store().read_text())], (name, do, i))
                for f in files(q):
                    f.with_name(f.name + NEW).unlink(missing_ok=True)
    p = Kept()
    p.play(2)
    eq(p.again().choice("back"), "nothing")
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    eq([p.again().lost, p.again().x["state"]], [False, "accepted"])
    p.session(2)
    assert p.save() and p.apply() and p.save()
    eq([p.again().lost, p.again().x["state"], p.again().held], [False, "applied", True])


@test
def a_good_note_after_an_update():
    """CONTROL: a test that ended for sure, the game's updated, and another one: what was known of the version before is in the note too. It's taken, cut at any place"""
    p = over(S)
    eq(p.choice("back"), None)
    updated(p.a)
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": R, "dir": "down"})), None)
    p.run()
    assert p.save()
    was = photo(p)
    q = as_in(p, was)
    n = len(writes(q, "back")[1])
    eq([q.given, q.values()[R]], ["answered", "3"])
    assert any("before" in k for k in q.notes.values()), q.notes
    whole = all_of_it(q)
    for i in range(n):
        q = as_in(p, was)
        with contextlib.suppress(Cut), cut_at(i):
            q.choice("back")
        q = q.again()
        eq([q.lost, q.given in (None, "answered"), q.choice("back") in (None, "answered"), all_of_it(q)], [False, True, True, whole], i)


@test
def a_raise():
    """CONTROL: a test that raises a setting, cut at any place of the three answers, ends as in one go too"""
    p = Kept(values=("0", "0", "0"))
    p.share, p.gpu, p.watts = lambda: 1.0, 55, 9.0
    p.play(2)
    x = p.ask({"kind": "gfx", "key": S, "dir": "up"})
    eq([p.accept(x), x["exp"]["dir"], x["exp"]["to"]], [None, "up", "1"])
    p.run()
    assert p.save()
    was = photo(p)
    for do in DO:
        q = as_in(p, was)
        n, whole = len(writes(q, do)[1]), all_of_it(q)
        eq([q.given, q.values()[S]], ["answered", "0" if do == "back" else "1"])
        for i in range(n):
            q = as_in(p, was)
            with contextlib.suppress(Cut), cut_at(i):
                q.choice(do)
            q = q.again()
            eq([q.lost, q.choice(do) in (None, "answered"), all_of_it(q)], [False, True, whole], (do, i))


@test
def other_good_notes():
    """CONTROL: what a note may have that the made-up games don't: only hints, settings that are yes or no, and fields of what's learned with nothing in them. And one being put back, given up, or not followed for whatever it was"""
    p = over(S)
    was = photo(p)
    with contextlib.suppress(Cut), cut_at(8):
        p.choice("back")
    d = json.loads(p.store().read_text())
    k, n = next(iter(d["notes"].items()))
    for good in ({"notes": {k: {**n, "hints": {"build": "1", "keys": {S: {"down:3>2": {"state": "same"}}}}}}}, {"notes": {k: {**n, "build": None}}}, {"before": {**d["before"], T: True}},
                 {"doing": {**d["doing"], "learned": {**d["doing"]["learned"], "watts": [[None], []], "spent": [[""], ["gfx"]]}}}, *({"doing": {**d["doing"], "undo": why}} for why in ("elsewhere", "unsure", "unwritten")),
                 *({"doing": None, "given": why} for why in GIVEN)):
        p.store().write_text(json.dumps(sealed({**d, **good})))
        eq(read_note(p.store())[1], False, good)
    for bad in ({"notes": {k: {**n, "hints": {}}}}, {"notes": {k: {**n, "before": [1]}}}, {"notes": {k: {**n, "other": {}}}}, {"notes": {k: {**n, "hints": {"build": "1", "keys": {S: 1}}}}}, {"given": "taken away", "doing": None},
                *({"doing": {**d["doing"], **x}} for x in ({"other": 1}, {"at": "x"}, {"at": None}, {"at": True}, {"undo": "x"}, {"do": "leave"},
                                                          {"learned": {**d["doing"]["learned"], "note": [[None], []]}}))):
        p.store().write_text(json.dumps(sealed({**d, **bad})))
        eq(read_note(p.store()), (None, True), bad)
    p = as_in(p, [(f, b) for f, b in was])


@test
def never_one_that_cant_be_read():
    """A note that couldn't be read back isn't written: the answer isn't begun, and it's said"""
    p = over(S)
    p.notes = {"x": {"build": "1"}}
    was, real = photo(p), experiment.remember
    experiment.remember = lambda notes, *_: notes
    try:
        for do in DO:
            eq([p.choice(do), photo(p), p.held], ["unwritten", was, False], do)
    finally:
        experiment.remember = real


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
            print("FAIL ", f.__name__, line[1:], type(e).__name__, str(e)[:1200], flush=True)
    print(f"{ran - bad}/{ran} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
