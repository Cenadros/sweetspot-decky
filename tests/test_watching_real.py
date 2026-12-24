"""Block 06's watching (advisor/watching.py, advisor/observed.py) over the sessions the plugin's backend really notes, with their identity and their prints, next to what
today's learning really does with them (docs/design/b06/WATCHING.md). Made-up games in a folder of this run's own, checked for room and removed at the end; nothing real is
read nor written.  Usage: python3 tests/test_watching_real.py"""
import ast
import itertools
import json
import os
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from watch_bench import GOAL, R, S, TEXT, Watch, gather, game, m, observed, play, watching  # noqa: E402

from advisor import experiment as X, gains as G, identity as I  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def optimize(a):
    r = B.run(m.Plugin().apply_graphics(a, GOAL))
    assert r["ok"], r


def text(a, **k) -> str:
    """The game's file with some values changed, by whoever."""
    t = B.file_of(a).read_text()
    for name, v in k.items():
        t = re.sub(rf"^{name}=.*$", f"{name}={v}", t, flags=re.M)
    B.file_of(a).write_text(t)
    return t


def last(w):
    return w.said[-1]["said"]


def contrast(w):
    return [observed.beside_real(x["said"], x["real"], x["moves"]) for x in w.said]


def apart(x, y, at="") -> list:
    """Where two of them differ."""
    if isinstance(x, dict) and isinstance(y, dict):
        return [d for k in {**x, **y} for d in apart(x.get(k), y.get(k), f"{at}/{k}")]
    if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        return [d for u, v in zip(x, y) for d in apart(u, v, at + "[]")]
    return [] if x == y else [(at, str(x)[:80], str(y)[:80])]


def twice(a, w, **k):
    """Two sessions that fall short with the GPU busy: both would lower the first setting."""
    for _ in range(2):
        play(a, **k)
    eq([last(w)["today"], last(w)["offer"]["moves"], last(w)["beside"], last(w)["following"]], [{"kind": "gfx", "key": S, "steps": -1}, {S: "2"}, "same", "offered"])


@test
def from_the_first_session_to_a_hint():
    a = game()
    with Watch() as w:
        twice(a, w)
        x = w.seen["following"]
        eq(x["prints"][0], w.said[-1]["rec"]["ctx0"]["gfx"]["print"], "the session's own print, not one worked out from its values")
        assert x["prints"][0] != G.fingerprint(w.said[-1]["game"]["values"])
        eq([r["id"]["sid"] for r in x["sides"][0]], [s["rec"]["id"]["sid"] for s in w.said])
        foretold = x["prints"][1]
        play(a)
        eq(last(w)["following"], "offered", "played as it was: one more to compare with")
        optimize(a)
        play(a)
        eq([last(w)["following"], w.said[-1]["rec"]["ctx0"]["gfx"]["print"]], ["applied", foretold], "the print it'd have was the one it has")
        eq(I.is_the_change(x["whole"], w.said[-1]["rec"]["ctx0"]["whole"], x["moves"]), (True, None))
        for _ in range(2):
            play(a)
        c = last(w)["concluded"]
        eq([c["why"], c["result"], c["hint"]["state"], c["hint"]["confidence"]], ["three_each", None, "same", "weak"], "nobody confirmed the place: a hint")
        eq(w.wrote, [])
        assert "other" not in contrast(w) and contrast(w)[1] == "same", contrast(w)
        eq([x["said"].get("no_today") for x in w.said], [None, None, "checking", "checking", "checking", None])


@test
def what_today_does_is_what_it_says_of_it():
    """Made-up lives, through the real learning: each time it says what it did, or why it says nothing."""
    rnd, got, kinds = random.Random(5), [], set()
    for _ in range(14):
        a = game(((S, rnd.choice("123")), (R, rnd.choice("123"))), TEXT.replace("ShadowQuality=3", f"ShadowQuality={rnd.choice('123')}"))
        with Watch() as w:
            for _ in range(9):
                gpu, share, watts = rnd.choice([(97, 0.8, 10.0), (97, 0.7, 10.0), (55, 1.0, 9.0), (55, 1.0, 9.0), (70, 0.85, 14.9)])
                for _ in range(rnd.choice([1, 2, 2])):
                    play(a, share, gpu, watts=watts)
                if rnd.random() < 0.7:
                    optimize(a)
                    if (n := (m._tune_get(a, GOAL).get("watts"))):
                        m._set_last(a, steam={"fps": m._game_fps(a, GOAL), "watts": n})
            eq(w.wrote, [])
            for i, x in enumerate(w.said):
                how = observed.beside_real(x["said"], x["real"], x["moves"])
                assert how != "other", (i, x["said"]["today"], x["real"], x["game"]["limits"])
                got.append(how)
                kinds.add((x["real"] or {}).get("kind") if how == "same" else x["said"]["no_today"])
    assert got.count("same") > 3 * got.count("abstained") and {"gfx", "power", None} <= kinds, (got.count("same"), got.count("abstained"), kinds)


@test
def looking_changes_nothing():
    """The same sessions with it and without it: what's learned, the history, the proofs, the files and what the panel's told."""
    def story(on):
        a = game()
        with Watch() as w:
            w.on = on
            twice(a, w) if on else [play(a) for _ in range(2)]
            optimize(a)
            for _ in range(3):
                play(a, 1.0, 55)
        eq([len(w.said), w.wrote], [5 if on else 0, []])
        say = lambda x: saved(json.loads(re.sub(r'"(?:at|stamp)": ("[^"]*"|[\d.]+)', '"at": ""', json.dumps(x, default=str)).replace(str(a), "1000000")))  # noqa: E731
        p = m.Plugin()
        rows = [I.bare(r) for r in B.rows(a)]
        return say([m._load_tune()[str(a)], rows, B.file_of(a).read_text(), B.run(p.get_game(a))])
    old = B.CLOCK
    try:
        out = []
        for on in (True, False):
            B.CLOCK = itertools.count(1)
            out.append(story(on))
    finally:
        B.CLOCK = old
    for name, x, y in zip(("learned", "history", "file", "panel"), *out):
        eq(apart(x, y), [], name)
    root = Path(__file__).resolve().parent.parent
    brings = lambda f: {a.name for n in ast.walk(ast.parse(f.read_text())) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}  # noqa: E731
    assert not brings(root / "main.py") & {"watching", "observed", "experiment", "proposals"}, "nothing in the plugin calls it"
    eq([f.name for f in (root / "py_modules").rglob("*.py") if "observed" in brings(f)], [])
    src = root / "py_modules/advisor/observed.py"
    eq(brings(src), {"identity", "optimal", "prints"})
    calls = {n.func.id if isinstance(n.func, ast.Name) else n.func.attr for n in ast.walk(ast.parse(src.read_text())) if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time"}, calls


@test
def copies_and_repeats_say_nothing_new():
    a = game()
    with Watch() as w:
        play(a)
        row, g = w.said[-1]["rec"], w.said[-1]["game"]
        for again in (row, B.samples(a)[-1], {**row, "ev": {"n": 1}}):
            r = w.look(None, a, again, g)
            eq([r["repeated"], r["counted"], r["today"], r["offer"]], [True, False, None, None])
        w.said = w.said[:1]
        twice_ = [play(a), last(w)][1]
        eq([twice_["today"], twice_["offer"]["key"], len(w.seen["following"]["sides"][0])], [{"kind": "gfx", "key": S, "steps": -1}, S, 2], "each session once")
        # the copy comes first, and tells another story: neither is a reference
        b = game()
        w.seen, w.said = None, []
        play(b)
        odd = {**B.samples(b)[-1], "fps": 7}
        w.look(None, b, odd, w.said[-1]["game"])
        play(b)
        eq([last(w)["offer"], last(w)["no_offer"]], [None, "reference_short"])


@test
def a_reload_half_way_is_no_reference():
    a = game()
    with Watch() as w:
        play(a)
        play(a, end=False)
        launch = B.LAUNCH[a]
        play(a, p=B.plugin(fresh=True), launch=launch)
        eq([w.said[-1]["rec"]["id"]["doubt"], last(w)["today"], w.said[-1]["real"]], ["resumed", {"kind": "gfx", "key": S, "steps": -1}, {"kind": "gfx", "key": S, "steps": -1}], "today's learning takes it, as ever")
        eq([last(w)["offer"], last(w)["no_offer"]], [None, "reference_short"], "and here it proves nothing")
        eq([w.wrote, "other" in contrast(w)], [[], False])


@test
def what_others_change_isnt_the_change():
    # another setting, that the priority doesn't write: today's print doesn't see it, and the whole one does
    a = game()
    with Watch() as w:
        play(a)
        text(a, TextureQuality=1)
        play(a)
        eq([last(w)["today"]["key"], last(w)["offer"], last(w)["no_offer"]], [S, None, "reference_short"])
    # with the change in place, and it: that session isn't the candidate's
    a = game()
    with Watch() as w:
        twice(a, w)
        optimize(a)
        play(a)
        text(a, TextureQuality=0)
        play(a)
        x = w.seen["following"]
        eq([last(w)["following"], len(x["sides"][1]), x["thrown"][-1]["why"]], ["applied", 1, "other_graphics"])
        # and the player puts the setting itself elsewhere: it's theirs
        text(a, TextureQuality=3, ShadowQuality=1)
        play(a)
        eq([last(w)["concluded"]["why"], last(w)["concluded"]["hint"], last(w)["concluded"]["offers"]], ["edited", None, []])
    # another change than the one offered, before it's followed
    a = game()
    with Watch() as w:
        twice(a, w)
        text(a, ReflectionQuality=1)
        play(a)
        eq([last(w)["following"], last(w)["concluded"]], [None, None])


@test
def what_cant_be_read_isnt_a_change():
    if os.geteuid() == 0:
        return  # (as root everything can be read)
    for applied in (False, True):
        a = game()
        with Watch() as w:
            twice(a, w)
            if applied:
                optimize(a)
                play(a)
            was = saved(w.seen["following"])
            def shut(_ses):
                B.file_of(a).chmod(0)
            try:
                play(a, during=shut)
            except PermissionError:
                pass  # (the backend's own, later in the close: the session is already kept)
            finally:
                B.file_of(a).chmod(0o644)
            x = w.seen["following"]
            eq([last(w)["following"], last(w)["concluded"], last(w)["offer"], len(x["sides"][1])], [was["state"], None, None, len(was["sides"][1])], f"{applied}: neither edited, withdrawn nor counted")
            play(a)
            eq(last(w)["following"], was["state"], "and it goes on")
            eq(w.wrote, [])
    # not there at all, or no print for how it'd be left
    a = game()
    with Watch() as w:
        play(a)
        play(a)
        g = w.said[-1]["game"]
        for k, why in (({"prints": {}}, "print_unknown"), ({"prints": {G.fingerprint(g["values"]): [g["print"]]}}, "print_unknown"), ({"prints": {**g["prints"], G.fingerprint(g["values"]): ["other"]}}, "graphics_moved"),
                       ({"whole": None}, "graphics_unknown"), ({"files": {}}, "graphics_unknown")):
            seen = None
            for s in w.said[:2]:
                seen, r = watching.look(seen, s["rec"], {**s["game"], **k}, 1)
            eq([r["today"]["key"], r["offer"], r["no_offer"]], [S, None, why], str(k)[:40])


@test
def the_same_change_in_another_form():
    """The player writes 2.0 by hand where Optimize would have written 2: the same graphics by another name, and it goes by the one it has."""
    a = game()
    with Watch() as w:
        twice(a, w)
        foretold = w.seen["following"]["prints"][1]
        text(a, ShadowQuality="2.0")
        play(a)
        x = w.seen["following"]
        eq([last(w)["following"], x["prints"][1] == w.said[-1]["rec"]["ctx0"]["gfx"]["print"], x["prints"][1] == foretold, len(x["sides"][1])], ["applied", True, False, 1])


@test
def the_player_fixes_it():
    a = game()
    with Watch() as w:
        twice(a, w)
        B.run(m.Plugin().set_override(a, GOAL, S, "3"))
        play(a)
        eq([w.said[-1]["game"]["fixed"], last(w)["following"]], [[S], None])
        assert S not in [r["key"] for r in w.said[-1]["game"]["rows"]]


@test
def what_was_learned_and_what_the_menu_says_are_told_apart():
    a = game(((S, "0"), (R, "0")), TEXT.replace("Quality=3", "Quality=0"))
    with Watch() as w:
        for _ in range(2):
            play(a, 1.0, 50, watts=9.0)
        up = w.said[-1]["real"]
        eq([up["kind"], up["steps"], last(w)["today"]], ["gfx", 1, up], "room to spare goes to the image")
        optimize(a)
        for _ in range(2):
            play(a, 0.8, 97)
        eq([w.said[-1]["real"], last(w)["today"]["undo_raise"], contrast(w)[-1]], [{"kind": "gfx", "key": up["key"], "steps": -1}, True, "same"], "it didn't hold: back, by both")
        optimize(a)
        play(a, 1.0, 50, watts=9.0)
        g = w.said[-1]["game"]
        eq([g["limits"]["no_raise"], [r["cap"] for r in g["rows"] if r["key"] == up["key"]]], [[up["key"]], [False]], "raised once and didn't hold: said by itself, and not as its menu's most")
        play(a, 1.0, 50, watts=9.0)
        assert last(w)["today"] == w.said[-1]["real"] and last(w)["today"]["key"] != up["key"], "and both leave it alone"
        eq([w.wrote, "other" in contrast(w)], [[], False])


@test
def a_limit_nobody_knows_where_it_was_learned():
    a = game()
    with Watch() as w:
        for _ in range(2):
            play(a, 0.85, 70, watts=14.9)
        eq([w.said[-1]["real"], last(w)["today"]], [{"kind": "power", "watts": 17}] * 2)
        rec = saved(B.rows(a)[-1])
        assert m._tune_get(a, GOAL)["watts"] == 17
        g = gather(B.plugin(), a, rec)
        eq([g.get("unsure"), "watts" in json.dumps(g["limits"])], [None, False], "learned here, and it says so")
        f, whole = m.TUNE_FILE, saved(m._load_tune())
        try:
            for change in ({"place": None}, {"place": ["steam_deck_lcd"]}, {"place": []}, {"inherited": "x"}):
                gt = {**m._tune_get(a, GOAL), **change}
                eq(observed.learned_here(gt, "rog_ally_x"), False, str(change))
            d = saved(whole)
            for e in d[str(a)].values():
                e.pop("place", None)
            f.write_text(json.dumps(d))
            seen = None
            for s in w.said[:2]:
                seen, r = watching.look(seen, s["rec"], gather(B.plugin(), a, s["rec"]), 1)
                eq([r["today"], r["offer"], r["no_today"]], [None, None, "learned_unknown"])
        finally:
            f.write_text(json.dumps(whole))
        eq([observed.learned_here(x, "generic") for x in ({"watts": 9, "place": ["generic"]}, {"votes": [1]}, {})], [False, True, True], "on a console nobody knows nothing's signed yet: only when nothing was learned")


@test
def on_a_console_nobody_knows():
    a = game()
    B.forget()
    try:
        with B.Unknown(), Watch() as w:
            twice(a, w)
            mark = m.INSTALL_MARK.read_text()
            eq([all(I.ours(x["rec"], mark) for x in w.said), mark in json.dumps(w.seen), contrast(w)], [True, False, ["same", "same"]])
            optimize(a)
            play(a)
            eq([last(w)["following"], last(w)["no_today"]], ["applied", "learned_unknown"], "the test goes on by its own sessions; of today's nothing's said: nobody signed what it learned")
            was = saved(w.seen["following"])
            # another installation: its data was brought here
            B.forget()
            play(a)
            assert m.INSTALL_MARK.read_text() != mark
            eq([last(w)["concluded"]["why"], [o["do"] for o in last(w)["concluded"]["offers"]], w.seen["aside"], w.seen["following"]], ["another_install", ["back", "mine"], [was], None])
            # its mark can't be read: nothing moves
            m.INSTALL_MARK.write_text("damaged")
            before = saved(w.seen)
            rec = saved(B.rows(a)[-1])
            r = w.look(B.plugin(), a, {**rec, "at": "2027-01-01 10:00", "id": {**rec["id"], "sid": "x", "launch": None}})
            eq([w.seen["aside"], w.seen["following"], w.seen["entries"], r["counted"], r["offer"]], [before["aside"], None, before["entries"], False, None])
            # and it's back
            m.INSTALL_MARK.write_text(mark)
            play(a)
            eq([last(w)["following"], len(w.seen["following"]["sides"][1])], ["applied", 2])
            eq(w.wrote, [])
        # brought to a known console: it isn't its own, and today's is told as ever
        b = game()
        with Watch() as k:
            k.seen = saved(w.seen)
            play(b)
            eq([last(k)["following"], len(k.seen["aside"]), last(k).get("no_today")], [None, 1, None])
            play(b)
            eq([last(k)["today"], k.said[-1]["real"]], [{"kind": "gfx", "key": S, "steps": -1}] * 2)
    finally:
        B.forget()


@test
def older_sessions_go_on_being_history():
    """From before they had their identity and whole print: today's learning is told as ever, and there's no reference in them."""
    a = game()
    with Watch() as w:
        play(a)
        play(a)
        seen = None
        for s in w.said[:2]:
            seen, r = watching.look(seen, I.bare(s["rec"]), s["game"], 1)
        eq([r["today"], r["offer"], r["no_offer"]], [{"kind": "gfx", "key": S, "steps": -1}, None, "reference_short"])


@test
def only_its_own_sessions_are_compared():
    """Every session gains.compare() is given while watching: whole, of this console, and of nobody else's."""
    real, given = G.compare, []
    G.compare = lambda ref, cand, *x, **k: (given.extend([*ref, *cand]), real(ref, cand, *x, **k))[1]
    try:
        a = game()
        with Watch() as w:
            twice(a, w)
            optimize(a)
            play(a)
            other = saved(w.said[-1]["rec"])
            other["id"] = {"sid": "theirs", "launch": None, "part": 1, "doubt": None}
            other["at"] = "2027-02-02 10:00"
            for k in ("ctx0", "ctx1"):
                other[k]["where"]["device"] = "generic"
            r = w.look(None, a, other, w.said[-1]["game"])
            eq([r["counted"], len(w.seen["following"]["sides"][1])], [False, 1])
            play(a)
            play(a)
            eq(last(w)["concluded"]["why"], "three_after")
    finally:
        G.compare = real
    assert given and all(I.whole(r) and r["ctx0"]["where"]["device"] == "rog_ally_x" for r in given)


@test
def damaged_things_break_nothing():
    a = game()
    with Watch() as w:
        play(a)
        play(a)
        s = w.said[-1]
        for bad in ({"prints": "x"}, {"prints": [1]}, {"print": 3, "prints": None}, {"values": {}}, {"rows": []}, {"limits": {}}, {"whole": {"v": 1}}):
            seen, r = watching.look(saved(w.seen), {**s["rec"], "id": {**s["rec"]["id"], "sid": "n", "launch": None}, "at": "2027-03-03 10:00"}, {**s["game"], **bad}, 5)
            eq([r["writes"], saved(seen) == seen, X.read(seen["following"]) == seen["following"] if seen["following"] else True], [[], True, True], str(bad))


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
