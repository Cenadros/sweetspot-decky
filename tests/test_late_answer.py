"""A test is over, and the player answers it later: gone back, kept, or theirs (docs/design/b06/PENDING.md, "Answered late"). What changed since then is looked at right as they answer. A bench: nothing here is in the plugin, nor connected.
Made-up games in a folder of the run's own. Usage: python3 tests/test_late_answer.py"""
import contextlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import grouped, limit, unread, with_shadows_waiting  # noqa: E402
from test_answers_learning import Told, tell  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import eq, updated  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from advisor import experiment  # noqa: E402
from watch_bench import B, GOAL, R, S, T, m  # noqa: E402

TESTS, DO = [], ("back", "keep", "mine")


def test(f):
    TESTS.append(f)
    return f


def over(p=None, key=R):
    """A test that's over, with its change in the file, and nobody's answered"""
    p = p or with_shadows_waiting("reserve")
    eq(p.accept(p.ask({"kind": "gfx", "key": key, "dir": "down"})), None)
    p.run()
    eq([p.x["state"], p.held, {p.values()[k] for k in p.x["exp"]["keys"]}], ["ended", False, {"2"}])
    return p


def all_of_it(p) -> list:
    """What the file says, what's learned and waiting, and what's the player's"""
    return [p.values(), p.entry(), m._load_overrides(p.a)]


def nothing_done(make, change, why, msg=""):
    """Whatever's answered first, and then whatever else, and with the test's value there again: it was somebody else who put it"""
    for first in DO:
        p = make()
        change(p)
        was = all_of_it(p)
        eq([p.choice(first), all_of_it(p), p.held], [why, was, False], (msg, first))
        p.only({k: "2" for k in p.x["exp"]["keys"]})
        was = all_of_it(p)
        for do in DO:
            eq([p.choice(do), all_of_it(p)], [why, was], (msg, first, do))
        eq(bool(p.notes), True, "what it gave is known all the same")


@test
def its_value_changed():
    """Somebody put another in the file since: it stays, whatever's answered. It isn't gone back over, nor noted as learned or as the player's with a value that isn't there"""
    for v in ("1", "0"):
        for first in DO:
            p = over()
            p.only({R: v})
            was = all_of_it(p)
            eq([p.choice(first), all_of_it(p), p.waiting()[S]], ["changed", was, "2"], (v, first))
            p.only({R: "2"})
            was = all_of_it(p)
            eq([p.choice(do) for do in DO] + [all_of_it(p)], ["changed"] * 3 + [was], "put back by them, it's theirs")


@test
def its_somebody_elses():
    """The player's by now, with the very same value or another, or the game's"""
    for v in ("2", "3", "1"):
        nothing_done(over, lambda p, v=v: own(p.a, R, v), "the player's", v)
    nothing_done(over, lambda p: by_the_game(p.a, R), "the game's")


def both_over():
    p = grouped("reserve")
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})
    return over(p, S)


@test
def one_of_some_that_go_together():
    """Any of the two, and neither is written: there's no half of an answer"""
    for k in (S, R):
        for name, change, why in (("value", lambda p, k=k: p.only({k: "1"}), "changed"), ("gone back, only one", lambda p, k=k: p.only({k: "3"}), "changed"), ("player", lambda p, k=k: own(p.a, k, "2"), "the player's"), ("game", lambda p, k=k: by_the_game(p.a, k), "the game's")):
            nothing_done(both_over, change, why, (k, name))


@test
def as_it_was_left():
    """CONTROL: nothing changed, and each answer does what it says, once. Alone and with two that go together"""
    for pair in (False, True):
        for do in DO:
            p = grouped("reserve") if pair else None
            if pair:
                p.play(2)
            p = over(p, S if pair else R)
            keys = p.x["exp"]["keys"]
            eq(p.choice(do), None)
            eq([p.values()[k] for k in keys], ["3" if do == "back" else "2"] * len(keys), do)
            eq({**(m._load_overrides(p.a).get(GOAL) or {})}, {k: "2" for k in keys} if do == "mine" else {}, do)
            eq([p.entry()["gfx"].get(k) for k in keys] == ["2"] * len(keys), do == "keep", do)
            if not pair:
                eq(p.waiting(), {S: "2"} if do == "back" else {}, do)


@test
def gone_back_by_hand():
    """They had already put it as it was. Going back is done: nothing's written, what was waiting is there, and it's answered. Keeping it isn't: it isn't there"""
    p = over()
    p.only({R: "3"})
    was = all_of_it(p)
    real, wrote = p.only, []
    p.only = lambda moves: wrote.append(moves)
    eq([p.choice("back"), all_of_it(p), wrote, p.waiting()], [None, was, [], {S: "2"}])
    p.only = real
    for do in ("keep", "mine"):
        p = over()
        p.only({R: "3"})
        was = all_of_it(p)
        eq([p.choice(do), all_of_it(p)], ["changed", was], do)


@test
def answered_once():
    """A second answer, the same or another, does nothing, though the test's value is there again. Nor does one that comes before it's over, or for a test that never was written"""
    for first in DO:
        for then in DO:
            p = over()
            eq(p.choice(first), None)
            if first == "back":
                p.only({R: "2"})
            was = all_of_it(p)
            eq([p.choice(then), all_of_it(p)], ["answered", was], (first, then))
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    was = all_of_it(p)
    eq([p.choice(do) for do in DO] + [all_of_it(p)], ["open"] * 3 + [was])
    assert p.apply()
    was = all_of_it(p)
    eq([p.choice(do) for do in DO] + [all_of_it(p), p.held], ["open"] * 3 + [was, True])
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    updated(p.a)
    eq(p.apply(), False)
    was = all_of_it(p)
    eq([p.choice(do) for do in DO] + [all_of_it(p)], ["nothing"] * 3 + [was])
    # another test, and its answer is another
    p = over()
    eq(p.choice("back"), None)
    p.play(2)
    over(p)
    eq([p.choice("back"), p.values()[R]], [None, "3"])


@contextlib.contextmanager
def tune_unread():
    there = m.TUNE_FILE.read_text()
    m.TUNE_FILE.write_text("{")
    try:
        yield
    finally:
        m.TUNE_FILE.write_text(there)


@test
def it_cant_be_told():
    """Whose they are, what the file says or what's learned can't be read for once: nothing's written, not even part of it, and the answer isn't used up. Read again, it's followed"""
    for what, why in (("owner", "owner"), ("record", "owner"), ("profile", "owner"), ("file", "unread"), ("tune", "unread")):
        for do in DO:
            p = over()
            was = all_of_it(p)
            with tune_unread() if what == "tune" else unread(p, what):
                eq(p.choice(do), why, (what, do))
            eq(all_of_it(p), was, (what, do))
            eq([p.choice(do), p.values()[R]], [None, "3" if do == "back" else "2"], (what, do))


@test
def half_a_file():
    """The game's writing its file: one of its keys isn't there for a moment. It's nobody's change, alone or with the other that goes with it"""
    for make in (over, both_over):
        for do in DO:
            p = make()
            text = p.file().read_text()
            gone = p.x["exp"]["keys"][-1].split("/")[1]
            p.file().write_text("".join(q for q in text.splitlines(True) if gone not in q))
            was = all_of_it(p)
            assert was[0] and p.x["exp"]["keys"][-1] not in was[0], was[0]
            eq([p.choice(do), all_of_it(p)], ["unread", was], do)
            p.file().write_text(text)
            eq(p.choice(do), None, do)


@contextlib.contextmanager
def wont_write(f, half):
    """half: it's left half written, once, as with no room. If not, it isn't touched, however many times. The same if it's written aside first, to be put in its place whole"""
    real, times, aside = Path.write_text, [], f.with_name(f".{f.name}.{os.getpid()}.tmp")

    def write(self, text, *a, **k):
        if self not in (f, aside) or half and times:
            return real(self, text, *a, **k)
        times.append(1)
        if half:
            real(self, text[:len(text) // 2])
        raise OSError("no room")
    Path.write_text = write
    try:
        yield times
    finally:
        Path.write_text = real


@test
def it_cant_be_written():
    """Any of its files, not at all or only half: all's as it was in every one of them, none of a pair is the player's by itself, and the same answer or another may be given again"""
    for make in (over, both_over):
        for do, which in (("back", "game"), ("back", "tune"), ("keep", "tune"), ("mine", "theirs"), ("mine", "tune")):
            for half in (False, True):
                for then in (do, "back"):
                    p = make()
                    f = {"game": p.file(), "tune": m.TUNE_FILE, "theirs": m.OVERRIDES_DIR / f"{p.a}.json"}
                    was, there = all_of_it(p), {n: q.read_bytes() if q.exists() else None for n, q in f.items()}
                    with wont_write(f[which], half) as times:
                        why = p.choice(do)
                    if not times:  # (nothing to note there: it's followed)
                        eq([why, do, which], [None, "back", "tune"])
                        continue
                    eq([why, all_of_it(p), {n: q.read_bytes() if q.exists() else None for n, q in f.items()}], ["unwritten", was, there], (do, which, half))
                    eq([p.choice(then), {p.values()[k] for k in p.x["exp"]["keys"]}], [None, {"3" if then == "back" else "2"}], (do, which, half, then))


@test
def going_back_notes_nothing_or_all():
    """CONTROL of the one above: going back does write in what's learned when it's the very step that was waiting"""
    p = Told()
    p.play(2)
    over(p, S)
    if not p.x["end"]["result"]:
        raise AssertionError("it has to be known for sure")
    was = all_of_it(p)
    with wont_write(m.TUNE_FILE, True) as times:
        eq([p.choice("back"), len(times), all_of_it(p)], ["unwritten", 1, was])
    eq([p.choice("back"), p.values()[S], p.waiting()], [None, "3", {}])


@test
def nothing_learned_any_more():
    """What's learned was started over, or its file is gone: that's known, and it isn't the same as not being able to read it"""
    for gone in (lambda: m.TUNE_FILE.unlink(), lambda: m.TUNE_FILE.write_text("{}")):
        for do in DO:
            p = over()
            gone()
            eq([p.choice(do), p.values()[R], p.waiting()], [None, "3" if do == "back" else "2", {}], do)
            eq((p.entry().get("gfx") or {}).get(R), "2" if do == "keep" else None, do)
            p.optimize()
            eq(p.values()[R], "3" if do == "back" else "2", "Optimize leaves it as it was answered")


@contextlib.contextmanager
def for_now(on, name, f):
    real = vars(on)[name]
    setattr(on, name, f)
    try:
        yield
    finally:
        setattr(on, name, real)


def played(p, **k):
    """It's played like this for now: what's asked of where, or of the rest"""
    real = m.Plugin._session_ctx

    def ctx(self, a):
        c = real(self, a)
        return {**c, **{q: v for q, v in k.items() if q not in c["where"]}, "where": {**c["where"], **{q: v for q, v in k.items() if q in c["where"]}}}
    return for_now(m.Plugin, "_session_ctx", ctx)


@test
def another_way_of_playing():
    """Another priority, FPS target, screen, resolution, charger or console has its own learned, and Optimize may have written the very same value for it. It isn't followed there; back in its own, it is. One that can't be told isn't another"""
    for k, v in (("goal", "bateria"), ("target", 40), ("screen", "tv"), ("size", [1280, 720]), ("plugged", True), ("device", "another")):
        for do in DO:
            p = over()
            c = B.plugin()._session_ctx(p.a)
            now = c["where"][k] if k in c["where"] else c[k]
            assert now is not None and now != v, (k, now)
            was = all_of_it(p)
            with played(p, **{k: v}):
                eq([p.choice(do), all_of_it(p)], ["elsewhere", was], (k, do))
            with played(p, **{k: None}):
                eq([p.choice(do), all_of_it(p)], ["unread", was], (k, do))
            eq(p.choice(do), None, (k, do))


@test
def really_another_way():
    """The same with the plugin's own look at it, for what the bench can change"""
    real = m._here
    for change in (lambda p: m._set_last(p.a, goal_key="bateria"), lambda p: setattr(m, "_here", lambda: {**real(), "plugged": True})):
        p = over()
        try:
            change(p)
            eq(p.choice("back"), "elsewhere")
        finally:
            m._here = real
            m._set_last(p.a, goal_key=GOAL)
        eq(p.choice("back"), None)


@test
def a_resolution_optimize_would_change():
    """CONTROL: it's played as in the test, though Optimize would write another resolution. The answer is followed"""
    for do in DO:
        p = over()
        with for_now(m, "_tune_ctx", lambda *_: ["own", [1280, 720], False]):
            eq(p.choice(do), None, do)
        eq(p.values()[R], "3" if do == "back" else "2", do)


@test
def a_game_that_never_says_its_resolution():
    """CONTROL: the test had none known, and there's none now. It isn't waited for: the answer is followed"""
    for do in DO:
        p = over()
        c = [*p.x["context"]]
        c[experiment.FIELDS.index("size")] = None
        p.x = {**p.x, "context": c}
        with played(p, size=None):
            eq(p.choice(do), None, do)
        eq(p.values()[R], "3" if do == "back" else "2", do)


@test
def what_waits_was_changed_by_hand():
    """The step that's waiting, S, with another value in the file by now. That isn't what learning had: taken back, it's as it was played"""
    for do in ("keep", "mine"):
        p = over()
        p.only({S: "0"})
        eq([p.choice(do), p.values()[S], p.entry()["gfx"][S]], [None, "0", "3"], do)


@test
def something_else_changed():
    """Not of its keys: the answer's followed, and that stays as they have it. Another setting by hand, the player's or the game's, another limit or another build"""
    for name, change in (("value", lambda p: p.only({T: "1"})), ("player", lambda p: (own(p.a, T, "1"), p.only({T: "1"}))), ("game", lambda p: by_the_game(p.a, T)), ("limit", limit), ("build", lambda p: updated(p.a))):
        for do in DO:
            p = over()
            change(p)
            was, theirs = p.values(), (m._load_overrides(p.a).get(GOAL) or {})
            eq(p.choice(do), None, (name, do))
            eq(p.values(), {**was, R: "3"} if do == "back" else was, (name, do))
            eq(m._load_overrides(p.a).get(GOAL) or {}, {**theirs, R: "2"} if do == "mine" else theirs, (name, do))
            eq(p.entry()["gfx"][S], "2" if do == "back" else "3", "what was waiting: there, or taken back to be worked out again")


@test
def what_waits_goes_on():
    """An answer that wasn't followed: learning is free, what was waiting is there to be accepted, and with it the player's value stays"""
    p = over()
    own(p.a, R, "1")
    p.only({R: "1"})
    eq([p.choice("back"), p.held, p.waiting()], ["the player's", False, {S: "2"}])
    p.optimize()
    eq([p.values()[S], p.values()[R]], ["2", "1"])


@test
def what_it_gave_is_told_once():
    """Learning is told what the test gave, whether its answer is followed or not, and once"""
    p = Told()
    p.play(2)
    over(p, S)
    p.only({S: "1"})
    eq(p.choice("back"), "changed")
    a = tell(tell([], p.x), p.x)
    eq([len(a), a[0]["key"], a[0]["from"], a[0]["to"]], [1, S, "3", "2"])
    n = json.dumps(p.notes)
    p.choice("back")
    eq(json.dumps(p.notes), n)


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
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900], flush=True)
    print(f"{ran - bad}/{ran} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
