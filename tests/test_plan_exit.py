"""The plan's exit for block 06, from end to end (docs/PLAN_OPTIMIZACION.es.md; docs/design/b06/README.md, "The plan's exit"): shadows that give nothing, reflections that clearly do, and what's proposed next. The real modules, none of them
connected (observed, prints, proposals, experiment, gains), over the sessions and files of the plugin's backend. What nobody does yet, taking what one says to the next, is done here (Player). Made-up games in a folder of the run's own.
Usage: python3 tests/test_plan_exit.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq, saved, updated  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from watch_bench import GOAL, R, S, T, gather, game, m, play  # noqa: E402

from advisor import evidence, experiment, gains, powersearch, proposals  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


class Player:
    """Plays a game where each step of the reflections gives FPS and nothing else does, and accepts what's proposed. held: today's learning is stopped whole, its votes too, all along: more than INTEGRATION asks for, that only has it wait from when a test is accepted.
    What goes from one module to the next goes out as JSON and comes back."""

    def __init__(self, held=True, limit=15, values=("3", "3", "3")):
        self.a, self.notes, self.log, self.t, self.limit = game(tuple(zip((S, R, T), values)), limit=limit), {}, [], 0, limit
        self.held, self.gpu, self.watts = held, 97, 10.0

    def values(self) -> dict:
        return m._read_values(self.a, m._load_profile(self.a)["capture"])

    def share(self) -> float:
        """Of its target"""
        return 0.76 + 0.04 * (3 - int(self.values()[R]))

    def play(self, n=1):
        """n sessions, short of its target with the GPU busy → the last one, as it's kept"""
        real = m.Plugin._learn_from

        async def waits(*_, **__):
            return None
        m.Plugin._learn_from = waits if self.held else real
        try:
            for _ in range(n):
                play(self.a, self.share(), self.gpu, watts=self.watts)  # (from 46 to 53 of 60: nearer, nobody would know what it's short of; further, today's learning goes two steps, and that comes first)
        finally:
            m.Plugin._learn_from = real
        return m._sessions_all()[str(self.a)][-1]

    def look(self, notes=None, **k):
        """What'd be proposed now, from two more sessions as it is"""
        self.play(2)
        return self.choose(notes, **k)

    def choose(self, notes=None, **k):
        rows = saved(m._sessions_all()[str(self.a)])
        self.rows, self.game = rows, saved({**gather(B.plugin(), self.a, rows[-1], {}), "steps": powersearch.steps_of(7, 29, 2), "power": {"limit": self.limit, "source": "steam", "auto": False}, "context": evidence.same_config(rows[-1])})
        return proposals.choose(rows, self.game, self.log, notes=self.notes if notes is None else notes, **k)

    def write(self, moves: dict):
        """Optimize writes it, by way of what's recommended: here a test's change goes there before it's kept, and it shouldn't once it's connected"""
        d = json.loads(m.TUNE_FILE.read_text()) if m.TUNE_FILE.exists() else {}
        e = d.setdefault(str(self.a), {}).setdefault(HERE, {})
        e["gfx"] = {**(e.get("gfx") or {}), **moves}
        m.TUNE_FILE.write_text(json.dumps(d))
        r = B.run(m.Plugin().apply_graphics(self.a, GOAL))
        assert r["ok"], r

    def tries(self, o: dict, place="the harbour", do=None) -> dict:
        """The test it proposes, from its offer to its end, and what's done with it ("leave": nothing's chosen, and the change stays in the file) → how it ended. during: what the file had meanwhile"""
        p, g, rows = o["proposal"], self.game, self.rows
        e = p["test"]
        x = experiment.offer("t", e, g["values"], [gains.print_of(rows[-1]), g["prints"][gains.fingerprint(e["values"])][0]], g["whole"], g["files"], gains.context(rows[-1]), rows, g["mark"])
        x = experiment.accept(x, self.t, place)

        def on(x):
            self.t += 3600
            return saved(experiment.session(x, saved(self.play()), self.t, here=place and True))
        for _ in range(3):
            if not experiment.may_apply(x, self.t):
                x = on(x)
        assert experiment.may_apply(x, self.t)
        self.write(p["moves"])
        self.during = self.values()
        x = experiment.applied(x, self.t)
        for _ in range(3):
            if x["state"] == "applied":
                x = on(x)
        eq([x["state"], x["thrown"]], ["ended", []], "every session counted, by the files' own prints")
        said = experiment.outcome(x, self.values())
        self.notes = saved(experiment.remember(self.notes, x))
        if said["hint"]:  # (as watching notes it)
            self.notes = saved(gains.conclude(self.notes, x["exp"], said["hint"], x["context"]))
        do = do or said["offers"][0]["do"]
        self.log = saved(proposals.answer(self.log, p, "kept" if do == "keep" else "ended")["log"])
        if do == "back":
            self.write(next(q for q in said["offers"] if q["do"] == "back")["values"])
        return said


def says(o):
    p = o["proposal"]
    return p and (p["source"], p["moves"], (p["test"] or {}).get("hypothesis"))


def learned() -> Player:
    """Shadows tried, and back; reflections tried, and kept"""
    p = Player()
    o = p.look()
    eq(says(o), ("test", {S: "2"}, "cost"), "nobody knows yet: the usual order")
    r = p.tries(o)
    eq([r["conclusion"][k] for k in ("state", "confidence")] + [r["offers"][0]["do"]], ["same", "strong", "back"])
    o = p.look()
    eq(says(o), ("test", {R: "2"}, "cost"))
    r = p.tries(o)
    eq([r["conclusion"][k] for k in ("state", "confidence")] + [r["offers"][0]["do"]], ["better", "strong", "keep"])
    eq([p.values()[k] for k in (S, R, T)], ["3", "2", "3"])
    return p


ASK = {"kind": "gfx", "key": R, "dir": "down"}


@test
def reflections_come_next():
    """With what was concluded, and in the same place. CONTROL: without it, or at another power limit, it's the shadows"""
    p = learned()
    eq(says(p.look()), ("test", {R: "1"}, "gave"))
    p.log = []
    eq(says(p.choose({})), ("test", {S: "2"}, "cost"))
    # (shadows from where nobody tried them: that they were already played isn't why they don't come)
    p.write({S: "2"})
    p.look()
    eq([says(p.choose()), says(p.choose({}))], [("test", {R: "1"}, "gave"), ("test", {S: "1"}, "cost")])
    p.limit = 17
    m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 17})
    eq(says(p.look()), ("test", {S: "1"}, "cost"), "another limit is another question")


def drop(p):
    """Nothing's theirs any more"""
    B.run(m.Plugin().clear_overrides(p.a, GOAL))
    p.write({})


@test
def whats_the_players_or_the_games_stays():
    """However much it gave: another one is proposed, that nobody knows of, and not the shadows, that gave nothing; and trying that one leaves theirs as they set it. With that one theirs too, nothing: the shadows' step was already tried. Theirs no more, or the game's no more, it comes first again"""
    p = learned()
    own(p.a, R, "0")  # (not 1: what was played already isn't gone to again)
    p.write({})
    o = p.look()
    eq([says(o), p.values()[R]], [("test", {T: "2"}, "cost"), "0"])
    log, p.log = p.log, []
    eq([says(p.choose()), says(p.choose({}))], [("test", {T: "2"}, "cost"), ("test", {S: "2"}, "cost")], "by what's noted, and not for having been answered")
    p.log = log
    x = p.choose(asked=ASK)
    eq([x["proposal"], x["why"], x["passed"]], [None, "cant_now", []])
    r = p.tries(p.choose())
    eq([r["offers"][0]["do"], [p.during[k] for k in (S, R, T)], [p.values()[k] for k in (S, R, T)]], ["back", ["3", "0", "2"], ["3", "0", "3"]], "written, and written back: theirs isn't what was learned, and stays")
    own(p.a, T, "3")
    eq(says(p.look()), None)
    drop(p)
    eq([p.values()[R], says(p.look())], ["2", ("test", {R: "1"}, "gave")])
    p = learned()
    by_the_game(p.a, R)
    o = p.look()
    eq(says(o), ("test", {T: "2"}, "cost"))
    o = p.choose(asked=ASK)
    eq([o["proposal"], o["passed"][0]["why"]], [None, "the_games"])
    by_the_game(p.a)
    eq(says(p.look()), ("test", {R: "1"}, "gave"))


@test
def an_update_forgets_it_till_its_seen_again():
    """In build 2 it's the usual order, the player's own are still theirs, and once the reflections are concluded there they come first again. By itself the shadows would be tried first: here the player asks for the reflections"""
    p = learned()
    p.write({S: "2"})
    updated(p.a)
    eq(says(p.look()), ("test", {S: "1"}, "cost"))
    r = p.tries(p.choose(asked=ASK))
    eq([r["conclusion"]["state"], r["offers"][0]["do"], p.values()[R]], ["better", "keep", "1"])
    eq([says(p.look()), says(p.choose({}))], [("test", {R: "0"}, "gave"), ("test", {S: "1"}, "cost")])
    # the player's own, in the new one too
    p = learned()
    p.write({S: "2"})
    own(p.a, S, "1")
    p.write({})
    updated(p.a)
    o = p.look()
    eq([says(o), p.values()[S]], [("test", {R: "1"}, "gave_before"), "1"], "the next in the usual order, and it's told that it's to be seen")
    p.tries(o)
    eq([p.during[S], p.values()[S], p.values()[R]], ["1", "1", "1"])


@test
def a_hint_doesnt_put_it_first():
    """The very same gain, that stays in the file in both: with the place confirmed the reflections come next, and with nobody saying where it was played, the shadows do, as with nothing noted"""
    for place, do, then in (("the harbour", "keep", ({R: "1"}, "gave")), (None, "leave", ({S: "2"}, "cost"))):
        p = Player()
        p.look()
        r = p.tries(p.choose(asked=ASK), place, do)
        said = r["conclusion"] or r["hint"]
        eq([said["state"], said["confidence"], bool(r["conclusion"]), p.values()[R]], ["better", "strong" if place else "weak", bool(place), "2"])
        o = p.look()
        eq(says(o), ("test", *then), place)
        eq(o == p.choose({}), not place, "nothing else changes either")
    row = [x for x in p.game["rows"] if x["key"] == R]
    x = gains.propose(row, {**p.game["values"], R: "3"}, p.notes, gains.context(p.rows[-1]))
    eq([x["hypothesis"], x["hint"]["state"]], ["cost", "better"], "it's noted, and it's told of that very step")


@test
def with_todays_learning_not_waiting():
    """What's missing to connect it, seen: as two sessions agree, today's learning already has its own step recommended, before anybody accepts anything. With that pending, Optimize would write two changes, and the test of another setting isn't proposed: nobody can say how it'd be left. CONTROL: waiting, it is"""
    for held in (True, False):
        p = Player(held=held)
        p.look()
        eq((m._tune_get(p.a, GOAL).get("gfx") or {}), {} if held else {S: "2"})
        o = p.choose(asked=ASK)
        eq([says(o), [q["why"] for q in o["passed"]]], [("test", {R: "2"}, "cost"), []] if held else [None, ["print_unknown"]], held)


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
