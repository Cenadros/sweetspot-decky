"""Whose each vote and each look is (advisor/support.py), noted as the plugin's real backend learns from made-up sessions, next to what the origins' bench works out by itself
(docs/design/b06/SUPPORT.md). The bench goes on as it is, with its own notes and its own answer; the module looks at the same and has to agree, each time, but where a test makes what's said
false on purpose. Made-up games in a folder of this run's own.  Usage: python3 tests/test_support_real.py"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import origin_bench as OB  # noqa: E402
import test_origin_real as T  # noqa: E402
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import Origins, entries, m, origin, saved, who, without  # noqa: E402
from test_origin_real import HERE, POWER, SHORT, SPARE, STEADY, eq, game, go, late, limit, optimize, pair, retune  # noqa: E402, F401

from advisor import outward, support  # noqa: E402

TESTS = []
TELL = m._tell  # main.py's own word: with another one in its place, what's said is false on purpose
ENDS = ("passed", "failed")


def test(f):
    TESTS.append(f)
    return f


def where(a) -> dict:
    """{key: [[file, key], ...]}: where Optimize writes each setting, with its second place."""
    files, out = ((m._load_profile(a) or {}).get("presets") or {}).get(T.GOAL, {}).get("files") or [], {}
    second = m._second_places(files)
    for f in files:
        out.setdefault(f["key"], []).append([f["file"], f["key"]])
        if (group := second.get(m._gkey(f))) and group["key"] != f["key"]:
            out.setdefault(group["key"], []).append([f["file"], f["key"]])
    return out


class Beside(Origins):
    """The bench, and the module over the same changes. What the bench thinks isn't touched: they're only put side by side."""
    seen: list = []  # every decision that learned something, of all the runs

    def __init__(self):
        super().__init__()
        self.backing, self.last, self.odd, self.steps, self.true = {}, None, [], {}, {}

    def __enter__(self):
        super().__enter__()
        learn, me = m.Plugin._learn_from, self

        async def both(p, a, rec, gone=None, said=None, **k):
            """What main.py really says goes to self.true, whatever a test makes it say to who asks."""
            word, me.true = m._tell, {}
            m._tell = lambda said, **k: (TELL(me.true if said is not None else None, **k), word(said, **k))[1]
            try:
                return await learn(p, a, rec, gone, said, **k)
            finally:
                m._tell = word
        m.Plugin._learn_from = both
        return self

    def _note(self, a, way, before, now, was, said, step):
        w, (_, rec, sid, word) = who(a, way), OB.NOW.get()
        name = (str(a), w["game"], way)
        mine, notes = self.backing.get(name) or {}, without(self.notes.get(name) or {}, self.parts(a))
        rows = m._sessions_all().get(str(a)) or []
        plain = {k: v for k, v in saved(rec).items() if isinstance(v, (str, int, float))}
        row = next((r for r in reversed(rows) if all(r.get(k) == v for k, v in plain.items())), None) if step else None
        places = where(a)
        assert all(support._sound(r) for r in rows), ("a session as main.py writes it isn't a damaged one", [r for r in rows if not support._sound(r)][:1])
        given = saved([mine, before, now, was, word, w, row, rows, places])
        j = support.judged(mine, was, word, w, row, rows, places) if step else None
        after = support.counted(mine, was, now, word if step else {"voted": False}, w, row)
        assert saved([mine, before, now, was, word, w, row, rows, places]) == given, "nothing it's given is touched"
        # what the bench knows of whose they are, by its own notes and nothing else
        votes = OB.ours(w, notes.get("votes"), "vote", was.get("votes") or [])
        looks = OB.ours(w, (notes.get("check") or {}).get("after"), "after", (was.get("check") or {}).get("after") or [])
        super()._note(a, way, before, now, was, said, step)
        self.backing[name] = saved(after)
        self._whose(a, "votes", self.notes[name].get("votes"), after.get("votes"), now.get("votes"))
        self._whose(a, "after", (self.notes[name].get("check") or {}).get("after"), after.get("after"), (now.get("check") or {}).get("after"))
        rest = origin.bare(now)  # (told apart from outward.py: this module's three places, one by one)
        for x in (rest, rest.get("check"), (rest.get("unspent") or {}).get("was")):
            if x:
                x.pop(support.KEY, None)
        if rest.get("check"):
            rest["check"].pop("fresh", None)  # (and the one that's only a check's)
        assert outward.tune({**now, support.KEY: after}) == rest, "nothing of it in what goes out, and all the rest is"
        if not step:
            return
        check, came = word["check"] or {}, [n and n["sid"] for n in ([votes[-v["ago"]] if 0 < v["ago"] <= len(votes) else None if v["ago"] else {"sid": sid} for v in word["votes"]])]
        known = bool(sid) and None not in came and bool(came)
        if check.get("event") in ENDS:
            of, first = self.steps.pop(name, (None, [None]))
            first = first if of == w else [None]  # (another installation's, or another program's)
            known = bool(sid) and all(looks[len(looks) - n] for n in check["used"] if n) and None not in first and not set(first) & self.parts(a)
        elif check.get("event") == "started":
            self.steps[name] = w, came
        if self.log[-1]["learned"]:
            self.seen.append({"kind": word["kind"], "bench": known, "module": j["credited"], "states": [x["state"] for x in j["supports"]], "lies": word != self.true, "stood": self.log[-1]["sid"] is not None})
            self.last = j

    def _whose(self, a, what, theirs, ours, now):
        """The module names one of a launch that's been cut, for it's asked later; the bench has already taken it out."""
        now, parts = now or [], self.parts(a)
        x, y = ([n and n["sid"] for n in (ns or [None] * len(now))] for ns in (theirs, ours))
        if len(x) != len(y) or any(p != q and not (p is None and q in parts) for p, q in zip(x, y)):
            self.odd.append((what, x, y))


def over(fns) -> list:
    """Those tests of the bench's, with the module beside it → what the two said of each decision."""
    real, T.Origins, Beside.seen = T.Origins, Watched, []
    try:
        for f in fns:
            f()
            # (each one makes its own games: what the ones before left is only more to read each time)
            m.SESSIONS.write_text("{}")
            m.TUNE_FILE.write_text("{}")
            m.EVIDENCE.write_text(json.dumps(m.proofs.empty()))
    finally:
        T.Origins = real
    return Beside.seen


class Watched(Beside):
    def __exit__(self, *x):
        super().__exit__(*x)
        assert not self.odd, ("they don't say the same of whose each one is", self.odd)


def they_say_the_same_but_where_its_made_false():
    """All of the bench's own lives, one by one. Not how many there are: which ones."""
    seen = over(T.TESTS)
    apart = [x for x in seen if x["bench"] != x["module"]]
    eq([x for x in apart if not x["lies"]], [], "with main.py's own word, there's no difference")
    eq([x for x in apart if x["module"]], [], "and where it's made false, it's the module that doesn't believe it")
    # the bench's whole answer asks for more: that the value it's taken from is known too. It never stands on what the module doesn't
    eq([x for x in seen if x["stood"] and not x["module"] and not x["lies"]], [])
    true = [x for x in seen if not x["lies"]]
    # (that agreeing says something: each kind of decision was there, and both answers)
    eq({x["kind"] for x in true if x["module"]}, {"gfx", "power", "settled", "checked", "undo"})
    assert {x["kind"] for x in true if not x["module"]} >= {"gfx", "power", "settled", "undo"}, collections.Counter(x["kind"] for x in true if not x["module"])
    assert {"proved", "missing", "unproven"} <= {s for x in true for s in x["states"]}
    assert any(x["lies"] for x in apart), "one that's false on purpose, and noticed"


def a_step_in_doubt():
    """Only one of the two sessions a step came from isn't known: the looks are."""
    a = game()
    with T.Origins() as o:
        late(a, SHORT)
        go(a, SHORT, "optimize", SHORT, SHORT)
        eq(entries(a)[HERE]["gfx"], {T.S: "3"})
        return o


@test
def each_kind_of_file():
    """A check that's just what it seems, on each kind of game: Unreal says each group twice, a JSON has numbers, and two settings may go by one name."""
    for name, make in {"ini": game, "json": W.in_json, "unreal": W.unreal, "pair": pair}.items():
        for ends, kind in ((SHORT, "undo"), ((0.95, 97, 10.0), "checked")):
            a = make()
            with Watched() as o:
                go(a, SHORT, SHORT, "optimize", ends, ends)
                eq([o.last["credited"], {x["state"] for x in o.last["supports"]}, Beside.seen[-1]["kind"]], [True, {"proved"}, kind], f"{name} {kind}")


@test
def a_companion_that_didnt_move():
    """The player has one of the two fixed, at another value or at the very one the step would give: the two sides wouldn't be the step, whole. It isn't taken, so there's nothing to judge (docs/design/b06/GROUPS.md)."""
    for value in ("1", "2", "3"):
        a = pair()
        B.run(m.Plugin().set_override(a, T.GOAL, T.R, value))
        optimize(a)
        with Beside() as o:
            go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
            eq([o.last, {k: (entries(a).get(HERE) or {}).get(k) for k in ("gfx", "watts", "check", "cpu_limited")}], [None, dict.fromkeys(("gfx", "watts", "check", "cpu_limited"))], value)


@test
def a_look_by_two_readers():
    """Votes and looks that two readers measured: the module goes by the figure main.py did, the verdict's, and credits what came of them."""
    from test_decision import readers
    from advisor import gains
    for before, after, kind in (((48, 52), (48, 52), "undo"), ((48, 52), (51, 48), "checked"), ((52, 48), (52, 52), "undo")):
        a = game()
        with Beside() as b:
            for x in (before, before):
                go(a, SHORT, during=readers(*x))
            optimize(a)
            for x in (after, after):
                go(a, SHORT, during=readers(*x))
            eq([b.true["kind"], b.last["credited"], b.odd], [kind, True, []], (before, after))
            eq([gains._figure(r, "fps") for r in m._sessions_all()[str(a)]], [before[0]] * 2 + [after[0]] * 2, "and what block 06 compares was that one already")


@test
def a_check_played_with_something_else():
    """The player changes another setting of the game's with a step being checked: it isn't the step that they tell of. main.py doesn't say that it helped, and with nothing changed both do."""
    for when in (1, 2, None):
        a = game()
        with Beside() as o:
            go(a, SHORT, SHORT, "optimize")
            for n in (1, 2):
                if n == when:
                    B.run(m.Plugin().set_override(a, T.GOAL, T.R, "1"))
                    optimize(a)
                go(a, (0.95, 97, 10.0))
            eq([entries(a)[HERE].get("checked"), entries(a)[HERE].get("check"), o.last["kind"] if "kind" in o.last else Beside.seen[-1]["kind"]], [True if when is None else None, None, "checked" if when is None else "gfx"], str(when))
            if when is None:
                eq([o.last["credited"], o.last["together"], {x["state"] for x in o.last["supports"]}], [True, True, {"proved"}])


@test
def the_contrast_would_tell():
    """A module that believes too much, or too little, or puts another's name, isn't taken for agreeing."""
    real = support.judged, support.counted, support._which
    some = [T.when_its_not_known_who_decided_it, T.watts_down_and_back, T.one_launch_in_two_parts]
    clean = lambda seen: [x for x in seen if x["bench"] != x["module"] and not x["lies"]]  # noqa: E731
    eq(clean(over(some)), [])
    try:
        support.judged = lambda *x: {**real[0](*x), "credited": True}
        assert any(x["module"] and not x["bench"] for x in clean(over(some)))
        support.judged = lambda *x: {**real[0](*x), "credited": False}
        assert any(x["bench"] and not x["module"] for x in clean(over(some)))
        support.judged = real[0]
        # one that takes any session for the ones a step came from
        a_step = lambda: over([a_step_in_doubt])  # noqa: E731
        eq([[x["kind"], x["bench"], x["module"]] for x in a_step()][-1], ["undo", False, False])
        support.judged = lambda *x: (lambda j: {**j, "credited": j["together"] and all(s["state"] == "proved" for s in j["supports"] if s["what"] != "step")})(real[0](*x))
        support_step, support._the_step = support._the_step, lambda *x: True
        try:
            assert any(x["module"] and not x["bench"] for x in clean(a_step())), "whose the step is counts by itself"
        finally:
            support._the_step = support_step
        support.judged = real[0]
        # the notes one place off
        support.counted = lambda *x: {k: v[1:] + v[:1] if k == "votes" else v for k, v in real[1](*x).items()}
        try:
            over([T.votes_that_look_the_same, T.settled_again_for_another_way_of_playing])
        except AssertionError as e:
            assert "whose each one is" in str(e), e
        else:
            raise RuntimeError("it wasn't told")
    finally:
        support.judged, support.counted, support._which = real


@test
def nothing_is_decided_otherwise():
    """The same sessions with the module looking and with nobody: what's learned, the history, the panel and the file are the same, and nothing of it is in them."""
    seq = (SPARE, SPARE, "optimize", SPARE, SPARE, SHORT, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", STEADY, STEADY, STEADY)
    for make in (game, pair):
        out, names = [], set()
        for on in (True, False):
            a = make()
            with Watched() as o:
                o.on = on
                go(a, *seq)
            eq(o.wrote, [])
            names |= {x for n in o.backing.values() for v in n.values() for k in v if k for x in k.values()}
            p = m.Plugin()
            told = [entries(a), B.run(p.get_game(a, True)), B.run(p.get_optimal(a, T.GOAL)), m._load_profile(a)]
            text = json.dumps(told, default=str) + m.TUNE_FILE.read_text()
            eq([x for x in names if x in text], [])
            out.append([T.plain([*told, B.rows(a)], a), B.file_of(a).read_text()])
        eq(out[0], out[1], make.__name__)
        assert names, "there was something noted"


@test
def a_vote_out_of_the_history():
    """The backend keeps the last sessions of a game, and a vote may be older. The bench goes by its own notes, that don't ask; the module has nobody to ask, and says that, not that it's false."""
    a = game()
    with Beside() as o:
        go(a, STEADY, STEADY)
        d = json.loads(m.SESSIONS.read_text())
        first, d[str(a)] = d[str(a)][0], d[str(a)][1:]
        m.SESSIONS.write_text(json.dumps(d))
        go(a, STEADY)
        eq([entries(a)[HERE]["settled"], o.last["credited"], [x["state"] for x in o.last["supports"]]], [True, False, ["proved", "proved", "out_of_history"]])
        assert first["id"]["sid"] not in json.dumps(o.last)
    a = game()
    with Beside() as o:  # and with all of them there, it's credited
        go(a, STEADY, STEADY, STEADY)
        eq(o.last["credited"], True)


@test
def rows_of_other_kinds():
    """Sessions that main.py writes in its other ways aren't taken for damaged ones: in a scene the player marked, played with nothing learned from it, with its context cut at the close."""
    a = game()
    with Watched() as o:
        go(a, STEADY)
        T.play(a, 1.0, 80, during=lambda ses: ses.update(trial={"scene": "s", "confirmed": True}))
        T.play(a, 1.0, 80, during=lambda ses: ses.update(varied=["fps_limit"]))
        T.play(a, 1.0, 80, during=lambda ses: ses.update(lost=["plugged"]))
        T.play(a, 1.0, None)
        go(a, STEADY, STEADY)
        rows = B.rows(a)
        eq([support._sound(r) for r in rows], [True] * len(rows))
        assert any((r.get("trial") or {}).get("scene") for r in rows) and any(r.get("mixed") for r in rows) and any(r.get("lost") for r in rows), rows


@test
def eight_alike_through_the_backend():
    a = game()
    with Watched() as o:
        go(a, *[STEADY] * 11)
        name = next(n for n in o.backing if n[0] == str(a))
        eq([n["sid"] for n in o.backing[name]["votes"]], T.sids(a)[-8:])
        late(a, STEADY)
        eq([n and n["sid"] for n in o.backing[name]["votes"]], [*T.sids(a)[-8:-1], None], "one more, that nobody saw whole")
        T.play(a, 1.0, None, watts=10.0)
        eq([n and n["sid"] for n in o.backing[name]["votes"]], [*T.sids(a)[-9:-2], None], "and one that doesn't vote moves none")


test(they_say_the_same_but_where_its_made_false)


@test
def nobody_brings_it():
    root = Path(__file__).resolve().parent.parent
    for f in (root / "main.py", *(root / "py_modules").rglob("*.py")):
        t = f.read_text()
        assert f.name in ("support.py", "transition.py") or not any("support" in x.split("#")[0].replace(",", " ").split() for x in t.splitlines() if x.lstrip().startswith(("import ", "from "))), f


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename in (__file__, T.__file__):
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
