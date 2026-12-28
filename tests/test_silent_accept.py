"""A test that's over with its change in the file, and nobody's answered. If it's the very step learning had waiting, today it's taken as accepted: by a session, or by only opening the panel (docs/design/b06/PENDING.md, "Silence isn't an answer").
Two ways are compared: learning waits for a while (and the panel with it, or not), or it's only that step that isn't learned from. A bench: nothing here is in the plugin, nor connected.
Made-up games in a folder of the run's own. Usage: python3 tests/test_silent_accept.py"""
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import kept, limit, told, unread, whose  # noqa: E402
from test_late_answer import for_now, played  # noqa: E402
from test_answers_learning import tell  # noqa: E402
from test_answer_cut import Cut, Kept, all_of_it, as_in, cut_at, photo, put_in_file, saved, wont, writes  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq, updated  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from advisor import evidence, experiment, optimal  # noqa: E402
from watch_bench import B, GOAL, R, S, T, m  # noqa: E402

TESTS, DO, DAYS = [], ("back", "keep", "mine"), 14


def test(f):
    TESTS.append(f)
    return f


HERE_ARE = {}  # {game: its test, as there's plugin now}
_confirm, _learn = m._confirm_new, m.Plugin._learn_from


def confirm(appid, seen, *a, **k):
    """What's on offer is noted as in place: by a session, and by the panel's two"""
    p = HERE_ARE.get(int(appid))
    if p is not None and p.bars(seen["gt"]) and m._same_offer(m._tune_get(appid, seen["goal"], seen["fps"], seen["ctx"]), seen["gt"]):
        return m.NOT_TOLD  # (it goes on being on offer, and it's an answer: the panel doesn't look again for it)
    return _confirm(appid, seen, *a, **k)


async def learns(self, appid, rec, *a, **k):
    """And a place with nothing learned of its own starts from another's, what's only on offer there too, and that isn't on offer any more: it's not by confirm that it goes"""
    p, where = HERE_ARE.get(int(appid)), evidence.context(rec)
    if p is not None and where and p.bars(m._tune_get(appid, optimal.GOAL_OF_PRESET.get(rec["opt"], rec["opt"]), rec.get("target"), where)):
        return None
    return await _learn(self, appid, rec, *a, **k)


m._confirm_new, m.Plugin._learn_from = confirm, learns


class Quiet(Kept):
    """how: "today", as #163 and #164 leave it. "wait": learning waits for its answer, 14 days at the most. "wait, the panel too": and what's on offer isn't noted as in place meanwhile. "bar": learning goes on, but not from the step that was tried, till it's answered."""
    pressed = False

    def __init__(self, how="bar", **k):
        super().__init__(**k)
        self.silence = how
        HERE_ARE[self.a] = self

    def again(self):
        q = super().again()
        q.pressed = False
        HERE_ARE[q.a] = q
        return q

    def unanswered(self) -> bool:
        """Its change was written, and nobody's said anything of it yet; or it was given up halfway, and nobody ever did"""
        x = self.x
        return bool(x) and (x["state"] == "applied" or x["state"] == "ended" and x["end"]["applied"]) and self.given in (None, "left")

    def waits(self) -> bool:
        return self.silence.startswith("wait") and self.unanswered() and self.t - self.x["seen"] <= DAYS * 86400

    @property
    def held(self):
        return super().held or self.waits()

    @held.setter
    def held(self, _):
        pass

    def asks(self) -> bool:
        """Whether it's still for them to say, by how it is right now: all of its keys at the test's value, and nobody else's. Known not to be, it's over, as if they had answered then. It can't be told: it still is"""
        if not self.unanswered():
            return False
        if self.doing or self.x["state"] != "ended":
            return True
        keys, to = self.x["exp"]["keys"], self.x["exp"]["to"]
        who, there = whose(keys, self.a), told(self.values) or {}
        why = "taken" if self.pressed else who if who and who != "owner" else None
        if not why and any(k in there and not m._same_value(there[k], to) for k in keys):
            if self.is_back(there):
                return False  # (as before the test: going back may still be answered, and there's nothing to take as accepted)
            why = "changed"
        if not why:
            return True
        was = self.given, self.notes, self.answers
        self.given, self.notes, self.answers = why, saved(experiment.remember(self.notes, self.x)), saved(tell(self.answers, self.x))  # (what it gave is known all the same)
        if not self.save():
            self.given, self.notes, self.answers = was  # (it's looked at again, or when they answer)
        return False

    def bars(self, gt: dict) -> bool:
        """Whether what's recommended somewhere (gt) can't be learned from, nor noted as in place: it's in the file because of the test, and it's of the test's keys. On offer there, or taken from where it is.
        In whatever way it's played, and from when it's written: the panel looks at any time. Its note can't be told: nobody knows which it was, and none of them is"""
        new, given = {*(gt.get("new") or ())}, gt.get("gfx") or {} if gt.get("inherited") else {}
        if self.silence == "wait, the panel too":
            return self.waits() and bool(new & {*self.x["exp"]["keys"]})
        if self.silence != "bar" or not (new or given):
            return False
        if self.lost:
            return not self.pressed
        if not self.x or not (new & {*self.x["exp"]["keys"]} or any(k in given and m._same_value(given[k], self.x["exp"]["to"]) for k in self.x["exp"]["keys"])):
            return False
        return self.asks()

    def accept(self, x, place="the harbour"):
        why = super().accept(x, place)
        if why is None:
            self.pressed = False  # (that was for the one before)
        return why

    def optimize(self):
        """They ask for what's recommended by its name, that step among it: that's an answer, and no silence"""
        super().optimize()
        writes_ = {f["key"]: f["value"] for f in m._load_profile(self.a)["presets"][GOAL]["files"]}
        self.pressed = self.lost or self.unanswered() and self.x["state"] == "ended" and all(k in writes_ and m._same_value(writes_[k], self.x["exp"]["to"]) for k in self.x["exp"]["keys"])
        if not self.lost:
            self.asks()

    def choice(self, do):
        if self.pressed and not self.lost and self.given is None and not self.doing:
            self.asks()
            return "taken"
        return super().choice(do)

    # what may be looked at with nobody saying anything

    def panel(self):
        """It's opened: what it asks for, and what it says"""
        B.run(m.Plugin().game_state(self.a, {}))
        B.run(m.Plugin().set_panel_state(self.a, {"state": "optimized", "goal": GOAL, "fps": 60, "auto": False, "todo": 0, "known": 3, "total": 3}))


def over(how="bar", key=S, pair=False, **k):
    """As in the bench of answers cut short: a test that's over, with its change in the file, kept, and not answered. S: the very step that was waiting"""
    p = Quiet(how, **k)
    if pair:
        f = m.PROFILES_DIR / f"{p.a}.json"
        d = json.loads(f.read_text())
        for e in d["presets"][GOAL]["files"]:
            if e["key"] in (S, R):
                e["label"] = "Same"
        f.write_text(json.dumps(d))
        Kept.optimize(p)
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": key, "dir": "down"})), None)
    p.run()
    eq([p.x["state"], {p.values()[k] for k in p.x["exp"]["keys"]}], ["ended", {"2"}])
    assert p.save()
    return p


def learned(p) -> dict:
    return (kept(m.TUNE_FILE, {}).get(str(p.a)) or {}).get(HERE) or {}


def says(p) -> list:
    """What's recommended, whether it's on offer, and the check it began with, with nothing counted"""
    e = learned(p)
    return [e.get("gfx"), e.get("new"), e.get("dir"), (e.get("check") or {}).get("key"), (e.get("check") or {}).get("after"), e.get("raised")]


SILENCES = {"a session": lambda p: p.play(), "three": lambda p: p.play(3), "the panel": lambda p: p.panel(), "both": lambda p: (p.panel(), p.play(2), p.panel()),
            "a restart": lambda p: (p.again().panel(), HERE_ARE[p.a].play())}


@test
def how_it_is_today():
    """The fault: one session, or only the panel being opened, and nobody having said anything. The step is taken as accepted; gone back from after that, it isn't taken back, and it's recommended again"""
    for name in ("a session", "the panel"):
        p = over("today")
        eq(says(p)[1], [S])
        SILENCES[name](p)
        eq(says(p)[1], None, name)
        eq([p.choice("back"), p.values()[S], p.waiting()], [None, "3", {S: "2"}], name)
        p.play(4)
        eq(p.waiting(), {S: "2"}, "and there it stays")
    # while it's still being tried the panel does it too: learning waiting isn't enough
    p = Quiet("today")
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.session(2)
    assert p.apply() and p.held
    p.panel()
    eq(says(p)[1], None)
    # CONTROL: answered at once, it's taken back
    p = over("today")
    eq([p.choice("back"), p.waiting()], [None, {}])


ELSEWHERE = HERE.replace("@=60", "@=45")


def its_own_there(p, **k):
    """That step was taken long ago at another target, that has its own learned: there it isn't the test's"""
    d = kept(m.TUNE_FILE, {})
    d[str(p.a)][ELSEWHERE] = {"place": d[str(p.a)][HERE]["place"], "build": "1", "votes": [], "raised": [], "gfx": {S: "2"}, **k}
    m.TUNE_FILE.write_text(json.dumps(d))


def there(p) -> dict | None:
    return (kept(m.TUNE_FILE, {}).get(str(p.a)) or {}).get(ELSEWHERE)


@test
def only_waiting():
    """Learning waits: the sessions don't accept it, for 14 days. But the panel does all along, unless it waits too; afterwards both do, by silence; and meanwhile nothing's learned of that game, not even where it has nothing to do with the test"""
    for how, seen in (("wait", None), ("wait, the panel too", [S])):
        p = over(how)
        p.play(3)
        eq(says(p)[1], [S], "the sessions don't")
        p.panel()
        eq(says(p)[1], seen, how)
        for look in ("a session", "the panel"):
            p = over(how)
            p.t += DAYS * 86400 + 1
            SILENCES[look](p)
            eq(says(p)[1], None, "by silence, once it's over")
            eq([p.choice("back"), p.waiting()], [None, {S: "2"}])
    ends = {}
    for how in ("today", "wait", "wait, the panel too", "bar"):
        p = over(how)
        its_own_there(p)
        another_target(p, 2)
        ends[how] = [there(p)["gfx"], there(p).get("new")]
    assert ends["today"][1], ends
    eq([ends["wait"], ends["wait, the panel too"], ends["bar"]], [[{S: "2"}, None]] * 2 + [ends["today"]])


@test
def where_nothing_was_learned():
    """Another target with nothing learned of its own starts from what there is here, the step on offer too, as if it were nobody's offer. Today a lesson is taken there over the test's value, and it's still there after going back. Barred, it isn't; as with no test, for then the file wouldn't have it"""
    ends = {}
    for how in ("today", "bar"):
        for do in DO:
            p = over(how)
            another_target(p, 3)
            eq(p.choice(do), None)
            ends[how, do] = there(p)
            another_target(p, 3)
            ends[how, do, "after"] = [there(p)["gfx"], there(p)["new"]]
    # gone back from: today it's left at two steps under what there is. Barred, that place learns from then on, and from what there is: a step of its own
    eq([ends["today", "back"]["gfx"], ends["today", "back", "after"]], [{S: "1"}, [{S: "1"}, [S]]])
    eq([ends["bar", "back", "after"], ends["bar", "keep", "after"], ends["bar", "mine", "after"][1]], [[{S: "2"}, [S]], [{S: "1"}, [S]], [R]])
    eq([ends["bar", do] for do in DO], [None] * 3)
    p = Quiet("today")  # with no test
    p.play(2)
    another_target(p, 3)
    eq(there(p), None)


def another_target(p, n):
    """n sessions at another FPS target, short of it"""
    was = p.share
    m._set_last(p.a, steam={"fps": 45, "watts": 15})
    p.share = lambda: 0.8
    with for_now(m, "_game_fps", lambda *_: 45):
        p.play(n)
    p.share = was
    m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 15})


@test
def silence_isnt_an_answer():
    """Barred: whatever's played or looked at, there it is on offer, its check with nothing counted; and each of the three answers does what it'd have done at once, alone or with two that go together"""
    for pair in (False, True):
        p = over(pair=pair)
        was = photo(p)
        there, once = says(p), {}
        for do in DO:
            q = as_quiet(p, was)
            eq(q.choice(do), None)
            once[do] = [q.values(), says(q), kept(q.theirs(), {}), q.waiting(), q.given]
        for name, silence in SILENCES.items():
            for do in DO:
                q = as_quiet(p, was)
                silence(q)
                q = HERE_ARE[q.a]
                eq([says(q), q.given], [there, None], (pair, name))
                eq([q.choice(do), [q.values(), says(q), kept(q.theirs(), {}), q.waiting(), q.given]], [None, once[do]], (pair, name, do))


def as_quiet(p, was) -> Quiet:
    q = HERE_ARE[p.a] = as_in(p, was)
    return q


@test
def however_long():
    """14 days, or 90, with sessions, the panel and restarts: it isn't accepted, nor closed. It may be answered then, and it's followed"""
    for days in (DAYS, DAYS + 1, 90):
        for do in DO:
            p = over()
            for _ in range(3):
                p.t += days * 86400 / 3
                p.play()
                p.panel()
                p = p.again()
            eq([says(p)[1], says(p)[4], p.given, p.held], [[S], [], None, False], days)
            eq([p.choice(do), p.given, p.values()[S], S in p.waiting()], [None, "answered", "3" if do == "back" else "2", False], (days, do))


@test
def after_the_answer():
    """Once it's answered nothing's barred: what learning says next is as if it had been answered at once"""
    for do in DO:
        ends = []
        for silent in (False, True):
            p = over()
            if silent:
                SILENCES["both"](p)
            eq(p.choice(do), None)
            p.play(3)
            p.optimize()
            p.panel()
            ends.append([says(p), p.values(), p.waiting()])
            eq([p.given, p.bars({"new": [S]})], ["answered", False])
        eq(ends[1], ends[0], do)
        if do == "back":
            assert ends[0][0][1] is None and ends[0][1][S] == "3", ends  # (another step, taken by pressing Optimize, is noted as in place)


@test
def the_rest_goes_on():
    """What isn't of the test is noted and learned as ever: another game's step, and in this one, a step of another setting, put there by hand or by pressing Optimize"""
    p, q = over(), Quiet()
    q.play(2)
    eq(says(q)[1], [S])
    q.optimize()
    q.panel()
    eq([says(q)[1], says(p)[1]], [None, [S]], "another game's, with no test")
    # the test is of R, and S was waiting
    ends = {}
    for how in ("today", "bar"):
        p = over(how, R)
        eq([p.choice("back"), p.waiting()], [None, {S: "2"}])
        p.optimize()
        p.play()
        ends[how] = says(p)
    eq([ends["bar"], ends["bar"][1]], [ends["today"], None])
    for how in ("today", "bar"):  # not answered: the panel says all's in place, but it's the other one that's on offer
        p = over(how, R)
        put_in_file(p, {S: "2", R: "3"})
        p.panel()
        ends[how] = says(p)
    eq([ends["bar"], ends["bar"][1]], [ends["today"], None])


@test
def optimize_is_an_answer():
    """Pressed, with that step among what it writes: they've asked for it by its name. It's noted as in place, its check begins, and it isn't asked again, nor after a restart. If it can't be kept, it isn't barred meanwhile"""
    p = over()
    p.play()
    p.optimize()
    eq([p.given, p.values()[S]], ["taken", "2"])
    p = p.again()
    p.panel()
    eq([says(p)[1], [p.choice(do) for do in DO], p.values()[S]], [None, ["taken"] * 3, "2"])
    p.play()
    eq(len(says(p)[4]), 1, "and it's being checked, as any that's taken")
    # of another setting: what it writes isn't the test's, and its value is gone
    p = over(key=R)
    p.optimize()
    eq([p.given, p.values()[R], p.values()[S], p.choice("back")], [None, "3", "2", None])
    p = over()
    with wont(p.store()):
        p.optimize()
        eq([p.given, p.choice("back"), p.values()[S]], [None, "taken", "2"])
        p.panel()
        eq(says(p)[1], None)
    p.panel()
    eq([p.choice("back"), p.given, p.again().given], ["taken", "taken", "taken"], "kept as soon as it can be")


@test
def halfway_its_not_over():
    """An answer's being carried out, and somebody else has that setting by then. Looked at by the panel it isn't over: it's for the answer to say, that knows what it had begun"""
    for change, why in ((lambda p: own(p.a, S, "1"), "the player's"), (lambda p: put_in_file(p, {S: "1"}), "changed")):
        p = over()
        with wont(p.file(), (m.TUNE_FILE, 1)):
            eq(p.choice("back"), "halfway")
        change(p)
        there = p.values()
        p.panel()
        eq([p.bars({"new": [S]}), p.given, bool(p.doing)], [True, None, True])
        p = p.again()
        eq(p.doing, None, "what was begun is put back, or closed")
        eq([p.choice("back"), p.values()], [why, there])


@test
def one_after_another():
    """S is tried and taken by pressing Optimize, or kept and Optimize pressed later. Then R's tried, with no restart: that press wasn't for this one. In silence it isn't taken, and each of its answers is followed"""
    for first in ("optimize", "keep"):
        for do in DO:
            p = over()
            if first == "keep":
                eq(p.choice("keep"), None)
            p.optimize()
            eq(p.given, "taken" if first == "optimize" else "answered")
            p.play(2)
            x = p.ask({"kind": "gfx", "key": R, "dir": "down"})
            eq(p.accept(x), None, first)
            eq([p.pressed, p.choice(do) != "taken", p.given], [False, True, None])
            p.run()
            eq([p.x["state"], p.values()[R]], ["ended", "2"])
            d = kept(m.TUNE_FILE, {})  # (and learning has that very one on offer)
            d[str(p.a)][HERE].update(gfx={S: "2", R: "2"}, new=[R], dir="down")
            d[str(p.a)][HERE].pop("check", None)
            m.TUNE_FILE.write_text(json.dumps(d))
            there = says(p)
            SILENCES["both"](p)
            eq([says(p), p.given], [there, None])
            eq([p.choice(do), p.given, p.values()[R], p.values()[S]], [None, "answered", "3" if do == "back" else "2", "2"], (first, do))


@test
def what_it_gave_is_kept():
    """Over because of what they did, and seen by the panel before anybody answers: what the test gave is known just as if they had answered then. If that couldn't be kept, it is when they answer"""
    def known(p):
        n = p.again()
        return [[list(v["keys"]) for v in n.notes.values()], len(n.answers)]
    q = over()
    q.choice("keep")
    assert known(q)[0], known(q)
    for change, why in ((lambda p: own(p.a, S, "2"), "the player's"), (lambda p: by_the_game(p.a, S), "the game's"), (lambda p: p.optimize(), "taken")):
        for full in (False, True):
            p = over()
            with wont(p.store()) if full else contextlib.nullcontext():
                change(p)
                p.panel()
                eq([p.given, bool(p.notes)], [None, False] if full else [why, True])
            if full:
                eq(p.choice("back"), why)
            eq([p.given, known(p), p.values()[S]], [why, known(q), "2"], (why, full))


@test
def another_value_by_its_name():
    """Optimize puts another value where the test's was, and later learning offers one more of that same setting, and it's taken too. It's in place because they asked for it: the test is long over, and it bars nothing"""
    p = over(key=R)
    p.optimize()
    eq([p.values()[R], p.given], ["3", None], "as before the test: going back may be answered")
    for v, given in (("1", "changed"), ("2", "taken")):
        q = p.again()
        d = kept(m.TUNE_FILE, {})
        d[str(q.a)][HERE].update(gfx={S: "2", R: v}, new=[R], dir="down")
        d[str(q.a)][HERE].pop("check", None)
        was = photo(q)
        m.TUNE_FILE.write_text(json.dumps(d))
        q.optimize()
        q.panel()
        eq([q.values()[R], says(q)[1], q.given], [v, None, given])
        p = as_quiet(p, was)


@test
def theirs_with_the_same_value():
    """In the silence the player makes it their own with the very value it has, or the game takes it. There's nothing left to ask, and nothing's held for it: what's learned goes on as today, though nobody ever answers. After a restart too"""
    for change, why in ((lambda p: own(p.a, S, "2"), "the player's"), (lambda p: by_the_game(p.a, S), "the game's")):
        ends = []
        for how in ("today", "bar"):
            p = over(how)
            change(p)
            SILENCES["both"](p)
            ends.append(says(p))
            if how == "bar":
                eq([p.given, p.again().given, p.bars({"new": [S]})], [why, why, False])
        eq(ends[1], ends[0], why)


@test
def it_cant_be_told_meanwhile():
    """Whose it is, or what the file says, can't be read for once: it isn't accepted for that, nor is it over"""
    for what in ("owner", "record", "profile", "file"):
        p = over()
        with unread(p, what):
            eq([p.bars({"new": [S]}), p.given], [True, None], what)
        p.panel()
        eq([says(p)[1], p.choice("back")], [[S], None], what)


@test
def somebody_elses_meanwhile():
    """Changed by hand, the player's or the game's, in the silence: it's as they have it, nothing's noted by itself, and the answer isn't followed. Another setting, limit or build: it's followed, and that stays"""
    for name, change, why in (("value", lambda p: put_in_file(p, {S: "1"}), "changed"), ("player", lambda p: own(p.a, S, "1"), "the player's"), ("game", lambda p: by_the_game(p.a, S), "the game's")):
        for do in DO:
            p = over()
            p.play()
            change(p)
            SILENCES["both"](p)
            there = [p.values(), kept(p.theirs(), {}), learned(p).get("gfx")]
            assert says(p)[4] in ([], None), (name, says(p))
            eq([p.choice(do), [p.values(), kept(p.theirs(), {}), learned(p).get("gfx")]], [why, there], (name, do))
    for name, change in (("another", lambda p: put_in_file(p, {T: "1"})), ("limit", limit), ("build", lambda p: updated(p.a))):
        for do in DO:
            p = over()
            change(p)
            SILENCES["both"](p)
            was = p.values()
            eq([says(p)[0][S], says(p)[4] in ([], None)], ["2", True], name)
            eq([p.choice(do), p.values()], [None, {**was, S: "3"} if do == "back" else was], (name, do))
            eq(S in p.waiting(), False, (name, do))


@test
def in_another_way_of_playing():
    """The same step on offer at another target too, and the file has it because of the test. It isn't accepted there either; answered, it's that way's own again"""
    p = over()
    its_own_there(p, new=[S], dir="down")
    another_target(p, 2)
    eq([there(p).get("new"), says(p)[1]], [[S], [S]])
    eq(p.choice("keep"), None)
    another_target(p, 1)
    eq([there(p).get("new"), says(p)[1]], [None, None])


@test
def while_its_tried():
    """From when it's written the panel doesn't note it either. Before that, waiting to be applied, or only on offer, nothing's barred"""
    p = Quiet()
    p.play(2)
    x = p.ask({"kind": "gfx", "key": S, "dir": "down"})
    eq(p.bars({"new": [S]}), False)
    eq([p.accept(x), p.bars({"new": [S]})], [None, False])
    p.session(2)
    assert p.apply()
    eq([p.bars({"new": [S]}), p.bars({"new": [T]}), p.bars({"new": ["watts"]}), p.bars({})], [True, False, False, False])
    p.panel()
    p.session()
    p.panel()
    eq([says(p)[1], says(p)[4]], [[S], []])
    p.optimize()
    eq(p.pressed, False, "while it's being tried there's no answer to give yet")


@test
def another_offer_by_then():
    """The panel saw the test's step on offer, and by its turn it's another one: as in the plugin, nobody has seen that one in place, and the panel's told to look again"""
    p = over()
    seen, who = m._offered(p.a, GOAL), m._standing(p.a)
    eq(m._confirm_new(p.a, seen, who), m.NOT_TOLD)
    d = kept(m.TUNE_FILE, {})
    d[str(p.a)][HERE].update(gfx={S: "2", R: "2"}, new=[R])
    m.TUNE_FILE.write_text(json.dumps(d))
    eq([m._confirm_new(p.a, seen, who), says(p)[1]], [False, [R]])


@test
def cut_and_silent():
    """The answer's cut at any place, and before there's plugin again to put it right, or while it can't be, the panel's opened: it ends as in one go"""
    p = over()
    was = photo(p)
    for do in DO:
        q = as_quiet(p, was)
        n = len(writes(q, do)[1])
        whole = [q.values(), says(q), kept(q.theirs(), {}), q.given]
        for i in range(n):
            q = as_quiet(p, was)
            with contextlib.suppress(Cut), cut_at(i):
                q.choice(do)
            q = q.again()
            SILENCES["the panel"](q)
            eq([q.choice(do) in (None, "answered"), [q.values(), says(q), kept(q.theirs(), {}), q.given]], [True, whole], (do, i))
    # given up halfway: nobody ever answered
    p = over()
    with wont(p.file(), (m.TUNE_FILE, 1)):
        eq(p.choice("back"), "halfway")
    with wont(p.file(), m.TUNE_FILE):
        p.t += DAYS * 86400 + 1
        eq([p.resume(), p.given], ["left", "left"])
    eq([p.bars({"new": [S]}), p.held], [True, False])


@test
def its_note_cant_be_told():
    """Nobody knows whether it was answered, nor of what it was: nothing's noted by itself. Pressing Optimize is theirs, and that is"""
    p = over()
    p.store().write_text("{")
    q = p.again()
    SILENCES["both"](q)
    eq([q.lost, says(q)[1], says(q)[4], q.choice("back")], [True, [S], [], "unread"])
    q.optimize()
    q.panel()
    eq([says(q)[1], p.store().read_text()], [None, "{"])


@test
def nothing_else_is_touched():
    """CONTROL: with no test, or one that never was written, it's all as in the plugin"""
    for make in (lambda: Quiet("today"), Quiet):
        p = make()
        p.play(2)
        Kept.optimize(p)
        p.panel()
        eq(says(p)[1], None)
    p = Quiet()
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.x = experiment.stop(p.x)
    eq([p.x["state"], p.x["end"]["applied"], p.unanswered(), p.bars({"new": [S]})], ["ended", False, False, False])
    with played(p, target=40):
        eq(p.bars({"new": [S]}), False)
    assert all_of_it(p)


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
