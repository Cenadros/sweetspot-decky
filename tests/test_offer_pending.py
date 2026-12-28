"""A test that's offered while today's learning has its own step waiting (docs/design/b06/PENDING.md): what's offered and what may be applied, by three ways of doing it, side by side. A bench: nothing here is in the plugin, nor connected.
The learning is the plugin's own, at work but while a test is accepted. Made-up games in a folder of the run's own. Usage: python3 tests/test_offer_pending.py"""
import contextlib
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import eq, saved, updated  # noqa: E402
from test_plan_exit import ASK, Player, says  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from watch_bench import GOAL, IO, R, S, T, m, observed, tree  # noqa: E402

from advisor import experiment, gains, proposals  # noqa: E402

TESTS, DAY = [], 24 * 3600


def test(f):
    TESTS.append(f)
    return f


def alone(look: dict, values: dict) -> dict:
    """What's waiting set apart, only to look: as if Optimize's own were what the file has. Nothing's written, nor taken from what's learned."""
    return {**look, "entries": [{**e, "value": values[e["key"]]} if values.get(e["key"]) is not None and not m._same_value(e.get("value"), values[e["key"]]) else e for e in look["entries"]]}


@contextlib.contextmanager
def apart(on=True):
    real = observed.prints.steps
    if on:
        observed.prints.steps = lambda look, io, rows, values: real(alone(look, values), io, rows, values)
    try:
        yield
    finally:
        observed.prints.steps = real


class Desk(Player):
    """One game, its player, and whoever would keep its test. How:
    "whole": as it is. A test is applied by Optimize, that writes all that's recommended. Its offer counts on that: with something else waiting there's none.
    "mixed": the negative control. It's offered as if nothing were waiting, and Optimize writes both.
    "reserve": it's offered with what's waiting set apart; to accept it, it's looked at again; from then on learning waits, and only its own keys are written. What was waiting isn't moved from where it is."""

    def __init__(self, how, **k):
        super().__init__(held=False, **k)
        self.how, self.x, self.o = how, None, None

    @property
    def held(self):
        return experiment.holds_learning(self.x)

    @held.setter
    def held(self, _):
        pass

    def entry(self) -> dict:
        return saved(m._tune_get(self.a, GOAL) or {})

    def waiting(self) -> dict:
        """What Optimize would change now"""
        there = self.values()
        return {f["key"]: f["value"] for f in m._load_profile(self.a)["presets"][GOAL]["files"] if not m._same_value(there[f["key"]], f["value"])}

    def optimize(self):
        r = B.run(m.Plugin().apply_graphics(self.a, GOAL))
        assert r["ok"], r

    def ask(self, asked=ASK, **k) -> dict | None:
        """→ the test there'd be, noted as offered"""
        with apart(self.how != "whole"):
            self.o = self.choose(asked=asked, **k)
        p, g = self.o["proposal"], self.game
        if not p or not p["test"]:
            return None
        e, now = p["test"], self.rows[-1]
        return experiment.offer("t", e, g["values"], [gains.print_of(now), g["prints"][gains.fingerprint(e["values"])][0]], g["whole"], g["files"], gains.context(now), self.rows, g["mark"])

    def accept(self, x: dict, place="the harbour") -> str | None:
        """→ why not, if it isn't what'd be offered now: it's gone then, and nobody accepted another. It's asked of how it is, and not of whether something's waiting"""
        e = x["exp"]
        y = self.ask({"kind": "gfx", "key": e["key"], "dir": e["dir"]})
        if y is None or any(x[k] != y[k] for k in ("exp", "reference", "prints", "whole", "moves", "context")):
            return "changed"
        self.x = experiment.accept(y, self.t, place)
        return None

    def session(self, n=1):
        for _ in range(n):
            self.t += 3600
            self.x = saved(experiment.session(self.x, saved(self.play()), self.t, here=True))

    def only(self, moves: dict):
        """Those keys and no others, all or none"""
        f = B.file_of(self.a)
        text = f.read_text()
        for k, v in moves.items():
            text = IO["ini"][1](text, k, v)
        f.write_text(text)
        eq({k: self.values()[k] for k in moves}, moves)

    def apply(self) -> bool:
        if not experiment.may_apply(self.x, self.t):
            return False
        self.before = {**self.values()}
        moves = {k: self.x["exp"]["to"] for k in self.x["exp"]["keys"]}
        self.only(moves) if self.how == "reserve" else self.write(moves)
        self.x = experiment.applied(self.x, self.t)
        return True

    def run(self) -> dict:
        """From accepted to its end → what comes of it"""
        self.session(2)
        assert self.apply()
        for _ in range(3):
            if self.held:
                self.session()
        return experiment.outcome(self.x, self.values())

    def choice(self, do: str):
        """What the player answers once it's over. Kept: it's learned, and what was waiting for those very keys, with its check, has been answered. Back: only its own keys, and if it was the very step that was waiting and it's known for sure what it gives, that's answered too"""
        e = self.x["exp"]
        sure = self.x["end"]["result"]
        if do == "back":
            self.only(self.x["reference"])

        def answered(gt):
            g, same = gt.get("gfx") or {}, all(m._same_value((gt.get("gfx") or {}).get(k), e["to"]) for k in e["keys"])
            if do == "keep":
                gt["gfx"] = {**g, **{k: e["to"] for k in e["keys"]}}
            elif sure and same:
                gt["gfx"] = {k: v for k, v in g.items() if k not in e["keys"]}
            else:
                return
            if set(gt.get("new") or ()) & set(e["keys"]):
                gt.pop("new"), gt.pop("dir", None)
            if (gt.get("check") or {}).get("key") in e["keys"]:
                gt.pop("check")
        d = json.loads(m.TUNE_FILE.read_text())
        for gt in d[str(self.a)].values():
            answered(gt)
        m.TUNE_FILE.write_text(json.dumps(d))
        self.notes = saved(experiment.remember(self.notes, self.x))


def with_shadows_waiting(how, **k) -> Desk:
    p = Desk(how, **k)
    p.play(2)
    eq([p.waiting(), p.entry()["new"], p.entry()["check"]["key"]], [{S: "2"}, [S], S], "today's learning, by itself")
    return p


@test
def to_offer_isnt_to_apply():
    """With nobody saying how the file would be left (a simulation), choose offers the reflections with the shadows waiting: it's right about what to try. With the files' own prints and Optimize writing it all, nobody could apply it by itself, and it isn't offered. Set apart, it's offered, and what's waiting is as it was"""
    p = with_shadows_waiting("whole")
    was = p.entry()
    eq([p.ask(), p.o["passed"][0]["why"]], [None, "print_unknown"])
    g = {k: v for k, v in p.game.items() if k not in ("print", "prints")}
    rows = [{**r, **{c: {**r[c], "gfx": {**r[c]["gfx"], "print": gains.fingerprint(p.values())}} for c in ("ctx0", "ctx1")}} for r in p.rows]
    o = proposals.choose(rows, {**g, "context": [*g["context"]], "pending": [S]}, asked=ASK)
    eq(o["why"], "graphics_differ", "how it's played now goes by the same name")
    ctx = [*g["context"]]
    ctx[ctx.index(gains.print_of(p.rows[-1]))] = gains.fingerprint(p.values())
    o = proposals.choose(rows, {**g, "context": ctx, "pending": [S]}, asked=ASK)
    eq([says(o), o["proposal"]["uncompared"]], [("test", {R: "2"}, "cost"), False])
    p.how = "reserve"
    before = tree()
    x = p.ask()
    eq([x["state"], x["exp"]["keys"], p.entry(), p.held, tree() == before], ["offered", [R], was, False, True], "only looked at")


@test
def by_each_way():
    """Another setting's test, with the shadows waiting. Whole: it's never offered, however long it's played, and learning learns nothing either till the player answers. Mixed: two changes, no session counts, and learning waits for nothing. Reserve: it concludes of the reflections alone, and the shadows wait as they were"""
    p = with_shadows_waiting("whole")
    was = p.entry()
    for _ in range(5):
        p.play()
        eq([p.ask(), p.entry()], [None, was])
    p = with_shadows_waiting("mixed")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    p.session(4)
    eq([{k for k in (S, R) if p.values()[k] != p.before[k]}, p.x["state"], len(p.x["sides"][1]), {q["why"] for q in p.x["thrown"]}], [{S, R}, "applied", 0, {"other_graphics"}], "nothing's put down to one of them; and it'd be so for its 14 days")
    p = with_shadows_waiting("reserve")
    was = p.entry()
    eq(p.accept(p.ask()), None)
    r = p.run()
    eq([{k for k in p.before if p.values()[k] != p.before[k]}, r["conclusion"]["state"], r["conclusion"]["confidence"], p.x["thrown"]], [{R}, "better", "strong", []])
    eq([p.entry(), p.waiting()[S]], [was, "2"], "it hasn't been moved, nor written")
    p.choice("keep")
    e = p.entry()
    eq([e["gfx"], e["new"], p.waiting()], [{S: "2", R: "2"}, [S], {S: "2"}], "kept, and the shadows are still there to be accepted")


@test
def what_was_waiting_isnt_checked_by_two():
    """After it, the shadows are accepted. Their check was begun with the reflections at another value: with these kept it's let go, by the plugin's own rule, and they aren't credited with the FPS of the others: what's checked next is another step, from its own sessions. Gone back, it goes on, and says what the shadows gave: nothing"""
    for do in ("keep", "back"):
        p = with_shadows_waiting("reserve")
        eq(p.accept(p.ask()), None)
        p.run()
        p.choice(do)
        eq(p.waiting(), {S: "2"})
        p.optimize()
        p.play(2)
        e = p.entry()
        ck = e.get("check")
        eq([bool(e.get("checked")), bool(e.get("cpu_limited")), ck and [ck["key"], ck["before"], ck["after"], ck["base"]]], [False, do == "back", None if do == "back" else [S, "2", [], 48]], do)


@test
def the_very_same_setting():
    """The step that's waiting is the one to try: the test is its answer. Nothing given, for sure: it goes back, and it isn't waiting any more. Kept, it's in place. Stopped half way, or with only a hint, nobody answered it, and it's there still"""
    ask = {"kind": "gfx", "key": S, "dir": "down"}
    for do, place, stop, left in (("back", "the harbour", False, {}), ("keep", "the harbour", False, {}), ("back", None, False, {S: "2"}), ("back", "the harbour", True, {S: "2"})):
        p = with_shadows_waiting("reserve")
        eq(p.accept(p.ask(ask), place), None)
        if stop:
            p.session(2)
            assert p.apply()
            p.session()
            p.x = experiment.stop(p.x)
        else:
            p.run()
        eq(p.held, False)
        p.choice(do)
        e = p.entry()
        eq([p.waiting(), "new" in e, "check" in e, p.values()[S]], [left, bool(left), bool(left), "2" if do == "keep" else "3"], (do, place, stop))
        n = len(e["votes"])
        p.play()
        eq(len(p.entry()["votes"]) - n, 0 if left else 1, "with nothing waiting, learning goes on")


@test
def another_step_of_the_same_setting():
    """Very short of FPS, today's asks for two steps. One is tried: kept, it's the one there is, and the two aren't waiting, nor is their check left to be answered by one"""
    p = Desk("reserve")
    p.share = lambda: 0.70
    p.play(2)
    eq([p.waiting(), p.entry()["check"]["steps"]], [{S: "1"}, -2])
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.run()
    p.choice("keep")
    e = p.entry()
    eq([p.values()[S], e["gfx"], p.waiting(), "check" in e, "new" in e], ["2", {S: "2"}, {}, False, False])


def grouped(how) -> Desk:
    """S and R go together"""
    p = Desk(how)
    f = m.PROFILES_DIR / f"{p.a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        if e["key"] in (S, R):
            e["label"] = "Same"
    f.write_text(json.dumps(d))
    p.optimize()
    return p


@test
def some_that_go_together():
    """The two wait as one, and another one is tried: both are still there. If one of them is the player's by now, or the game's, it's never tried by halves; and a test of the two that was offered before that is gone when it's accepted"""
    down = {"kind": "gfx", "key": S, "dir": "down"}
    p = grouped("reserve")
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})
    x = p.ask(down)
    eq(x["exp"]["keys"], [S, R])
    eq(p.accept(p.ask({"kind": "gfx", "key": T, "dir": "down"})), None)
    p.run()
    eq([{k for k in p.before if p.values()[k] != p.before[k]}, p.x["end"]["result"]["state"]], [{T}, "same"])
    p.choice("back")
    eq([p.waiting(), p.x["thrown"]], [{S: "2", R: "2"}, []])
    for takes in (own, by_the_game):
        p = grouped("reserve")
        p.play(2)
        x, was = p.ask(down), p.values()
        takes(p.a, R, "3") if takes is own else takes(p.a, R)
        eq([p.accept(x), p.x, p.values()], ["changed", None, was], takes.__name__)
        p.play(2)
        eq(p.ask(down), None)
        assert p.o["passed"][0]["why"] in ("group_split", "the_games"), p.o["passed"]


@test
def what_changes_before_its_accepted():
    """What's waiting doesn't change what's tried nor from where: with it there or come since, the offer is good. The file, the build, the limit or whose it is do change it: it's gone, nothing's accepted in its place, learning never waited and what was waiting is there"""
    p = Desk("reserve")
    p.held, p.x = False, {"state": "accepted"}  # (two sessions that learning doesn't get to see)
    p.play(2)
    p.x = None
    x = p.ask()
    eq(p.waiting(), {})
    p.play(2)
    eq([p.waiting(), p.accept(x)], [{S: "2"}, None], "still good")
    eq([len(p.x["before"]), p.x["before"][-1]["id"]], [3, p.rows[-1]["id"]], "and it goes by the last ones played, not by those it was offered with")

    def limit(p):
        p.limit = 17
        m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 17})
    for name, change, waits in (("build", lambda p: updated(p.a), {S: "2"}), ("limit", limit, {S: "2"}), ("file", lambda p: p.optimize(), {}), ("theirs", lambda p: own(p.a, R, "3"), {S: "2"}), ("the game's", lambda p: by_the_game(p.a, R), {S: "2"})):
        p = with_shadows_waiting("reserve")
        x = p.ask()
        change(p)
        p.play()
        eq([p.accept(x), p.held, p.waiting()], ["changed", False, waits], name)


@test
def said_no_or_left():
    """Turned down: learning never waited, and what's waiting is there. Left before it's written, or after: only its own is undone, and learning is free at once"""
    p = with_shadows_waiting("reserve")
    was, there = p.entry(), p.values()
    p.ask()
    p.log = saved(proposals.answer(p.log, p.o["proposal"], "refused")["log"])
    eq([p.entry(), p.values(), p.held], [was, there, False])
    for applied in (False, True):
        p = with_shadows_waiting("reserve")
        was, there = p.entry(), p.values()
        eq(p.accept(p.ask()), None)
        eq(p.held, True)
        p.session(2)
        if applied:
            assert p.apply()
            p.session()
        p.x = experiment.stop(p.x)
        eq([p.held, p.entry()], [False, was])
        if applied:
            p.choice("back")
        eq([p.values(), p.waiting()], [there, {S: "2"}])


@test
def nobody_goes_on_with_it():
    """Accepted and never played, or applied and left: at 14 days it's over by itself, learning is free and what was waiting is there"""
    for applied in (False, True):
        p = with_shadows_waiting("reserve")
        was = p.entry()
        eq(p.accept(p.ask()), None)
        if applied:
            p.session(2)
            assert p.apply()
        p.x = experiment.tick(p.x, p.t + 14 * DAY)
        eq([p.x["end"]["why"], p.held, p.entry()], ["idle", False, was])


@test
def the_build_changes_half_way():
    """It ends there, with nothing concluded of two versions. What was waiting is still recommended; its check, begun in the other, is the plugin's to let go"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    updated(p.a)
    p.session()
    eq([p.x["end"]["why"], p.x["end"]["result"], p.x["end"]["hint"], p.held], ["another_version", None, None, False])
    p.choice("back")
    p.play()
    eq([p.waiting(), "check" in p.entry(), p.notes], [{S: "2"}, True, {}], "with it waiting, the file isn't as what's recommended, and no session is looked at")
    p.optimize()
    p.play()
    eq(p.entry().get("check"), None)


@test
def optimize_in_the_middle():
    """The player presses it with the test on: it writes the priority's, the shadows too. The test is over as theirs, with nothing concluded, and nothing's put down to either"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    p.session()
    p.optimize()
    eq([p.values()[S], p.values()[R]], ["2", "3"])
    p.ask()
    o = proposals.choose(p.rows, p.game, test=p.x)
    eq([o["edited"], o["exits"]], [[R], []])
    p.x = experiment.edited(p.x, o["edited"])
    eq([p.x["end"]["why"], p.x["end"]["result"], p.x["end"]["hint"], p.held], ["edited", None, None, False])


@test
def a_check_that_was_open():
    """The shadows are in place and being checked, with one session of the two, and the limit is another now: their check waits for the one it had, and meanwhile learning, as it is, learns nothing. Waiting for it before accepting a test would be waiting for ever. Not waiting: gone back, the check is as it was, and goes on at its limit; kept, it's let go"""
    for do in ("back", "keep"):
        p = with_shadows_waiting("reserve")
        p.optimize()
        p.play()
        eq(len(p.entry()["check"]["after"]), 1)
        p.limit = 17
        m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 17})
        was = p.entry()
        p.play(4)
        eq(p.entry(), was, "the plugin as it is, with no test: nothing's learned, and nothing's said")
        eq(p.accept(p.ask()), None)
        r = p.run()
        eq([r["conclusion"]["state"], p.entry()], ["better", was])
        p.choice(do)
        p.limit = 15
        m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 15})
        p.play()
        e = p.entry()
        eq(["check" in e, bool(e.get("cpu_limited")), bool(e.get("checked"))], [False, do == "back", False], do)


@test
def never_two_changes_and_nothing_lost():
    """Every way out, from every moment, with the shadows waiting: what a test wrote is only its own, and what was waiting is waiting"""
    for applied, end in itertools.product((False, True), ("stop", "idle", "build")):
        p = with_shadows_waiting("reserve")
        was, there = p.entry()["gfx"], p.values()
        eq(p.accept(p.ask()), None)
        if applied:
            p.session(2)
            assert p.apply()
            eq({k for k in there if p.values()[k] != there[k]}, {R})
        if end == "build":
            updated(p.a)
            p.session()
        p.x = experiment.stop(p.x) if end == "stop" else experiment.tick(p.x, p.t + 20 * DAY) if end == "idle" else p.x
        eq(p.held, False, (applied, end))
        if applied:
            p.choice("back")
        eq([p.values(), p.entry()["gfx"], p.waiting()], [there, was, {S: "2"}], (applied, end))


def main():
    bad = 0
    for f in TESTS:
        if sys.argv[1:] and f.__name__ not in sys.argv[1:]:
            continue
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
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
