"""An entry's notes, told apart from it and put back (advisor/noted.py, docs/design/b06/NOTES.md): there and back, older entries and parts of them, and what main.py really does as it takes an offer back or makes an
estimate, that never puts what was known of before over what's known now. On made-up games; of it all, main.py only reads without notes.  Usage: python3 tests/test_noted.py"""
import copy
import itertools
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ast  # noqa: E402

import test_session_ids as B  # noqa: E402
import test_transition as M  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m, origin, saved, who  # noqa: E402
from test_origin_real import FAR, GOAL, HERE, R, S, SHAPES, SHORT, SPARE, STEADY, eq, game, go, low, pair, retune, updated  # noqa: E402

from advisor import noted, outward, transition  # noqa: E402

TESTS = []
PLACE = ["rog_ally_x", "own", [1920, 1080]]


def test(f):
    TESTS.append(f)
    return f


def note(n=itertools.count(1)) -> dict:  # noqa: B008
    k = next(n)
    return {"sid": f"s{k}", "of": f"o{k}"}


SAID = {"watts": 13, "lowered": [17, 15], "raised": ["origin"], "no_raise": ["fresh"], "floor": 9, "spent": "watts", "gfx": {S: "2", "origin": "1", "support": "2", "fresh": "3"}, "mirrors": {"origin": ["support"], "support": ["fresh"], "fresh": ["origin"]},
        "checked": True, "dir": "down", "new": ["watts"], "votes": [{"kind": "ok", "fps": 60, "as": ["1"]}], "note": {"kind": "x", "origin": "kept", "support": 1, "fresh": 2}, "place": PLACE, "build": "1", "at": 5,
        "check": {"key": "fresh", "also": ["origin", "support"], "before": "3", "base": 48.0, "target": 60, "limit": 15, "after": [48], "label": "origin"},
        "unspent": {"as": ["1", GOAL, 60], "was": {"watts": 15, "gfx": {"origin": "0", "support": "1", "fresh": "2"}, "lowered": [17], "raised": ["support"]}}}


def all_notes() -> dict:
    return {"origin": {"watts": note(), "gfx": {S: note(), "origin": note(), "support": note(), "fresh": note()}, "lowered": [note(), None], "checked": note()}, "support": {"votes": [note()], "step": [note(), None], "after": [None]},
            "check": {"origin": {"gfx": {"origin": note()}}, "fresh": {"fresh": note(), "support": note()}}, "unspent": {"origin": {"watts": note(), "lowered": [None], "gfx": {"origin": note(), "fresh": note()}}}}


# ---------------------------------------------------------------- there and back

@test
def there_and_back():
    """Put together and taken apart, each is what it was, and nothing that's given is touched. With settings called as the notes are."""
    n = all_notes()
    given = saved([SAID, n])
    e = noted.together(SAID, n)
    eq([noted.apart(e), noted.together(*noted.apart(e)), [SAID, n]], [(SAID, n), e, given])
    eq([outward.tune(e), e["check"]["fresh"], e["unspent"]["was"]["origin"], e["note"], e["gfx"], e["mirrors"]], [SAID, n["check"]["fresh"], n["unspent"]["origin"], SAID["note"], SAID["gfx"], SAID["mirrors"]])
    eq(json.loads(json.dumps(e)), e)
    # others, all the way down
    was, (x, y) = saved(e), noted.apart(e)
    x["gfx"][S], x["check"]["after"][0], y["origin"]["gfx"][S]["sid"], y["support"]["votes"][0] = "9", 1, "z", None
    eq(e, was)
    z = noted.together(SAID, n)
    z["origin"]["watts"]["sid"], z["check"]["fresh"]["fresh"]["sid"], z["unspent"]["was"]["watts"] = "z", "z", 1
    eq([SAID, n], given)


@test
def a_part_of_it():
    """Any of the notes missing, and any of what an entry says: there and back, with no place made for the ones that have nowhere to go."""
    rng = random.Random(3)
    for _ in range(400):
        e = {k: v for k, v in saved(SAID).items() if rng.random() < 0.7}
        n = M.drop(all_notes(), rng)
        for x in ("check", "unspent"):
            n[x] = {k: v for k, v in (n.get(x) or {}).items() if v}
        n = {k: v for k, v in n.items() if v}
        x = noted.together(e, n)
        eq(noted.apart(x), (e, {k: v for k, v in n.items() if k in ("origin", "support") or k in e}))
        eq(noted.together(*noted.apart(x)), x)
    for e in ({}, {"check": {}}, {"unspent": {}}, {"unspent": {"as": 1}}, {"unspent": {"was": None}}, {"check": None, "unspent": None}, {"unspent": {"was": {}}}):
        x = noted.together(e, all_notes())
        eq([noted.apart(x)[0], set(x) - set(e)], [e, {"origin", "support"}], str(e))
        eq(["check" in noted.apart(x)[1], "unspent" in noted.apart(x)[1]], [isinstance(e.get("check"), dict), isinstance((e.get("unspent") or {}).get("was"), dict)], str(e))


@test
def in_the_place_of_the_ones_there_were():
    """The ones that aren't given any more are no longer there: they aren't put on top of the others."""
    x = noted.together(SAID, all_notes())
    n = {"origin": {"floor": note()}, "check": {"fresh": {S: note()}}}
    eq([noted.apart(noted.together(x, n)), noted.together(x, {}), noted.together(x, None)], [(SAID, n), SAID, SAID])


@test
def of_any_shape():
    """An entry or notes that are anything else, or have it in some place: it answers, and what the entry says is what's left."""
    for x in (None, 3, "x", [], [1], True):
        eq([noted.apart(x), noted.together(x, x), noted.together(SAID, x), noted.plain(x)], [({}, {}), {}, SAID, {}], repr(x))
    for junk in (None, 3, "x", [], [note()], True, {}):
        for path, name, among in noted.PLACES:
            e = noted.together(SAID, all_notes())
            y = e
            for k in path:
                y = y[k]
            y[name] = junk
            was = saved(e)
            says, n = noted.apart(e)
            eq([says, e, name in (noted._at(n, among) or {})], [SAID, was, False], f"{path} {name} {junk!r}")
            n = all_notes()
            y = n
            for k in among:
                y = y[k]
            y[name] = junk
            eq(noted.apart(noted.together(SAID, n))[0], SAID)
            x = noted._at(noted.together(SAID, n), path)
            assert name not in x, f"{path} {name} {junk!r}: nothing's put in the place of a note that isn't one"
    # by their name where nobody puts them: they don't leave (outward.py), and they aren't anybody's
    for path, name in ((("check",), "support"), (("unspent",), "origin"), (("unspent",), "support"), (("unspent", "was"), "support")):
        e = saved(SAID)
        y = e
        for k in path:
            y = y[k]
        y[name] = {"votes": [note()]}
        eq(noted.apart(e), (SAID, {}), f"{path} {name}")


@test
def older_entries():
    """Learned before anything was noted: they say what they said, there's nothing known, and coming and going leaves them as they were. One an older version wrote over, that left the notes there, keeps them, and it's origin.py that
    tells which still stand."""
    for name, fn in SHAPES.items():
        a = game()
        retune(a, fn)
        for e in entries(a).values():
            if "origin" not in e:
                eq([noted.apart(e), noted.together(e, {})], [(e, {}), e], name)
            says, n = noted.apart(e)
            eq([noted.together(says, n), "True" in str(origin.known({**says, "origin": n.get("origin")}, who(a, HERE)))], [e, False], name)
    a = game()
    with M.Through() as o:
        go(a, SPARE, SPARE)
        n, w = M.notes(o, a), who(a, HERE)
        e = noted.together(entries(a)[HERE], n)
        e["watts"] = 14
        says, still = noted.apart(e)
        eq([still, origin.known({**says, "origin": still["origin"]}, w)["watts"], origin.known({**says, "origin": still["origin"]}, w)["spent"]], [n, False, True])


@test
def the_places_are_the_ones_that_dont_leave():
    """All the places there are, are ones that outward.py takes out; and they hold all that transition.moved() gives, with nothing it doesn't."""
    eq({(".".join(p), n) for p, n, _ in noted.PLACES}, {("", "origin"), ("", "support"), ("check", "origin"), ("check", "fresh"), ("unspent.was", "origin")})
    for path, name, among in noted.PLACES:
        n = {name: {"x": note()}}
        for k in reversed(among):
            n = {k: n}
        e = noted.together(SAID, n)
        assert e != SAID, (path, name)
        eq(outward.tune(e), SAID)
    seen, calls = set(), []
    for make, seq in ((game, SEQ), (pair, SEQ), (game, (SHORT, SHORT, "optimize", "update", SHORT, SHORT))):
        with M.Through() as o:
            go_on(make(), seq)
        calls += o.calls
    for given in calls:
        n = transition.moved(*given)["notes"]
        seen |= {(k, x) for k in ("check", "unspent") for x in n.get(k) or {}} | {("", k) for k in n if k in ("origin", "support")}
        eq(noted.apart(noted.together(given[3], n)), (given[3], n), "nothing it gives is lost")
    eq(seen, {("", "origin"), ("", "support"), ("check", "origin"), ("check", "fresh"), ("unspent", "origin")}, "each of them was given some time")


# ---------------------------------------------------------------- what main.py does with an entry

def life(make, seq) -> tuple:
    """A life with the notes only in the file from one session to the next: taken apart as it opens, and put together as it's over. And the same with nobody keeping them. → (the entries and notes of each step, of both)"""
    out = []
    for keep in (True, False):
        a, steps, B.CLOCK = make(), [], itertools.count(1)
        with M.Through() as o:
            for x in seq:
                if keep:
                    found = {way: noted.apart(e) for way, e in entries(a).items()}
                    retune(a, lambda g: g.update({way: says for way, (says, _) in found.items()}))
                    o.mine = {(str(a), who(a, way)["game"], way): n for way, (_, n) in found.items()}  # (and nothing's remembered but what was there)
                go_on(a, (x,))
                now = {way: (e, {k: v for k, v in M.notes(o, a, way).items()}) for way, e in entries(a).items()}
                if keep:
                    retune(a, lambda g: g.update({way: noted.together(e, n) for way, (e, n) in now.items()}))
                steps.append([W.plain({way: e for way, (e, _) in now.items()}, a), {way: sorted(k for k, v in M.flat(origin.known({**e, "origin": n.get("origin")}, who(a, way))) if v) for way, (e, n) in now.items()},
                              {way: {k: sorted(v) for k, v in n.items()} for way, (_, n) in now.items()}])
        out.append(steps)
    return out


def go_on(a, seq):
    for x in seq:
        updated(a) if x == "update" else go(a, x)


SEQ = (SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, SHORT, "update", SPARE, SPARE, "optimize", SPARE, SPARE, SHORT, STEADY, STEADY, STEADY)


def back_to_one_of_here(kept: list) -> list:
    """What a step went back to, and whether it's known, at the end of a life."""
    (entry, known, notes) = kept[-1]
    return [entry[HERE]["gfx"], ("gfx", S) in known[HERE], any("origin" in n.get("check", {}) for _, _, ns in kept for n in ns.values())]


@test
def kept_in_the_file_from_one_session_to_the_next():
    """As it'd be kept: with nothing remembered but what's in the file, all's decided the same and as much is known, step by step, as by who never let go of them."""
    for name, make in {"ini": game, "json": W.in_json, "unreal": W.unreal, "two under one name": pair, "at its lowest": low}.items():
        kept, held = life(make, SEQ)
        for n, (x, y) in enumerate(zip(kept, held)):
            eq(x, y, f"{name}, {n}")
        assert any("unspent" in n for _, _, notes in kept for n in notes.values()) and any("check" in n for _, _, notes in kept for n in notes.values()) or name == "at its lowest", name


@test
def a_step_undone_to_one_learned_here():
    """With whose it was only in the file, in the check that's under way: it's known again as it's put back."""
    kept, held = life(game, (SHORT, SHORT, "optimize", "update", SHORT, SHORT, "optimize", SHORT, SHORT))
    eq(kept, held)
    eq(back_to_one_of_here(kept), [{S: "2"}, True, True])


def offered(o) -> tuple:
    """One with something learned that isn't of the offer (that its graphics do limit it), and an offer that's taken back → (game, the entry with its notes)."""
    a = game()
    go(a, FAR, FAR, "optimize", (0.95, 97, 10.0), (0.95, 97, 10.0), "optimize", SPARE, SPARE, "optimize", SPARE, SPARE)
    return a, noted.together(entries(a)[HERE], M.notes(o, a))


@test
def an_offer_taken_back():
    """What main.py does as it takes one back (_withdraw_spend), on what the entry says alone: it's just as without notes, and then each value has its own. Done on the entry with them in it, the ones of what there was would go over the
    ones of now, and what isn't of the offer would be nobody's."""
    with M.Through() as o:
        a, e = offered(o)
        w = who(a, HERE)
        assert e["unspent"]["was"].get("origin") and e.get("checked") and origin.known(e, w)["checked"], e
        go(a, SHORT)
        rec = B.rows(a)[-1]
        after, theirs = entries(a)[HERE], M.notes(o, a)
    says, n = noted.apart(e)
    now = saved(says)
    assert m._withdraw_spend(now, rec), "it's taken back"
    eq({k: v for k, v in now.items() if k not in ("votes", "at", "place", "build")}, {k: v for k, v in after.items() if k not in ("votes", "at", "place", "build", "estimated")})
    r = transition.moved(n, says, says, now, w, transition.BACK, None, None, B.rows(a))["notes"]
    kept = noted.together(now, r)
    eq(noted.apart(kept), (now, r))
    knows = origin.known(kept, w)
    eq([knows["checked"], kept["origin"]["checked"], theirs["origin"]], [True, e["origin"]["checked"], kept["origin"]])
    before = e["unspent"]["was"]["origin"]
    assert set(before) >= {"gfx", "watts", "lowered", "spent"} and "checked" not in before, before
    for f in before:
        eq([kept["origin"][f], knows[f] in (True, [True], {S: True})], [before[f], True], f"{f}: put back with whose it was")
    assert e["origin"]["watts"] != before["watts"], "and it was another's in the offer"
    # with them in it: this is why
    raw = saved(e)
    assert m._withdraw_spend(raw, rec)
    eq([raw["origin"], origin.known(raw, w)["checked"]], [e["unspent"]["was"]["origin"], False], "the ones of before went over the ones of now")
    # and with the ones of the offer lost, what's put back is nobody's, and the rest is as it was
    n.pop("unspent")
    r = transition.moved(n, says, says, now, w, transition.BACK, None, None, B.rows(a))["notes"]
    knows = origin.known(noted.together(now, r), w)
    eq([knows["checked"], knows["watts"], knows["lowered"]], [True, False, [False]])


@test
def an_estimate_of_another():
    """What main.py works out for another charger, or from an older version's entry, with an offer in it: made of what they say alone, it's the same estimate, and it brings nobody's notes. With them in it, the ones from an older version's entry would bring them."""
    a = game()
    fps, ctx = m._game_fps(a, GOAL), m._tune_ctx(a, GOAL)
    was = {"watts": 15, "lowered": [17], "gfx": {S: "3"}}
    old = {"watts": 13, "lowered": [17, 15], "spent": "watts", "gfx": {S: "3"}, "new": ["watts"], "dir": "down", "build": "1"}
    n = {"origin": {"watts": note(), "gfx": {S: note()}}, "support": {"votes": []}, "unspent": {"origin": {"watts": note()}}}
    brought = {}
    for name, target, way in (("of an older version, still on offer", fps, f"{GOAL}@{m._fps_stop(fps)}"), ("offered at another target", 30, f"{GOAL}@{m._fps_stop(fps)}"), ("of another charger", fps, HERE.replace("|bat", "|ac"))):
        bare = {**saved(old), "unspent": {"as": ["1", GOAL, target], "was": saved(was)}, **({"place": PLACE, "at": 5} if "|" in way else {})}
        d = {way: noted.together(bare, n)}
        given = saved(d)
        out = m._tune_inherit(noted.plain(d), GOAL, fps, ctx)
        eq([out, d, noted.plain(d)], [m._tune_inherit({way: bare}, GOAL, fps, ctx), given, {way: bare}], name)
        assert out.get("inherited") and out.get("watts"), (name, out)
        text = lambda x: re.findall(r'"sid"', json.dumps(x))  # noqa: E731
        eq([text(out), noted.apart(out)], [[], (out, {})], name)
        brought[name] = bool(text(m._tune_inherit(copy.deepcopy(d), GOAL, fps, ctx)))
        # and with one already kept for here, that nobody's learned anything of yet
        kept = {"estimated": True, "votes": [{"kind": "ok"}], "at": 5}
        eq(noted.apart(m._with_estimate(noted.plain(d), saved(kept), GOAL, fps, ctx)), (m._with_estimate({way: bare}, saved(kept), GOAL, fps, ctx), {}), name)
    eq(brought, {"of an older version, still on offer": True, "offered at another target": True, "of another charger": False}, "with the notes in it, the ones that take the offer or what there was in it do bring them")
    # one worked out from a higher target, scaled
    bare = {**saved(old), "place": PLACE, "at": 5}
    above = {HERE.replace("60", "90"): noted.together(bare, n)}
    out = m._tune_inherit(noted.plain(above), GOAL, fps, ctx)
    eq([out["inherited"], out, noted.apart(out)], ["fps", m._tune_inherit({HERE.replace("60", "90"): bare}, GOAL, fps, ctx), (out, {})])
    eq(m._tune_inherit(saved(above), GOAL, fps, ctx), out, "(it only takes values, as for another charger: with the notes in it, it brings none either)")
    # once a session changes something of an estimate: what's taken from it is nobody's, and a step from what was played is its own
    a = game()
    retune(a, lambda g: g.update({f"{GOAL}@60": {"watts": 13, "lowered": [17, 15], "spent": "watts", "gfx": {S: "3"}, "build": "1"}}))
    with M.Through() as o:
        go(a, "optimize", SHORT, SHORT)
        eq([entries(a)[HERE]["watts"], "True" in str(M.known(o, a)), noted.apart(noted.together(entries(a)[HERE], M.notes(o, a)))[0]], [15, False, entries(a)[HERE]])
        go(a, "optimize", SHORT, SHORT, "optimize", SHORT, SHORT)
        k = M.known(o, a)
        eq([entries(a)[HERE]["gfx"][S], k["gfx"][S], k["watts"], k["floor"]], ["2", True, False, False])
    eq(noted.plain({"x": 3, "y": None, "z": {"watts": 1, "origin": {}}}), {"x": 3, "y": None, "z": {"watts": 1}})


@test
def nobody_brings_it():
    """Pure; and main.py brings it to read by what the entries say alone (test_tune_plain.py), and for a way of writing that nobody in it asks for (test_tune_together.py)."""
    root = Path(__file__).resolve().parent.parent
    code = ast.parse((root / "py_modules/advisor/noted.py").read_text())
    eq({y.name for x in ast.walk(code) if isinstance(x, (ast.Import, ast.ImportFrom)) for y in x.names}, {"copy", "outward"})
    calls = {x.func.id if isinstance(x.func, ast.Name) else x.func.attr for x in ast.walk(code) if isinstance(x, ast.Call) and isinstance(x.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time", "token_hex", "print"}, calls
    for f in (root / "main.py", *(root / "py_modules").rglob("*.py")):
        for x in ast.walk(ast.parse(f.read_text())):
            names = [y.name for y in x.names] + [getattr(x, "module", None) or ""] if isinstance(x, (ast.Import, ast.ImportFrom)) else [x.value] if isinstance(x, ast.Constant) and isinstance(x.value, str) and " " not in x.value else []
            assert f.name == "main.py" or not any(y.split(".")[-1] == "noted" or ".noted." in y for y in names), f

    def used(at, where=""):  # each use, and the function it's in
        for x in ast.iter_child_nodes(at):
            if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == "noted":
                yield where, x.attr
            yield from used(x, f"{where}.{x.name}".strip(".") if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else where)
    eq(sorted(used(ast.parse((root / "main.py").read_text()))), [("_offer_print", "plain"), ("_same_offer.what", "plain"), ("_tune_get", "plain"), ("_update_tune_in_turn", "apart"), ("_update_tune_in_turn", "plain"), ("_update_tune_in_turn", "together"), ("_update_tune_in_turn", "together")])


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
