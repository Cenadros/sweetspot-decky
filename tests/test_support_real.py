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
from origin_bench import Origins, entries, m, origin, saved, who, without  # noqa: E402
from test_origin_real import HERE, POWER, SHORT, SPARE, STEADY, eq, game, go, late, limit, optimize, pair, retune  # noqa: E402, F401

from advisor import support  # noqa: E402

TESTS = []
TELL = m._tell  # main.py's own word: with another one in its place, what's said is false on purpose
ENDS = ("passed", "failed")


def test(f):
    TESTS.append(f)
    return f


class Beside(Origins):
    """The bench, and the module over the same changes. What the bench thinks isn't touched: they're only put side by side."""
    seen: list = []  # every decision that learned something, of all the runs

    def __init__(self):
        super().__init__()
        self.backing, self.last, self.odd = {}, None, []

    def _note(self, a, way, before, now, was, said, step):
        w, (_, rec, _, word) = who(a, way), OB.NOW.get()
        name = (str(a), w["game"], way)
        mine, notes = self.backing.get(name) or {}, without(self.notes.get(name) or {}, self.parts(a))
        rows = m._sessions_all().get(str(a)) or []
        plain = {k: v for k, v in saved(rec).items() if isinstance(v, (str, int, float))}
        row = next((r for r in reversed(rows) if all(r.get(k) == v for k, v in plain.items())), None) if step else None
        given = saved([mine, before, now, was, word, w, row, rows])
        j = support.judged(mine, was, word, w, row, rows) if step else {"credited": False, "supports": []}
        knows = origin.known(origin.decided({**before, "origin": notes.get("origin")}, was), w)
        after = support.counted(mine, was, now, word if step else {"voted": False}, w, row)
        assert saved([mine, before, now, was, word, w, row, rows]) == given, "nothing it's given is touched"
        super()._note(a, way, before, now, was, said, step)
        self.backing[name] = saved(after)
        # whose each vote is. The module names one of a launch that's been cut, for it's asked later; the bench has already taken it out
        parts, theirs, ours = self.parts(a), self.notes[name].get("votes") or [], after.get("votes") or []
        theirs = theirs or [None] * len(now.get("votes") or [])
        ours = ours or [None] * len(now.get("votes") or [])
        if len(ours) != len(theirs) or any(x != y and not (x is None and y in parts) for x, y in zip(*([n and n["sid"] for n in ns] for ns in (theirs, ours)))):
            self.odd.append(("whose", theirs, ours))
        assert support.bare({**now, support.KEY: after, "deep": [{support.KEY: after}]}) == {**origin.bare(now), "deep": [{}]}, "nothing of it in what goes out"
        if step and self.log[-1]["learned"]:
            self.seen.append(self._side(word, j, knows, now, lies=m._tell is not TELL))
            self.last = j

    def _side(self, word, j, knows, now, lies: bool) -> dict:
        """What each of them says of a decision. The votes and the looks are the module's; whether the value it's taken from is known is origin.py's, and the bench asks both."""
        check = word["check"] or {}
        value = all((knows.get("gfx") or {}).get(k) for k in (check["key"], *check["also"])) if check.get("event") in ENDS else \
            not word["taken"] or bool(knows.get("floor") if word["taken"][0] == "floor" else (knows.get(word["taken"][0]) or [False])[-1])
        return {"kind": word["kind"], "bench": self.log[-1]["sid"] is not None, "module": j["credited"] and value, "states": [x["state"] for x in j["supports"]], "lies": lies}


def over(fns) -> list:
    """Those tests of the bench's, with the module beside it → what the two said of each decision."""
    real, T.Origins, Beside.seen = T.Origins, Watched, []
    try:
        for f in fns:
            f()
    finally:
        T.Origins = real
    return Beside.seen


class Watched(Beside):
    def __exit__(self, *x):
        super().__exit__(*x)
        assert not self.odd, ("they don't say the same of whose each vote is", self.odd)


@test
def they_say_the_same_but_where_its_made_false():
    """All of the bench's own lives, one by one. Not how many there are: which ones."""
    seen = over(T.TESTS)
    apart = [x for x in seen if x["bench"] != x["module"]]
    eq([x for x in apart if not x["lies"]], [], "with main.py's own word, there's no difference")
    eq([x for x in apart if x["module"]], [], "and where it's made false, it's the module that doesn't believe it")
    true = [x for x in seen if not x["lies"]]
    # (that agreeing says something: each kind of decision was there, and both answers)
    eq({x["kind"] for x in true if x["module"]}, {"gfx", "power", "settled", "checked", "undo"})
    assert {x["kind"] for x in true if not x["module"]} >= {"gfx", "power", "settled", "undo"}, collections.Counter(x["kind"] for x in true if not x["module"])
    assert {"proved", "missing", "unproven"} <= {s for x in true for s in x["states"]}
    assert any(x["lies"] for x in apart), "one that's false on purpose, and noticed"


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
        # the notes one place off
        support.counted = lambda *x: {k: v[1:] + v[:1] if k == "votes" else v for k, v in real[1](*x).items()}
        try:
            over([T.votes_that_look_the_same, T.settled_again_for_another_way_of_playing])
        except AssertionError as e:
            assert "whose each vote is" in str(e), e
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
def eight_alike_through_the_backend():
    a = game()
    with Watched() as o:
        go(a, *[STEADY] * 11)
        name = next(n for n in o.backing if n[0] == str(a))
        eq([n["sid"] for n in o.backing[name]["votes"]], T.sids(a)[-8:])
        late(a, STEADY)
        eq([n and n["sid"] for n in o.backing[name]["votes"]], [*T.sids(a)[-8:-1], None], "one more, that nobody saw whole")
        B.play  # (a session that says nothing)
        T.play(a, 1.0, None, watts=10.0)
        eq([n and n["sid"] for n in o.backing[name]["votes"]], [*T.sids(a)[-9:-2], None], "and one that doesn't vote moves none")


@test
def nobody_brings_it():
    root = Path(__file__).resolve().parent.parent
    for f in (root / "main.py", *(root / "py_modules").rglob("*.py")):
        t = f.read_text()
        assert f.name == "support.py" or not any("support" in x.split("#")[0].replace(",", " ").split() for x in t.splitlines() if x.lstrip().startswith(("import ", "from "))), f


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
