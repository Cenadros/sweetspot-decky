"""Block 06's watching (advisor/watching.py, advisor/observed.py) over the sessions the plugin's backend really notes, with their identity and their prints, next to what
today's learning really does with them (docs/design/b06/WATCHING.md). Made-up games in a folder of this run's own, checked for room and removed at the end; nothing real is
read nor written.  Usage: python3 tests/test_watching_real.py"""
import ast
import collections
import itertools
import json
import os
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from watch_bench import GOAL, NOBODY_KNOWS, R, S, TEXT, Watch, gather, game, m, observed, plain, play, power_unknown, watching  # noqa: E402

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
    rnd, got, kinds, decided = random.Random(5), [], set(), collections.Counter()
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
                decided[(x["real"] or {}).get("kind") if how == "same" else None] += 1
                kinds.add((x["real"] or {}).get("kind") if how == "same" else x["said"]["no_today"])
    # (the ones where it decided something are counted by themselves: nothing next to nothing says little)
    assert decided["gfx"] >= 10 and decided["power"] >= 10 and got.count("abstained") < len(got) / 4, (decided, got.count("same"), got.count("abstained"))
    assert {"gfx", "power", None} <= kinds, kinds


@test
def what_varies_is_left_out_and_nothing_else():
    """Two runs are put side by side without what's of each one. A field that's lost, one more, or one that stops saying anything, isn't of a run: it's told."""
    one = {"at": 1, "checked_at": "24/12 07:03", "backup": "20261224-070300-00", "sid": "ab", "n": 3, "rows": [{"at": 5, "launch": None}], "1888001": {"appid": 1888001, "file": "x/1888001/y"}}
    two = {"at": 2, "checked_at": "24/12 07:04", "backup": "20261224-070400-00", "sid": "cd", "n": 3, "rows": [{"at": 6, "launch": None}], "1888002": {"appid": 1888002, "file": "x/1888002/y"}}
    said = plain(one, 1888001)
    eq([said, set(said)], [plain(two, 1888002), {"at", "checked_at", "backup", "sid", "n", "rows", "GAME"}])
    for k in one:
        assert plain({x: v for x, v in two.items() if x != ("1888002" if k == "1888001" else k)}, 1888002) != said, f"{k} is lost"
        if k != "1888001":
            assert plain({**two, k: None}, 1888002) != said, f"{k} says nothing"
    for other in ({**two, "stamp": 1}, {**two, "stamp": None}, {**two, "n": 4}, {**two, "at": "2"}, {**two, "backup": ""}, {**two, "rows": [{"at": 6}]}, {**two, "rows": [{"at": 6, "launch": "x"}]}, {**two, "rows": [{"launch": None}]}):
        assert plain(other, 1888002) != said, other
    assert plain({"at": 1, "backup": "abc"}, 1) != plain({"at": 1}, 1) != plain({"at": None}, 1) != plain({}, 1)
    eq(plain({"at": 1, "sid": "x"}, 7, ("at",)), {"at": "a number", "sid": "x"}, "and only of the ones it's told")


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
        p = m.Plugin()
        rows = [I.bare(r) for r in B.rows(a)]
        return plain([m._load_tune()[str(a)], rows, B.file_of(a).read_text(), B.run(p.get_game(a))], a, ("at", "checked_at", "stamp"))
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
    eq(brings(src), {"identity", "optimal", "prints", "watching"})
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
        return print("(as root everything can be read: what can't be isn't looked at)")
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
        for _ in range(2):
            play(a)
        c = last(w)["concluded"]
        eq([c["why"], [o["do"] for o in c["offers"]]], ["three_after", ["back", "mine"]], "and going back is there, as with any other form")
    # the one it was offered from, in another form: it isn't a change, nor one more to compare with
    a = game()
    with Watch() as w:
        twice(a, w)
        was = saved(w.seen["following"])
        text(a, ShadowQuality="3.0")
        play(a)
        eq([w.seen["following"], last(w)["following"]], [was, "offered"])


@test
def a_key_in_two_files_is_nobodys():
    a = game()
    with Watch() as w:
        play(a)
        play(a)
        g = w.said[-1]["game"]
    e = {"key": S, "format": "ini", "value": "3"}
    look = {"entries": [{**e, "file": "x"}, {**e, "file": "y"}, {**e, "file": "x", "key": R}], "places": {"x": "x", "y": "y"}, "texts": {"x": TEXT, "y": TEXT}}
    o = observed.game(GOAL, "rog_ally_x", g["values"], look, w_io(), g["rows"], {}, g["whole"], sure=True)
    eq(o["files"], {R: "x"})


def w_io():
    return {f: (m.GETTERS[f], m.SETTERS[f]) for f in m.GETTERS}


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


def retune(a, fn):
    """tune.json changed by hand: what another version, or another console, had left."""
    d = m._load_tune()
    fn(d.setdefault(str(a), {}))
    m.TUNE_FILE.write_text(json.dumps(d))


@test
def a_limit_nobody_knows_where_it_was_learned():
    a = game()
    with Watch() as w:
        for _ in range(2):
            play(a, 0.85, 70, watts=14.9)
        eq([w.said[-1]["real"], last(w)["today"]], [{"kind": "power", "watts": 17}] * 2)
        rec = saved(B.rows(a)[-1])
        assert m._tune_get(a, GOAL)["watts"] == 17
        eq([gather(B.plugin(), a, rec, o).get("unsure") for o in (w.origins, {}, None, {k: "x" for k in w.origins})], [None, True, True, True], "it was seen being learned; where it was played last isn't enough")
        assert "rog_ally_x" not in json.dumps(w.origins) and str(a) not in json.dumps(w.origins)
        # one thing in it that wasn't seen, and none of it is gone by
        whole = saved(m._load_tune())
        for change in ({"lowered": [21]}, {"watts": 19}, {"floor": 9}, {"no_raise": [S]}, {"raised": [R]}, {"gfx": {S: "1"}}):
            retune(a, lambda g: [e.update(change) for e in g.values()])
            eq(gather(B.plugin(), a, rec, w.origins).get("unsure"), True, str(change))
            m.TUNE_FILE.write_text(json.dumps(whole))


@test
def what_came_from_elsewhere_isnt_its_own_by_being_played():
    """From an older version, or with no place: today's learning goes on with it and writes down where it's played. That doesn't say where it was learned."""
    for old in ("older", "no_place"):
        a = game()
        gt = {"watts": 15, "lowered": [21], "spent": "watts", "raised": [R]}
        if old == "older":
            retune(a, lambda g: g.update({"equilibrado@60": gt}))
        else:
            with Watch() as w:
                w.on = False
                play(a)
            retune(a, lambda g: [(e.update(gt), e.pop("place", None)) for e in g.values()])
        with Watch() as w:
            for i in range(8):
                play(a, *((1.0, 55) if i < 2 else (0.8, 97)))
                if old == "older" or i == 0:
                    eq([last(w)["today"], last(w)["offer"], last(w)["no_today"]], [None, None, "learned_unknown"], f"{old} {i}")
                if i in (1, 4):
                    optimize(a)
            assert any(x["real"] for x in w.said) and m._tune_get(a, GOAL).get("place"), "the real one did go on, and it says a place now"
            # (with no place, the plugin itself lets go of it at the first session: what comes after starts from nothing, and it's seen)
            eq([bool(w.origins), w.wrote, "other" in contrast(w), "21" in json.dumps([x["said"] for x in w.said])], [old == "no_place", [], False, False])
            # forgotten, and learned again under its eyes: that's its own
            retune(a, lambda g: g.clear())
            optimize(a)
            for _ in range(2):
                play(a)
            eq(contrast(w)[-2:], ["same", "same"])
            assert last(w)["today"] == w.said[-1]["real"] and w.origins, last(w)


@test
def an_update_and_what_was_seen_late():
    # an update as it checks its first step: the plugin drops the check, and both votes count
    a = game()
    with Watch() as w:
        twice(a, w)
        optimize(a)
        play(a)
        eq(last(w)["no_today"], "checking")
        f = m.STEAM / f"steamapps/appmanifest_{a}.acf"
        f.write_text(f.read_text().replace('"buildid" "1"', '"buildid" "2"'))
        for _ in range(2):
            play(a)
        eq([w.said[-1]["real"], contrast(w)[-2:]], [{"kind": "gfx", "key": S, "steps": -1}, ["same", "same"]])
    # the plugin had a vote already: it says so, and catches up when the plugin starts over
    a = game()
    with Watch() as w:
        w.on = False
        play(a)
        w.on = True
        play(a)
        eq([last(w)["no_today"], last(w)["offer"], w.said[-1]["real"]["kind"]], ["started_late", None, "gfx"])
        optimize(a)
        while (m._tune_get(a, GOAL)).get("check"):
            play(a)
            optimize(a)
        said = len(w.said)
        for _ in range(3):
            play(a, 0.7, 97)
        assert set(contrast(w)[said:]) <= {"same", "abstained"}, contrast(w)
    # it stopped for a while, and the plugin has as many votes as it had, and they're others
    a = game()
    with Watch() as w:
        play(a)
        w.on = False
        for share, gpu in ((0.85, 80), (0.85, 80), (1.0, 55)):
            play(a, share, gpu)
        w.on = True
        eq([v["kind"] for v in m._tune_get(a, GOAL)["votes"]], ["spare"])
        play(a)
        eq([last(w)["today"], last(w)["offer"], last(w)["no_today"], w.said[-1]["real"]], [None, None, "started_late", None])
    # and it had nothing more to say, till it was forgotten
    a = game()
    with Watch() as w:
        for _ in range(2):
            for _ in range(3):
                play(a, 1.0, 80)
            retune(a, lambda g: g.clear())
        eq([contrast(w), [(x["real"] or {}).get("kind") for x in w.said].count("settled")], [["same"] * 6, 2])
    # settled, and then one that nobody knows how it was played: it stays so, for both of them
    for power in NOBODY_KNOWS.values():
        a = game()
        with Watch() as w:
            for _ in range(3):
                play(a, 1.0, 80)
            with power_unknown(power):
                play(a, 1.0, 80)
            play(a, 1.0, 55)
            play(a, 1.0, 55)
            eq([set(contrast(w)), [x["real"] for x in w.said][3:], m._tune_get(a, GOAL).get("settled")], [{"same"}, [None] * 3, True])
    # with nothing it could lower, that all's at its lowest isn't said
    a = game(limit=30)
    with Watch() as w:
        for k in (S, R):
            B.run(m.Plugin().set_override(a, GOAL, k, "3"))
        for _ in range(2):
            play(a)
        eq([w.said[-1]["game"]["rows"], w.said[-1]["real"], last(w)["today"], contrast(w)[-1]], [[], None, None, "same"])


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
            eq([last(w)["following"], last(w)["no_today"]], ["applied", "checking"], "what was learned here was seen, and it's signed as its own")
            rec = saved(B.rows(a)[-1])
            g = gather(B.plugin(), a, rec, w.origins)
            eq([g.get("unsure"), watching.learned(g, "generic").get("unsure"), mark in json.dumps(w.origins)], [None, None, False])
            was = saved(w.seen["following"])
            # another installation: its data was brought here
            B.forget()
            play(a)
            assert m.INSTALL_MARK.read_text() != mark
            eq(last(w)["no_today"], "learned_unknown", "nor what it had learned")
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
