"""What a test answered for sure, told to today's learning so that two sessions later it doesn't recommend the very same step again (docs/design/b06/ANSWERS.md). A bench: nothing here is in the plugin, nor connected, nor kept.
The learning is the plugin's own, and it's told by what decide is given: which steps each setting may take, in which order, and that something's left that nobody can answer for. Made-up games in a folder of the run's own. Usage: python3 tests/test_answers_learning.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_offer_pending import Desk, limited  # noqa: E402
from test_origin_real import HERE, eq, saved, updated  # noqa: E402
from test_group_step import own  # noqa: E402
import watch_bench as W  # noqa: E402
from watch_bench import GOAL, IO, R, S, T, m  # noqa: E402

from advisor import experiment, gains, identity, learn, observed, optimal  # noqa: E402

TESTS = []
SAME = ("context", "build", "print", "key", "keys", "dir", "from", "to")  # what an answer is about: all of it, or it says nothing


def test(f):
    TESTS.append(f)
    return f


# ---------------------------------------------------------------- what would be told

def answer_of(x: dict, mark: str | None = None) -> tuple:
    """→ (what it's about, whether that step is known for sure to give nothing or to do harm). (None, False): it says nothing for sure"""
    res, e = (x.get("end") or {}).get("result"), x["exp"]
    k = gains.key_of(x["context"], mark)
    if not gains.sure(res) or res["state"] not in ("better", "same", "worse") and not (res["state"] == "unclear" and res["why"] == "target_lost") or k is None or not experiment.own(x, mark):
        return None, False
    a, b = gains._held(res)
    bad = res["state"] in ("worse", "unclear") or (res["state"] == "same" if e["dir"] == "down" else None not in (a, b) and b < a)
    return dict(zip(SAME, (k, gains.build_of(x["context"]), x["prints"][0], e["key"], sorted(e["keys"]), e["dir"], optimal._norm(e["from"]), optimal._norm(e["to"])))), bad


def alike(a: dict, b: dict, but=()) -> bool:
    """The same question, but for that. The values, either way they're written"""
    return all(k in a and (optimal.alike(a[k], b[k]) if k in ("from", "to") else a[k] == b[k]) for k in SAME if k not in but)


def tell(answers: list, x: dict, mark: str | None = None) -> list:
    """The last answer to the very same question is the one that counts"""
    about, bad = answer_of(x, mark)
    return answers if about is None else [a for a in answers if not alike(a, about)] + ([about] if bad else [])


def with_answers(answers: list, rec: dict, scales: dict, kinds: list, ctx: dict, how: str, second: dict | None = None, mark: str | None = None) -> dict:
    """What decide is given. exact: from the very same graphics, that step isn't there. The same step from others: nobody knows there, and it only goes behind the rest.
    by_step: the control, whatever the rest of the graphics are. second: {key: [its other places]}, that Optimize moves too and the rows don't name. Undoing a raise that doesn't hold isn't asked here: decide does it first, whatever the steps are."""
    c = gains.context(rec)
    k, build, now = gains.key_of(c, mark), gains.build_of(c), gains.print_of(rec)
    if k is None or now is None:
        return ctx
    rows, behind = [], []
    up = bool(kinds) and kinds[-1] == "spare"
    for r in ctx["rows"]:
        out, later = set(), False
        for n, d in ((-1, "down"), (1, "up")):
            to = optimal.shift(scales.get(r["key"]), r["optimal"], n)
            own_ = [r["key"], *r["also"]]
            keys = sorted({*own_, *(y for x in own_ for y in (second or {}).get(x, ()))})
            about = dict(zip(SAME, (k, build, now, r["key"], keys, d, optimal._norm(r["optimal"]), optimal._norm(to))))
            hit = [a for a in answers if alike(a, about, ("print",))]
            if any(alike(a, about) for a in hit) or hit and how == "by_step":
                out.add(n)
            elif hit and (d == "up") == up:
                later = True
        r = {**r, "moves": tuple(n for n in r.get("moves", (-2, -1, 1)) if n not in out and not (n == -2 and -1 in out)), "answered": -1 in out and -1 in r.get("moves", (-1,))} if out else r
        (behind if later else rows).append(r)
    return {**ctx, "rows": [*behind, *rows] if up else [*rows, *behind]}


def decided(kinds: list, ctx: dict, checked: bool = False) -> dict | None:
    """With all that's left already answered, nothing's known of what's missing: neither more watts for that, nor "it can't". It's said that the cause isn't known.
    checked: its own check had already seen that lowering didn't help (cpu_limited). Then main.py puts the next lower FPS in whatever says that the cause isn't known: what that check said stays as it is, and it isn't said again for having nothing left"""
    left = [r for r in ctx["rows"] if r.get("answered") and not r.get("lowest") and -1 not in r["moves"]]
    d = learn.decide(kinds, {**ctx, "apart": ctx.get("apart") or bool(left)})
    return d or ({"kind": "cause_pending"} if left and not checked and not ctx.get("apart") and learn.decide(kinds, ctx) else None)  # (only where it'd have gone on to the watts, or to "it can't")


class Told(Desk):
    """how: "nothing" (as it is), "cpu_limited" (as its own check notes it), "by_step", "exact" (the proposed one), "by_default" (the same, and what's answered counts as being at its lowest: the control)"""

    def __init__(self, how="exact", **k):
        super().__init__("reserve", **k)
        self.told, self.answers, self.stale = how, [], False

    def play(self, n=1):
        real, decide, now = m.Plugin._learn_from, m.learn.decide, {}

        async def learns(p, appid, rec, *a, **k):
            now["rec"] = saved(rec)
            return await real(p, appid, rec, *a, **k)

        def asks(kinds, ctx):
            if self.told not in ("by_step", "exact", "by_default"):
                return decide(kinds, ctx)
            m.learn.decide = decide  # (decided asks the plugin's own)
            try:
                scales, prof = m._optimal_table(self.a, GOAL).get("scales") or {}, m._load_profile(self.a)
                second = observed._along((m._graphics_parts(self.a, prof["capture"], prof) or {}).get("mirrors"))  # (each says the other)
                ctx = with_answers(self.answers, now["rec"], scales, kinds, ctx, self.told, second)
                return decide(kinds, ctx) if self.told == "by_default" else decided(kinds, ctx, bool(self.entry().get("cpu_limited")))
            finally:
                m.learn.decide = asks
        m.Plugin._learn_from, m.learn.decide = learns, asks
        try:
            return super().play(n)
        finally:
            m.Plugin._learn_from, m.learn.decide, self.stale = real, decide, False

    def answered(self, key, dir_="down", do="back", place="the harbour", stop=False) -> str | None:
        """A whole test of it, and what the player does → what it was found to give"""
        if self.stale:
            self.play()  # (how it's played now is what the last session says)
        eq(self.accept(self.ask({"kind": "gfx", "key": key, "dir": dir_}), place), None)
        if stop:
            self.session(2)
            assert self.apply()
            self.session()
            self.x = experiment.stop(self.x)
        else:
            self.run()
        self.choice(do)
        self.stale = do == "back"
        self.answers = saved(tell(self.answers, self.x))
        res = self.x["end"]["result"]
        if self.told == "cpu_limited" and res and res["state"] != "better":
            self.note(cpu_limited={"label": key, "base": 46.0, "after": 46.0})
        return res and res["state"]

    def note(self, **k):
        d = json.loads(m.TUNE_FILE.read_text())
        d[str(self.a)][HERE].update(k)
        m.TUNE_FILE.write_text(json.dumps(d))

    def next(self, most=5) -> dict:
        """What it comes to recommend, within that many sessions"""
        for _ in range(most):
            if self.waiting():
                break
            self.play()
        return self.waiting()


def useless_shadows(how="exact", **k) -> Told:
    p = Told(how, **k)
    p.play(2)
    eq(p.waiting(), {S: "2"})
    eq(p.answered(S), "same")
    eq([p.waiting(), p.values()[S]], [{}, "3"])
    return p


# ---------------------------------------------------------------- what it comes to

@test
def by_each_way():
    """As it is, two sessions later the shadows are recommended again. Noted as its own check does, it isn't, but nor are the reflections, that do give something. Told what was answered, it goes on to the reflections"""
    for how, then in (("nothing", {S: "2"}), ("cpu_limited", {}), ("by_step", {R: "2"}), ("exact", {R: "2"})):
        p = useless_shadows(how)
        p.play(2)
        eq(p.waiting(), then, how)
        if how == "cpu_limited":
            p.play(4)
            eq([p.waiting(), p.entry()["note"]["kind"]], [{}, "cause_pending"])


@test
def its_never_lost():
    """All it recommends from there on, accepted each time. exact: with other graphics nobody knows what the shadows give, so they come back, but once there's nothing else. by_step: never again, though they were only tried once and with others"""
    for how in ("exact", "by_step"):
        p, seen = useless_shadows(how), []
        p.share = lambda p=p: (0.88, 0.85, 0.81, 0.76)[int(p.values()[R])]
        for _ in range(12):
            n = p.next()
            if not n:
                break
            seen += [list(n)]
            p.optimize()
        assert [R] == seen[0], seen
        first = [i for i, k in enumerate(seen) if S in k]
        if how == "by_step":
            eq(first, [], seen)
        else:
            assert first and {k for x in seen[:first[0]] for k in x} == {R, T}, seen


@test
def a_raise_that_did_harm():
    """There's room, the shadows went up and the target was lost. As it is, they're recommended up again. Told, it spends the room on the other thing it has"""
    for how, new in (("nothing", [S]), ("exact", ["watts"])):
        p = Told(how, values=("0", "1", "3"))
        p.share, p.gpu, p.watts = lambda p=p: 1.0 if p.values()[S] == "0" else 0.8, 55, 9.0
        p.play(2)
        eq(p.waiting(), {S: "1"})
        eq(p.answered(S, "up"), "worse")
        eq([p.waiting(), "new" in p.entry()], [{}, False])
        p.play(2)
        eq(p.entry()["new"], new, how)
    # with another that can go up: that one. And from other graphics, it goes behind it
    for by_hand in (False, True):
        p = Told(values=("0", "0", "3"))
        p.share, p.gpu, p.watts = lambda p=p: 1.0 if p.values()[R] == "0" else 0.8, 55, 9.0
        p.play(2)
        eq(p.waiting(), {R: "1"})
        eq(p.answered(R, "up"), "worse")
        if by_hand:
            own(p.a, T, "2")
            p.only({T: "2"})
        p.play(2)
        eq(p.waiting(), {S: "1"}, by_hand)


@test
def only_from_where_it_was_tried():
    """Another limit, another build: nobody asked there, and it's recommended as always. Back where it was, it's known still"""
    p = useless_shadows()
    limited(p, 17)
    p.play(2)
    eq(p.waiting(), {S: "2"}, "another limit")
    p = useless_shadows()
    f = m.STEAM / f"steamapps/appmanifest_{p.a}.acf"
    was = f.read_text()
    updated(p.a)
    p.play()
    f.write_text(was)
    p.play(2)
    eq(p.waiting(), {R: "2"}, "the build it was tried in, again")
    p = useless_shadows()
    updated(p.a)
    p.play(2)
    eq(p.waiting(), {S: "2"}, "another build")
    p = useless_shadows()
    limited(p, 17)
    p.play()
    limited(p, 15)
    p.play(2)
    eq(p.waiting(), {R: "2"}, "back at its own")


@test
def another_value_of_the_same_setting():
    """From 3 to 2 it gave nothing. From 2 to 1 is another question"""
    p = useless_shadows()
    p.note(gfx={S: "2"})
    p.only({S: "2"})
    eq(p.waiting(), {})
    p.play(2)
    eq(p.waiting(), {S: "1"})


@test
def the_other_way():
    """Down it gave nothing: that says nothing of going up"""
    p = Told(values=("1", "1", "3"))
    p.play(2)
    eq(p.waiting(), {S: "0"})
    eq(p.answered(S), "same")
    p.note(gfx={S: "0"})
    p.only({S: "0"})
    p.share, p.gpu, p.watts = lambda: 1.0, 55, 9.0
    p.play(2)
    eq(p.waiting(), {S: "1"})


@test
def what_isnt_for_sure():
    """A hint, or a test that was left: nothing is told, and it's as it was"""
    for k in ({"place": None}, {"stop": True}):
        p = Told()
        p.play(2)
        eq(p.answered(S, **k), None)
        eq([p.answers, p.waiting()], [[], {S: "2"}], "nobody answered it: it's still there")
    # and a hint after something that was known for sure doesn't take it away
    p = useless_shadows()
    was = p.answers
    eq(p.answered(S, place=None), None)
    eq(p.answers, was)
    # the build changes half way
    p = Told()
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    p.session(2)
    assert p.apply()
    updated(p.a)
    p.session()
    eq([p.x["end"]["why"], tell([], p.x)], ["another_version", []])


@test
def one_thats_useful():
    """It gave something: nothing is held back, kept or not. Gone back, today's learning may recommend it again: that the player didn't want it isn't a result"""
    p = Told()
    p.play(2)
    eq([p.answered(R), p.answers, p.waiting()], ["better", [], {S: "2"}])
    p = useless_shadows()
    eq([p.answered(R, do="keep"), len(p.answers), p.values()[R]], ["better", 1, "2"])
    eq(p.next(), {R: "1"}, "and it goes on with it, the shadows behind")
    p = useless_shadows()
    eq([p.answered(R), len(p.answers), p.next()], ["better", 1, {R: "2"}], "gone back")


@test
def the_player_asks_for_it():
    """What was answered holds back what learning recommends by itself, and not the player. They ask for it: it's offered. The last answer is the one that counts"""
    p = useless_shadows()
    p.play(2)
    p.share = lambda: 0.76 + 0.06 * (3 - int(p.values()[S]))  # (it gives something by now)
    eq([len(p.answers), p.answered(S)], [1, "better"])
    eq(p.answers, [])


@test
def the_players_own():
    """They lower the shadows by hand: they stay as they put them, and nobody moves them. Another by hand: the graphics are others, so the shadows aren't ruled out, and go behind"""
    p = useless_shadows()
    own(p.a, S, "2")
    p.only({S: "2"})
    p.play(2)
    eq([p.values()[S], p.waiting()], ["2", {R: "2"}])
    p = useless_shadows()
    own(p.a, T, "2")
    p.only({T: "2"})
    p.play(2)
    eq([p.waiting(), len(p.answers)], [{R: "2"}, 1])
    now = p.rows[-1]
    assert gains.print_of(m._sessions_all()[str(p.a)][-1]) != p.answers[0]["print"], now


@test
def going_back_from_a_raise():
    """What's undone is never held back. The shadows were raised by learning, and with something heavier it falls short: they go back, with an answer about that very step or without"""
    for told in (False, True):
        p = Told(values=("0", "1", "3"))
        p.share, p.gpu, p.watts = lambda: 1.0, 55, 9.0
        p.play(2)
        eq(p.waiting(), {S: "1"})
        p.optimize()
        p.play()
        p.share, p.gpu, p.watts = lambda: 0.8, 97, 10.0
        p.play()
        if told:
            rec = m._sessions_all()[str(p.a)][-1]
            c = gains.context(rec)
            p.answers = [dict(zip(SAME, (gains.key_of(c), gains.build_of(c), gains.print_of(rec), S, [S], "down", "1", "0")))]
            ctx = {"rows": [{"key": S, "also": [], "moves": (-1, 1), "optimal": "1"}]}
            eq(with_answers(p.answers, rec, m._optimal_table(p.a, GOAL)["scales"], ["gpu", "gpu"], ctx, "exact")["rows"][0]["moves"], (1,), "it is about it")
        p.play()
        eq([p.waiting(), p.entry()["dir"]], [{S: "0"}, "back"], told)
        if not told:
            eq([p.answered(S), p.waiting(), p.entry()["dir"]], ["same", {S: "0"}, "back"], "tried, and it gave nothing: it's still there, for the player to say")


@test
def an_undo_of_its_own_check():
    """The step was accepted, its own check says that it didn't help, and going back is waiting. That isn't asked of anybody: it stays"""
    p = useless_shadows()
    p.play(2)
    eq(p.waiting(), {R: "2"})
    p.share = lambda: 0.76
    rec = m._sessions_all()[str(p.a)][-1]
    p.optimize()
    p.play()
    now = m._sessions_all()[str(p.a)][-1]
    p.answers += [{**p.answers[0], "key": R, "keys": [R], "dir": "up", "from": "2", "to": "3", "print": gains.print_of(now)}]  # (as if somebody had tried that)
    assert gains.print_of(now) != gains.print_of(rec)
    p.play()
    eq([p.waiting(), p.entry()["dir"]], [{R: "3"}, "undo"])


@test
def whats_waiting():
    """The shadows wait. The reflections are tried, give nothing, and are gone back from: what waits is as it was, whole. Accepted, its check goes on; and the reflections aren't recommended from where they were tried"""
    p = Told()
    p.share = lambda: 0.76 + 0.06 * (3 - int(p.values()[S]))
    p.play(2)
    was = p.entry()
    eq([p.answered(R), p.entry(), p.waiting(), len(p.answers)], ["same", was, {S: "2"}, 1])
    p.optimize()
    p.play(2)
    eq([bool(p.entry().get("checked")), "check" in p.entry()], [True, False])
    eq(p.next(), {S: "1"})


def grouped(p: Told, label="Same"):
    f = m.PROFILES_DIR / f"{p.a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        if e["key"] in (S, R):
            e["label"] = label or e["key"]
    f.write_text(json.dumps(d))


@test
def some_that_go_together():
    """The two gave nothing together. Together they aren't recommended again; if by now each goes by itself, that was never asked. And what one gave by itself says nothing of the two"""
    p = Told()
    p.share = lambda: 0.76
    grouped(p)
    p.optimize()
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})
    eq([p.answered(S), p.answers[0]["keys"], p.waiting()], ["same", sorted([S, R]), {}])
    p.play(2)
    eq(p.waiting(), {T: "2"})
    p.note(gfx={}, new=[], votes=[])
    p.note(check=None)
    grouped(p, None)
    p.play(2)
    eq(p.waiting(), {S: "2"})
    p = useless_shadows()
    grouped(p)
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})


@test
def nothing_left():
    """The three gave nothing. It isn't said that it can't, nor are more watts recommended for that: the cause isn't known, and it's said once. At another limit it begins again. CONTROL: as if they were at their lowest, it'd be watts"""
    p = Told()
    p.share = lambda: 0.76
    p.play(2)
    for k in (S, R, T):
        eq(p.answered(k), "same", k)
    p.play(4)
    e = p.entry()
    eq([p.waiting(), e.get("new"), e.get("watts"), e["note"]["kind"], "fps" in e["note"]], [{}, None, None, "cause_pending", False])
    with_none = {"rows": [{"key": k, "category": "shadows", "moves": (), "lowest": False, "highest": False} for k in (S, R, T)], "limit": 15, "min_w": 7, "max_w": 30, "step_w": 2, "priority": GOAL}
    eq(learn.decide(["gpu", "gpu"], with_none), {"kind": "power", "watts": 17})
    limited(p, 17)
    p.play(2)
    eq(p.waiting(), {S: "2"})


def one_left(how="exact", **k) -> Told:
    """The rest is at its lowest, and the only one that could go down is known to give nothing"""
    p = Told(how, values=("3", "0", "0"), **k)
    p.share = lambda: 0.8
    p.play(2)
    eq(p.waiting(), {S: "2"})
    eq([p.answered(S), p.waiting()], ["same", {}])
    return p


def said(p) -> dict:
    """All that the player would be told or given"""
    return {k: v for k, v in p.entry().items() if k in ("watts", "new", "note", "check") and v}


@test
def one_left_and_it_gives_nothing():
    """What it comes to in the end, at 15 W and at 35. As it is, the same step again. CONTROL, as if it were at its lowest: more watts, or with no more to give, "it can't" and fewer FPS, that nobody measured. Told: only that the cause isn't known"""
    for limit in (15, 35):
        for how in ("nothing", "by_default", "exact"):
            p = one_left(how, limit=limit)
            p.play(4)
            x = said(p)
            if how == "nothing":
                eq([p.waiting(), x["new"]], [{S: "2"}, [S]], limit)
            elif how == "exact":
                eq([p.waiting(), x], [{}, {"note": {"kind": "cause_pending", "avg": 48, "target": 60}}], limit)
            elif limit == 15:
                eq([x["watts"], x["new"]], [17, ["watts"]])
            else:
                eq([x["note"]["kind"], x["note"]["fps"], "new" in x], ["cant_reach", 45, False])


@test
def one_left_that_does_harm():
    """The same when lowering it was worse, as when it gave nothing"""
    p = Told(values=("3", "0", "0"))
    p.share = lambda: 0.85 if p.values()[S] == "3" else 0.77
    p.play(2)
    eq([p.answered(S), p.waiting()], ["worse", {}])
    p.play(4)
    eq([p.waiting(), said(p)], [{}, {"note": {"kind": "cause_pending", "avg": 51, "target": 60}}])


@test
def with_what_its_own_check_had_said():
    """Its own check had already measured that lowering didn't help, and offered fewer FPS for that: it's there, and it's left as it was, to the letter. Once it reached its target that's gone; and falling short again, as it is, it's said again by what was measured. By having nothing left to lower, it isn't"""
    for how in ("nothing", "exact"):
        p = Told(how, values=("3", "0", "0"))
        p.share = lambda: 0.8
        p.play(2)
        p.optimize()
        p.play(2)
        eq([p.waiting(), p.entry()["dir"]], [{S: "3"}, "undo"])
        p.optimize()
        p.play()
        was = said(p)
        eq([was["note"]["via"], was["note"]["fps"]], ["check", 45])
        eq(p.answered(S), "same")
        p.play(4)
        x = said(p)
        eq([p.waiting(), x["note"]["fps"], "new" in x], [{}, 45, False], how)
        if how == "exact":
            eq(x, was)
        p.share = lambda: 1.0
        p.play()
        eq(said(p), {}, how)
        p.share = lambda: 0.8
        p.play(4)
        eq([p.waiting(), (said(p).get("note") or {}).get("fps"), bool(p.entry()["cpu_limited"])], [{}, 45 if how == "nothing" else None, True], how)


@test
def the_power_is_measured():
    """What isn't by having nothing left goes on. Its sessions show that it's the power limit that's short: more watts, though nothing's left to lower, and though its own check said what it said. And watts that were lowered and don't hold go back"""
    for checked in (False, True):
        p = one_left()
        if checked:
            p.note(cpu_limited={"label": S, "base": 48.0, "after": 48.0})
        p.gpu, p.watts = 70, 14.9
        p.play(2)
        eq([p.entry()["new"], p.entry()["watts"], p.entry()["dir"], p.waiting()], [["watts"], 17, "up", {}], checked)
    p = one_left()
    p.note(watts=15, lowered=[17], spent="watts")
    p.play(2)
    eq([p.entry()["new"], p.entry()["watts"], p.entry()["dir"]], [["watts"], 17, "back"])


@test
def by_itself():
    """What's told, looked at alone: any of what it's about that's another, and it doesn't rule the step out; nor with a session nobody can tell how it was played, nor with answers that say nothing"""
    p = useless_shadows()
    p.play()
    rec, a = m._sessions_all()[str(p.a)][-1], p.answers[0]
    rows = [{"key": k, "category": c, "also": [], "moves": (-2, -1, 1), "lowest": False, "highest": False, "optimal": "3"} for k, c in ((S, "shadows"), (R, "reflections"))]
    ctx, scales = {"rows": rows, "last_raised": None}, m._optimal_table(p.a, GOAL)["scales"]
    gone = lambda answers, r=rec, now=ctx: [x["key"] for x in with_answers(answers, r, scales, ["gpu", "gpu"], now, "exact")["rows"] if -1 not in x["moves"]]  # noqa: E731
    eq(gone([a]), [S])
    for k in SAME:
        eq(gone([{**a, k: "another"}]), [], k)
    eq([gone([a], {}), gone([{}])], [[], []])
    eq(gone([a], now={**ctx, "rows": [{**rows[0], "also": [R]}]}), [])
    # left by its answer, and not for another reason: the game's by now it couldn't move anyway, and an answer about going up doesn't count
    marked = lambda answers, moves: with_answers(answers, rec, scales, ["gpu", "gpu"], {"rows": [{**rows[0], "moves": moves}]}, "exact")["rows"][0].get("answered")  # noqa: E731
    eq([marked([a], (-2, -1, 1)), marked([a], ()), marked([{**a, "dir": "up", "to": "3"}], (-1, 1))], [True, False, False])
    # weak, though somebody put it down as a result
    eq([bool(answer_of({**p.x, "end": {"result": {**p.x["end"]["result"], "confidence": c}}})[0]) for c in ("strong", "weak", None)], [True, False, False])
    # the same value written another way
    eq(gone([{**a, "from": "3.0", "to": "2.0"}]), [S])
    # on a console nobody knows: only by this installation's mark
    mine, other = identity.new_mark(), identity.new_mark()
    c = [*p.x["context"]]
    c[gains.DEVICE] = identity.UNKNOWN
    x = {**p.x, "context": c}
    x["of"] = identity.sealed(mine, x["seal"])
    eq([bool(answer_of(x, k)[0]) for k in (mine, other, None)], [True, False, False])
    # a raise that gave something and lost the target: it isn't a hint, and going back is what's offered
    lost = {**p.x, "exp": {**p.x["exp"], "dir": "up"}, "end": {"result": {"state": "unclear", "why": "target_lost", "confidence": "strong", "held": [2, 0]}}}
    eq([answer_of(lost)[1], answer_of({**lost, "end": {"result": {**lost["end"]["result"], "why": "mixed"}}})], [True, (None, False)])


@test
def its_only_said_when_its_so():
    """The shadows are answered, and the rest is the game's, or can't be told: as it is nothing's said, and nothing is"""
    row = {"category": "shadows", "also": [], "lowest": False, "highest": False, "optimal": "3"}
    ctx = {"rows": [{**row, "key": S, "moves": (1,), "answered": True}], "limit": 15, "min_w": 7, "max_w": 30, "step_w": 2, "priority": GOAL}
    eq(decided(["gpu", "gpu"], ctx), {"kind": "cause_pending"})
    eq(decided(["gpu", "gpu"], {**ctx, "apart": True}), None, "some of the rest could still go down")
    eq(decided(["gpu", "gpu"], {**ctx, "power": False}), None, "it's waiting to know of its power")
    eq(decided(["gpu", "power"], ctx), None)


class Unreal(Told):
    """One nobody has a profile of, with each group said in two places of its file"""

    def __init__(self, how="exact"):
        super().__init__(how)
        self.a = W.unreal()

    def waiting(self) -> dict:
        there = self.values()  # (what Optimize adds and the game doesn't say isn't looked at)
        return {f["key"]: f["value"] for f in m._load_profile(self.a)["presets"][GOAL]["files"] if f["key"] in there and not m._same_value(there[f["key"]], f["value"])}

    def file(self):
        return W.settings(self.a)

    def only(self, moves):
        f = self.file()
        text = f.read_text()
        for k, v in moves.items():
            text = IO["ini"][1](text, k, v)
        f.write_text(text)
        eq({k: str(self.values()[k]) for k in moves}, {k: str(v) for k, v in moves.items()})


@test
def said_in_two_places():
    """Unreal's: a test moves the group and its second place, and learning's rows only name the group. It's the same question. As it is, it comes back"""
    for how in ("nothing", "exact"):
        p = Unreal(how)
        p.share = lambda: 0.76
        p.play(2)
        key = p.entry()["new"][0]
        was = p.waiting()
        eq(len(was), 2)
        eq([p.answered(key), len(p.x["exp"]["keys"]), p.waiting()], ["same", 2, {}])
        p.play(2)
        eq((key in p.waiting(), bool(p.waiting())), (how == "nothing", True), how)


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
