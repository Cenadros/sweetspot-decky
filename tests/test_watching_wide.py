"""Block 06's watching on more games than the first bench had (docs/design/b06/WATCHING.md): just installed and with nothing known of them, with nothing that can be
edited, added as a shortcut, with JSON files, Unreal's that say each group twice; and played on the charger, on another screen and at an FPS of the player's. Through the
plugin's real backend, next to what today's learning really does.  Usage: python3 tests/test_watching_wide.py"""
import asyncio
import collections
import contextlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_group_step as G  # noqa: E402
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from watch_bench import GOAL, S, SEC, UE_FILE, Watch, at, gather, m, observed, play, ready, tree, watching  # noqa: E402

from advisor import identity as I  # noqa: E402

TESTS = []
SG, COPY = "ScalabilityGroups/sg.ShadowQuality", f"{SEC}/CustomScalabilityGroupSettings[{W.GROUPS.index('ShadowQuality') + 1}]"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def last(w):
    return w.said[-1]["said"]


def how(x):
    return observed.beside_real(x["said"], x["real"], x["moves"])


@contextlib.contextmanager
def without_the_rule():
    """Watching as it was before it knew that some that go together may not be moved as one (docs/design/b06/GROUPS.md): the negative control"""
    real = watching.together
    watching.together = lambda *x: ((-2, -1, 1), False)
    try:
        yield
    finally:
        watching.together = real


def profile(a, **k):
    """A checked profile, with what's given of it."""
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": f"Game{a}", "adapter_verified": True, **k}))
    return a


def only_binary(a):
    f = {"file": "{user}/Docs/a.sav", "format": "binario", "keys": [], "method": "manual"}
    return profile(a, capture=f, presets={GOAL: {"files": [], "tdp_w": 15}})


INI = {"file": "{user}/Docs/a.ini", "format": "ini", "keys": [S], "method": "manual"}
ENTRY = {"file": "{user}/Docs/a.ini", "format": "ini", "key": S, "value": "3", "label": S}
CLEAN = {
    "no_profile": lambda: W.bare(),
    "no_profile, a shortcut": lambda: W.shortcut(),
    "no_profile, and what it writes can't be read": lambda: W.bare({"Docs/Made/save.sav": "\0\1\2", "Docs/Made/settings.dat": "\0\3"}),
    "no_settings_file": lambda: profile(W.bare(), presets={GOAL: {"tdp_w": 15}}),
    "format_unknown": lambda: only_binary(W.bare({"Docs/a.sav": "\0\1\2"})),
    "file_missing": lambda: profile(W.bare(), capture=INI, presets={GOAL: {"files": [ENTRY], "tdp_w": 15}}),
    "not_editable": lambda: profile(W.bare({"Docs/a.ini": W.TEXT}), capture=INI, presets={GOAL: {"files": [], "tdp_w": 15}}),
}


@test
def with_nothing_to_go_by_it_says_so_and_the_session_is_kept():
    for name, make in CLEAN.items():
        why, a = name.partition(",")[0], make()
        before = tree()
        g = gather(B.plugin(), a, {})
        eq([g["blind"], g["values"], g["rows"], g["whole"]], [why, {}, [], None], name)
        eq(tree(), before, f"{name}: looking writes nothing, not even the first time")
        if why == "not_editable":  # its original values were kept, and then its profile named one more setting
            m._load_profile(a)
            d = json.loads((m.PROFILES_DIR / f"{a}.json").read_text())
            d["capture"]["keys"].append(W.T)
            (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps(d))
            before = tree()
            eq([gather(B.plugin(), a, {})["blind"], tree() == before], [why, True], "nor writes them again")
        if why == "format_unknown":
            continue  # (no profile there is says so: the backend itself stops as such a game opens, WATCHING.md)
        with Watch() as w:
            for i in range(3):
                play(a, (0.8, 0.8, 1.0)[i], (97, 97, 50)[i])
                r = last(w)
                eq([r["no_today"], r["no_offer"], r["today"], r["offer"], r["counted"], w.said[-1]["real"], how(w.said[-1])], [why, why, None, None, True, None, "abstained"], name)
            eq([w.wrote, w.origins, w.seen["entries"], w.seen["following"]], [[], {}, {}, None], name)
        rows = B.rows(a)
        eq([[r["fps"], r["w"], bool(r["id"]["sid"]), r["perf"]["state"]] for r in rows], [[48, 10.0, True, "below"]] * 2 + [[60, 10.0, True, "met"]], f"{name}: what was measured is there")
        assert not any("whole" in r["ctx0"] for r in rows if why in ("no_profile", "no_settings_file")), name
    eq(gather(B.plugin(), 1888999, {})["blind"], "no_profile", "one that isn't even installed")
    eq([observed.why_blind(p, m.GETTERS, True, [1]) for p in (None, {}, {"capture": None}, {"capture": {"format": "ini"}}, {"capture": {"file": "x"}}, {"capture": {"file": "x", "format": "ini"}})],
       ["no_profile", "no_profile", "no_settings_file", "no_settings_file", "format_unknown", None])
    eq(observed.why_blind({"unsupported": {"file": True}}, m.GETTERS, False, []), "format_unknown", "or if the profile, as it's read, says so itself")


@test
def the_first_time_its_settings_show_up():
    """A game nobody knows, that writes its settings while it's played: nothing's said till the plugin finds them, and from then on it's as any other."""
    for make in (W.bare, W.shortcut):
        a = make()
        with Watch() as w:
            play(a)
            eq(last(w)["no_today"], "no_profile")
            f = m.STEAM / f"steamapps/compatdata/{a}/pfx/drive_c/users/steamuser/{UE_FILE}"
            f.parent.mkdir(parents=True)
            f.write_text(W.unreal_text())
            assert asyncio.run(m.Plugin().get_game(a, True))["can_apply_graphics"]
            ready(a)
            for _ in range(2):
                play(a)
            eq([w.said[-1]["real"], last(w)["today"], how(w.said[-1]), w.wrote], [{"kind": "gfx", "key": SG, "steps": -1}] * 2 + ["same", []], make.__name__)
            eq([last(w)["offer"]["moves"], len(w.seen["following"]["sides"][0])], [{SG: "0", COPY: "0"}, 2], "and the first session, with nothing known of it, is no reference")


@test
def unreals_second_place():
    a = W.unreal()
    with Watch() as w:
        for _ in range(2):
            play(a)
        eq([w.said[-1]["moves"], last(w)["today_moves"], last(w)["offer"]["moves"], last(w)["beside"]], [{SG: 0, COPY: 0}, {SG: "0", COPY: "0"}, {SG: "0", COPY: "0"}, "same"], "both places, as Optimize leaves them")
        ready(a)
        play(a)
        eq([last(w)["following"], w.seen["following"]["exp"]["keys"], len(w.seen["following"]["sides"][1])], ["applied", [SG, COPY], 1])
        # one of the two changed by hand: they don't agree, and that's no proof of anything
        t = W.settings(a).read_text()
        W.settings(a).write_text(t.replace(f"CustomScalabilityGroupSettings[{W.GROUPS.index('ShadowQuality') + 1}]=0", f"CustomScalabilityGroupSettings[{W.GROUPS.index('ShadowQuality') + 1}]=2"))
        play(a)
        eq([last(w)["concluded"]["why"], last(w)["concluded"]["hint"], w.wrote], ["edited", None, []])
    # set by the player, either of them: today's learning goes on as it does, and here nobody knows which one the game goes by
    GI = "ScalabilityGroups/sg.GlobalIlluminationQuality"
    for fixed in (COPY, SG):
        a = W.unreal()
        B.run(m.Plugin().set_override(a, GOAL, fixed, "3"))
        ready(a)
        with Watch() as w:
            for _ in range(2):
                play(a)
            eq([w.said[-1]["real"], w.said[-1]["moves"], last(w)["today"], how(w.said[-1])], [{"kind": "gfx", "key": GI, "steps": -1}, {GI: 0, COPY.replace("[3]", "[4]"): 0}, {"kind": "gfx", "key": GI, "steps": -1}, "same"], fixed)
            eq([last(w)["offer"], last(w)["no_offer"], w.said[-1]["game"]["whole"]["why"], fixed in last(w)["today_moves"]], [None, "graphics_unknown", "split", False], fixed)


@test
def the_second_place_that_isnt_as_its_group():
    """The player's on the second place of one group, or of them all, or the two at another value: watching says what the plugin does. NEGATIVE CONTROL: without the rule it'd lower what the plugin leaves"""
    GI, sg = "ScalabilityGroups/sg.GlobalIlluminationQuality", {"kind": "gfx", "key": SG, "steps": -1}
    copies = [f"{SEC}/CustomScalabilityGroupSettings[{i + 1}]" for i in range(len(W.GROUPS))]
    for name, theirs, value, real in (("one, at the same", [COPY], "3", {"kind": "gfx", "key": GI, "steps": -1}), ("one, at another", [COPY], "1", {"kind": "gfx", "key": GI, "steps": -1}), ("all of them", copies, "3", None)):
        for rule in (True, False):
            a = W.unreal()
            for k in theirs:
                B.run(m.Plugin().set_override(a, GOAL, k, value))
            ready(a)
            with contextlib.nullcontext() if rule else without_the_rule(), Watch() as w:
                for _ in range(2):
                    play(a)
                x = w.said[-1]
                eq([x["real"], last(w)["today"], how(x) == "other", w.wrote], [real, real if rule else sg, not rule, []], (name, rule))


@test
def one_left_out_before_its_looked_at():
    """One of the two at a value nobody knows, or missing, or that Optimize can't write, or whose step would bring frame generation, whichever it is: watching says what the plugin does, with the other free, or the player's. NEGATIVE CONTROL: without left_apart, more watts than the plugin"""
    entry, brings, told, seen = m._tune_entry, m._generates, observed.left_apart, []
    for name, key, value in [(v, k, v) for k in (S, G.R) for v in ("9", "custom", None)] + [(n, k, "3") for n in ("not writable", "frame generation") for k in (S, G.R)]:
        for theirs in (False, True):
            for rule in (True, False) if name == "9" and key == S and not theirs else (True,):
                a, _ = G.only_one_written(key, value) if name != "frame generation" else (G.pair(), None)
                if theirs:
                    G.own(a, G.R if key == S else S, "3")
                if name == "not writable":
                    m._tune_entry = lambda spec, k, v, bad=key: None if k == bad else entry(spec, k, v)
                if name == "frame generation":
                    m._generates = lambda e, menus, bad=key: e["key"] == bad and str(e.get("value")) == "2" or brings(e, menus)
                if not rule:
                    observed.left_apart = lambda *x: False
                try:
                    with Watch() as w:
                        G.go(a, "optimize", G.SHORT, G.SHORT)
                finally:
                    m._tune_entry, m._generates, observed.left_apart = entry, brings, told
                x = w.said[-1]
                eq([last(w)["today"] == x["real"], last(w).get("no_today"), w.wrote, w.failed], [rule, None, [], []], (name, key, theirs, rule, last(w)["today"], x["real"]))
                seen.append((x["real"] or {}).get("kind"))
    assert {None, "power", "gfx"} == set(seen), seen


@test
def the_rule_by_itself():
    sc = {"kind": "scale", "order": ["0", "1", "2", "3"]}
    r = {"key": "a", "category": "shadows", "scale": sc, "also": ["b"]}
    w = lambda a, b, fixed=(), game=(), **k: watching.together({**r, **k}, {"a": a, "b": b}, fixed, game)  # noqa: E731
    ALL, NONE = (-2, -1, 1), ()
    eq([w("3", 3), w("0", "0"), watching.together({**r, "also": []}, {}, ["a"])], [(ALL, False)] * 3)
    eq([w("3", "2"), w("3", "3", ["b"]), w("3", "3", (), ["b"]), w("3", None)], [(NONE, True)] * 4)
    eq([w("0", "2"), w("0", "2", second=["b"]), w("3", "3", ["a", "b"]), w("9", "9")], [(NONE, True), (NONE, False), (NONE, False), (NONE, False)], "the second place, by itself, is nothing left to lower")
    eq(w("3", "3", scales={"b": {"kind": "scale", "order": ["0", "2", "3"]}}), ((-1, 1), False), "one step down is the same, and two aren't")
    eq([w("3", "3.0"), w("3", "2.0")], [(ALL, False), (NONE, True)])
    # each one's own scale, as the backend's table gives it
    table, other = [{"key": "a", "category": "shadows", "optimal": "3", "also": ["b"]}], {"kind": "scale", "order": ["0", "2", "3"]}
    for b, moves in ((sc, ALL), (other, (-1, 1)), (None, NONE)):
        got = observed.rows(table, {"a": sc, "b": b}, {"a": "3", "b": "3"}, mirrors={"a": ["c"]})[0]
        eq([watching.together(got, dict.fromkeys("abc", "3"))[0], got["second"]], [moves, ["c"]], b)


GAMES = {"ini": W.game, "json": W.in_json, "unreal": W.unreal, "shortcut": lambda: ready(found(W.shortcut({UE_FILE: W.unreal_text()}))), "copy fixed": lambda: fixing(COPY), "group fixed": lambda: fixing(SG)}
PLACES = {"battery": {}, "charger": {"plugged": True}, "external": {"screen": "external"}, "external, charger": {"screen": "external", "plugged": True}}


def found(a):
    assert asyncio.run(m.Plugin().get_game(a, True))["can_apply_graphics"]
    return a


def fixing(key):
    a = W.unreal()
    B.run(m.Plugin().set_override(a, GOAL, key, "3"))
    return ready(a)


@test
def each_kind_of_game_in_each_place():
    """From the first session to the end of what's followed, with JSON, Unreal and a shortcut, wherever it's played and at whatever FPS: never another answer than the real one."""
    for kind, make in GAMES.items():
        for n, (where, k) in enumerate(PLACES.items()):
            for fps in ((None, 45)[n % 2],):
                name = f"{kind}, {where}, {fps}"
                with at(**k):
                    a = make()
                    if fps:
                        B.run(m.Plugin().set_fps_target(a, fps))
                        ready(a)
                    with Watch() as w:
                        for i in range(5):
                            play(a)
                            if i == 1:
                                eq([last(w)["today"], how(w.said[-1])], [w.said[-1]["real"], "same"], name)
                                assert w.said[-1]["real"]["kind"] == "gfx", name
                                eq([bool(last(w)["offer"]), w.said[-1]["rec"]["target"]], ["fixed" not in kind, fps or w.said[-1]["rec"]["target"]], name)
                                ready(a)
                        assert "other" not in map(how, w.said), (name, [(x["said"]["today"], x["real"]) for x in w.said])
                        eq([w.wrote, m.evidence.context(w.said[-1]["rec"])[0::2]], [[], [k.get("screen", "own"), k.get("plugged", False)]], name)
                        if "fixed" not in kind:
                            # (once the change is in the file; what comes after, going back by today's learning, changes only what's recommended)
                            eq([w.said[-1]["said"]["following"] or w.said[-1]["said"]["concluded"]["why"], len(w.said)], ["applied" if last(w)["following"] else "three_after", 5], name)


@test
def moving_about_half_way():
    """Lives that change of place and of FPS between sessions: each way of playing has its own votes, and what's followed waits for its own."""
    rnd, got, decided, why = random.Random(9), collections.Counter(), collections.Counter(), collections.Counter()
    for n in range(12):
        kind = list(GAMES)[n % len(GAMES)]
        a = GAMES[kind]()
        with Watch() as w:
            for _ in range(8):
                with at(**rnd.choice([{}, {}, *PLACES.values()])):
                    if rnd.random() < 0.3:
                        B.run(m.Plugin().set_fps_target(a, rnd.choice([None, 40, 45])))
                    n_ = m._tune_get(a, GOAL).get("watts")
                    ready(a, n_ or 15)
                    gpu, share, watts = rnd.choice([(97, 0.8, 10.0), (97, 0.7, 10.0), (55, 1.0, 9.0), (70, 0.85, 14.9)])
                    for _ in range(rnd.choice([1, 2, 3])):
                        play(a, share, gpu, watts=watts)
            eq(w.wrote, [], kind)
            for i, x in enumerate(w.said):
                assert how(x) != "other", (kind, i, x["said"]["today"], x["said"]["today_moves"], x["real"], x["moves"], x["game"]["limits"])
                got[how(x)] += 1
                why[x["said"].get("no_today")] += 1
                decided[(x["real"] or {}).get("kind") if how(x) == "same" else None] += 1
    # (it abstains more than it speaks: what was learned at one place is only an estimate at the next, and nobody saw it being learned there)
    assert got["same"] >= 40 and decided["gfx"] >= 8 and decided["power"] >= 5 and set(why) <= {None, "learned_unknown", "checking", "started_late"}, (got, decided, why)


@test
def another_place_is_another_question():
    a = W.in_json()
    with Watch() as w:
        for _ in range(2):
            play(a)
        x = saved(w.seen["following"])
        ready(a)
        with at(plugged=True):
            play(a)
        eq([len(w.seen["following"]["sides"][1]), last(w)["following"]], [0, "applied"], "on the charger: followed, and it doesn't count")
        with at(screen="external"):
            play(a)
        eq([len(w.seen["following"]["sides"][1]), w.seen["following"]["paused"]], [0, ["screen"]])
        play(a)
        eq([len(w.seen["following"]["sides"][1]), w.seen["following"]["paused"], w.seen["following"]["seal"]], [1, None, x["seal"]], "back, and it goes on")
        eq([w.wrote, "other" in map(how, w.said)], [[], False])


@test
def a_shortcut_is_told_by_its_program():
    a = found(W.shortcut({UE_FILE: W.unreal_text()}))
    ready(a)
    with Watch() as w:
        for _ in range(2):
            play(a)
        eq([w.said[-1]["rec"]["build"], bool(m.evidence.version(w.said[-1]["rec"])), last(w)["today"], how(w.said[-1])], [None, True, {"kind": "gfx", "key": SG, "steps": -1}, "same"])
        eq(last(w)["following"], "offered")
        # its program is another one now: another version, and it starts over in both
        next(e for n, e in W.ALL if n == a).write_bytes(b"MZ made up, and updated")
        ready(a)
        play(a)
        eq([last(w)["concluded"]["why"], [o["do"] for o in last(w)["concluded"]["offers"]]], ["another_version", ["back", "mine"]], "the change was put in the file with the new one: it's told, and nothing's compared")
        eq(["other" in map(how, w.said), w.wrote], [False, []])
    a = found(W.shortcut({UE_FILE: W.unreal_text()}))
    ready(a)
    with Watch() as w:
        for _ in range(2):
            play(a)
        ready(a)
        play(a)
        eq(last(w)["following"], "applied")
        next(e for n, e in W.ALL if n == a).write_bytes(b"MZ made up, and updated")
        play(a)
        eq([last(w)["concluded"]["why"], [o["do"] for o in last(w)["concluded"]["offers"]], "other" in map(how, w.said), w.wrote], ["another_version", ["back", "mine"], False, []])


@test
def a_shortcut_that_opens_another_game():
    """Its id is another game's now: what was noted of the first one waits for it, and says nothing of the second."""
    a = found(W.shortcut({UE_FILE: W.unreal_text()}))
    ready(a)
    with Watch() as w:
        for _ in range(2):
            play(a)
        ready(a)
        play(a)
        was, origins = saved(w.seen), saved(w.origins)
        eq([was["following"]["state"], bool(origins)], ["applied", True])
        i, first = next((i, e) for i, (n, e) in enumerate(W.ALL) if n == a)
        second = first.parent.parent / "Another/Another.exe"
        second.parent.mkdir()
        second.write_bytes(b"MZ another game")
        try:
            W.ALL[i] = (a, second)
            W.write_shortcuts()
            play(a)
            eq([last(w)["following"], last(w)["concluded"], last(w)["today"], w.seen["following"], w.origins], [None, None, None, None, {}])
            eq(len(w.seen["known"]), 1, "it starts from nothing")
        finally:
            W.ALL[i] = (a, first)
            W.write_shortcuts()
        play(a)
        eq([w.seen["following"]["seal"], len(w.seen["known"]), w.wrote], [was["following"]["seal"], len(was["known"]) + 1, []], "and the first one's is where it was")


@test
def the_file_goes_and_comes_back():
    """What was going on isn't lost for a file that isn't there one day, whatever its format."""
    for make in (W.in_json, W.unreal):
        a = make()
        with Watch() as w:
            for _ in range(2):
                play(a)
            ready(a)
            play(a)
            was, f = saved(w.seen["following"]), W.settings(a)
            text = f.read_bytes()
            play(a, during=lambda _s: f.unlink())
            eq([last(w)["no_today"], last(w)["following"], len(w.seen["following"]["sides"][1])], ["file_missing", "applied", len(was["sides"][1])], make.__name__)
            f.write_bytes(text)
            play(a)
            eq([last(w)["following"], len(w.seen["following"]["sides"][1]), w.wrote], ["applied", 2, []], make.__name__)
        # and one that says nothing that can be understood
        a = make()
        with Watch() as w:
            for _ in range(2):
                play(a)
            f = W.settings(a)
            text = f.read_bytes()
            play(a, during=lambda _s: f.write_text("{not what it was"))
            eq([last(w)["following"], last(w)["offer"], last(w)["concluded"], how(w.said[-1]) != "other"], ["offered", None, None, True], make.__name__)
            f.write_bytes(text)
            play(a)
            eq(last(w)["following"], "offered", make.__name__)


@test
def going_back_isnt_lost_for_a_file_that_isnt_there():
    """Its time was up, and that very day the file couldn't be read: it isn't ended blind, with nothing to offer. It's told when it can be."""
    for shut in (lambda f: f.unlink(), lambda f: f.write_text("{not what it was")):
        a = W.in_json()
        with Watch() as w:
            for _ in range(2):
                play(a)
            ready(a)
            play(a)
            f = W.settings(a)
            text = f.read_bytes()
            w.t += 20 * 24 * 3600
            play(a, during=lambda _s: shut(f))
            eq([last(w)["following"], last(w)["concluded"]], ["applied", None])
            f.write_bytes(text)
            play(a)
            eq([last(w)["concluded"]["why"], [o["do"] for o in last(w)["concluded"]["offers"]], w.wrote], ["idle", ["back", "mine"], []])


@test
def the_bench_would_tell():
    """One setting the plugin moves and the watcher doesn't know of isn't taken for agreeing, nor an error in the bench for nothing."""
    a, real = W.game(limit=30), observed.rows
    observed.rows = lambda *x, **k: []
    try:
        with Watch() as w:
            for _ in range(2):
                play(a)
        eq([w.said[-1]["real"]["key"], how(w.said[-1])], [S, "other"])
    finally:
        observed.rows = real
    for at_ in (1, 2):  # before the lesson and after it
        a, real, n = W.game(), W.would, []

        def breaks(x):
            n.append(1)
            if len(n) == at_:
                raise KeyError("made up")
            return real(x)
        W.would = breaks
        try:
            with Watch() as w:
                play(a)
            raise AssertionError("it wasn't told")
        except AssertionError as e:
            assert "made up" in str(e), (at_, e)
        finally:
            W.would = real


@test
def nothing_is_made_up_when_blind():
    """Damaged or half given: it says it's blind, whatever else there is."""
    a = W.game()
    with Watch() as w:
        play(a)
        play(a)
        s = w.said[-1]
        for why in ("no_profile", "file_missing"):
            g = observed.blind(GOAL, why, None, s["game"]["limits"], {"votes": [{"kind": "gpu"}]})
            rec = {**s["rec"], "at": "2027-01-01 10:00", "id": {**s["rec"]["id"], "sid": why, "launch": None}}
            seen, r = watching.look(saved(w.seen), rec, g, 9)
            eq([r["no_today"], r["no_offer"], r["today"], r["today_moves"], r["offer"], seen["following"]["state"], saved(seen) == seen], [why, why, None, {}, None, "offered", True])
            eq(I.whole(rec), True)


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
