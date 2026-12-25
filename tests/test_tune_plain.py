"""Learning reads tune.json by what its entries say alone (main.py's _tune_get, and what _update_tune makes an estimate of; advisor/noted.py, docs/design/b06/NOTES.md), and writes the others as they were, with what may be
noted in them. Nobody notes anything yet: the notes here are made up, or transition.py's. The entry that's changed takes its own along only on the bench. On made-up games in a folder of the run's own.
Usage: python3 tests/test_tune_plain.py"""
import itertools
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_noted as N  # noqa: E402
import test_session_ids as B  # noqa: E402
import test_transition as M  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m, origin, saved, who  # noqa: E402
from test_noted import PLACE, SAID, all_notes, go_on  # noqa: E402
from test_origin_real import FAR, GOAL, HERE, OLD, S, SHORT, SPARE, STEADY, eq, game, go, optimize, pair, retune  # noqa: E402
from test_outward import Out  # noqa: E402

from advisor import noted  # noqa: E402

TESTS = []
CHARGER, TV, SMALL, QUALITY, FASTER = HERE.replace("|bat", "|ac"), HERE.replace("|own|", "|external|"), HERE.replace("1920x1080", "1280x720"), HERE.replace("equilibrado", "calidad"), HERE.replace("@=60", "@=90")
STOP, ELSEWHERE = f"{GOAL}@60", HERE.replace("@=60", "@=45")


def test(f):
    TESTS.append(f)
    return f


def file() -> dict:
    return json.loads(m.TUNE_FILE.read_text())


def says(**k) -> dict:
    return {**saved(SAID), "gfx": {S: "2"}, "raised": [], "no_raise": [], "mirrors": {}, "check": {**saved(SAID["check"]), "key": S, "also": []}, "unspent": {"as": ["1", GOAL, 60], "was": {"watts": 15, "gfx": {S: "3"}, "lowered": [17]}}, "place": PLACE, **k}


def others(a, but=()) -> int:
    """Entries of all kinds next to the one that's played, each with notes everywhere they go: another charger, screen, resolution, priority and target, one of an older version, one brought from another console, and another
    game's. → that other game"""
    b = game()
    rows = {CHARGER: says(), TV: says(), SMALL: says(), QUALITY: says(), FASTER: says(), STOP: says(place=None), ELSEWHERE: says(place=["steam_deck_lcd", "own", [1920, 1080]]), f"bateria@{m._fps_stop(60)}": says(place=None)}
    retune(a, lambda g: g.update({k: noted.together(v, all_notes()) for k, v in rows.items() if k not in but}))
    retune(b, lambda g: g.update({HERE: noted.together(says(), all_notes()), CHARGER: noted.together(says(), all_notes())}))
    return b


def rest(a, *ways) -> str:
    """All the file but those entries of that game, just as it's written: in its order too, that decides between two estimates that are as good."""
    d = file()
    d[str(a)] = {k: v for k, v in d.get(str(a), {}).items() if k not in ways}
    return json.dumps(d)


def noted_in(x) -> int:
    return (x if isinstance(x, str) else json.dumps(x)).count('"sid"')


def without():
    """The same file with nothing noted."""
    m.TUNE_FILE.write_text(json.dumps({a: noted.plain(g) for a, g in file().items()}))


# ---------------------------------------------------------------- reading

@test
def read_by_what_it_says():
    """What's recommended for each priority, target, screen and charger, learned there or an estimate, also with what this console wouldn't take: just what it'd be with nothing noted, and with none of it in."""
    a = game()
    others(a)
    retune(a, lambda g: g.update({HERE: noted.together(says(), all_notes())}))
    asks = [(goal, fps, ctx, raw) for goal in m.optimal.GOALS for fps in (None, 30, 45, 60, 90) for ctx in (None, ["own", "1920x1080", "ac"], ["external", "1920x1080", "bat"], ["own", "800x600", "bat"]) for raw in (False, True)]
    ctx = m._tune_ctx(a, GOAL)
    asks = [(g, f, x and type(ctx)(x), r) for g, f, x, r in asks]
    kept = m.TUNE_FILE.read_text()
    got = [saved(m._tune_get(a, *x)) for x in asks]
    eq(m.TUNE_FILE.read_text(), kept, "reading touches nothing")
    without()
    eq([got, noted_in(got)], [[saved(m._tune_get(a, *x)) for x in asks], 0])
    assert {x.get("inherited") for x in got} >= {None, "context", "fps"} and sum(map(bool, got)) > 50, "learned there, and estimates"
    # an older version's, still on offer: the one that would bring what there was, whole
    a = game()
    retune(a, lambda g: g.update({STOP: noted.together(says(place=None), all_notes())}))
    e = m._tune_get(a, GOAL)
    eq([e["inherited"], noted_in(e), "unspent" in e], ["before", 0, True])


# ---------------------------------------------------------------- writing another

@test
def the_others_are_written_as_they_were():
    """Sessions that teach: votes, a step and its check, an offer accepted, taken back, settled. The rest of the file is what it was, each time, notes and all; and what's learned is what it'd be with none noted."""
    seq = (SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, SHORT, "optimize", SPARE, SPARE, "optimize", STEADY, STEADY, STEADY)
    for make in (game, pair, W.unreal):
        out = []
        for keep in (True, False):
            a, B.CLOCK, steps = make(), itertools.count(1), []
            others(a)
            if not keep:
                without()
            was = rest(a, HERE)
            assert bool(noted_in(was)) == keep
            for x in seq:
                go_on(a, (x,))
                eq(rest(a, HERE), was, f"{make.__name__} {x}")
                steps.append(W.plain(entries(a).get(HERE), a))
            out.append(steps)
            eq(noted_in(entries(a)[HERE]), 0, "nor does it take any from an estimate")
        eq(out[0], out[1], make.__name__)
        assert len({json.dumps(x) for x in out[0]}) > 8, "it did learn"


@test
def each_way_of_playing_and_nothing_else():
    """One change in each of the entries, in turn, that has none noted: only that one is another."""
    for way in (HERE, CHARGER, TV, SMALL, QUALITY, FASTER):
        a = game()
        others(a, but=(way,))
        retune(a, lambda g: g.update({way: says()}))
        was = rest(a, way)
        goal, _, at = way.partition("@=")
        fps, *ctx = at.split("|")
        real = m._tune_key
        m._tune_key = lambda *x, w=way: w  # (which one it is, is asked for by its own name)
        try:
            eq(m._update_tune(a, goal, lambda g: g.update(floor=11) or "told", int(fps), m._tune_ctx(a, goal)), "told", way)
        finally:
            m._tune_key = real
        eq([rest(a, way), entries(a)[way]["floor"], entries(a)[way]["gfx"]], [was, 11, {S: "2"}], way)


@test
def an_offer_taken_back():
    """main.py's _withdraw_spend, by the backend's own steps: what the entry had before is put back, and what's noted in the others isn't touched nor brought."""
    a = game()
    others(a)
    was = rest(a, HERE)
    go(a, SPARE, SPARE, "optimize", SPARE, SPARE)
    e = entries(a)[HERE]
    before = e["unspent"]["was"]
    assert before["watts"] != e["watts"] and e["new"], e
    go(a, SHORT)
    now = entries(a)[HERE]
    eq([{k: now[k] for k in m.SPENDS if k in now}, "unspent" in now, "new" in now, noted_in(now)], [before, False, False, 0])
    eq(rest(a, HERE), was)


@test
def the_first_time_from_an_estimate():
    """Learned for the first time, from another charger's, an older version's or a higher target: the entry it's made of stays as it was with its notes. (These take only values; the one that would bring notes is
    an_offer_of_another_entry_brings_no_notes.)"""
    for way in (CHARGER, STOP, FASTER):
        out = []
        for keep in (True, False):
            a, B.CLOCK = game(), itertools.count(1)
            retune(a, lambda g: g.update({way: noted.together(says(check=None, **({"place": None} if way == STOP else {})), all_notes() if keep else {})}))
            was = rest(a, HERE)
            optimize(a)
            go(a, SHORT, SHORT)
            eq([rest(a, HERE), noted_in(entries(a)[HERE])], [was, 0], way)
            out.append(W.plain(entries(a)[HERE], a))
        eq(out[0], out[1], way)


@test
def an_offer_of_another_entry_brings_no_notes():
    """An older version's entry, still on offer: its estimate brings the offer whole, with what there was before it. Learned here from it, or taken back here, the new entry says what they say and has nobody's notes; and the older one
    keeps its own."""
    b = game()
    go(b, SHORT)
    played = m.evidence.same_config(B.rows(b)[-1], plug=False, build=False)
    for name, fn in {"changed": lambda g: g["gfx"].update({S: "1"}), "taken back": lambda g: m._withdraw_spend(g, B.rows(b)[-1])}.items():
        out = []
        for keep in (True, False):
            a = game()
            old = {**says(place=None, check=None), "unspent": {**says()["unspent"], "as": played}}
            retune(a, lambda g: g.update({STOP: noted.together(old, all_notes() if keep else {})}))
            was, seen = rest(a, HERE), []

            def change(g):
                seen.append([bool((g.get("unspent") or {}).get("was")), noted_in(g)])
                return fn(g)
            m._update_tune(a, GOAL, change, 60)
            now = entries(a)[HERE]
            eq([seen, noted_in(now), noted.apart(now)[1], rest(a, HERE)], [[[True, 0]], 0, {}, was], f"{name} {keep}")
            eq(now.get("watts"), {"changed": 13, "taken back": 15}[name], "it did what it says")
            out.append({k: v for k, v in now.items() if k != "at"})
        eq(out[0], out[1], name)


# ---------------------------------------------------------------- nothing written

def as_it_was(a, fn, *args):
    """What the file and its folder had before and after something."""
    had = (m.TUNE_FILE.read_bytes(), m.TUNE_FILE.stat().st_mtime_ns, m.TUNE_FILE.stat().st_ino)
    out = fn(*args)
    eq((m.TUNE_FILE.read_bytes(), m.TUNE_FILE.stat().st_mtime_ns, m.TUNE_FILE.stat().st_ino), had, "the file isn't written")
    return out


@test
def an_estimate_that_nothing_changes():
    """It isn't written down as if it were learned, and what's answered is what it answered."""
    a = game()
    others(a)
    seen = []
    eq(as_it_was(a, m._update_tune, a, GOAL, lambda g: seen.append(saved(g)) or "same", 60), "same")
    assert seen[0].get("inherited") and seen[0].get("gfx") and not noted_in(seen), seen
    # nor one of its own that has them: there was nothing to write
    retune(a, lambda g: g.update({HERE: noted.together(says(), all_notes())}))
    eq(as_it_was(a, m._update_tune, a, GOAL, lambda g: "same", 60), "same")
    # what's done with it in hand stays there
    eq(as_it_was(a, lambda: m._tune_get(a, GOAL)["check"]["after"].append(9)), None)
    eq(noted.plain(file()[str(a)])[HERE], says())


@test
def when_it_cant_be_written():
    """The disk says no, as it writes or as it puts it in place: it's raised as ever, and the file is the one there was, whole."""
    a = game()
    others(a)
    retune(a, lambda g: g.update({HERE: says()}))

    def no(*_x, **_k):
        raise OSError("made up: no room")
    for where, name in ((m, "_write_atomic"), (os, "replace")):
        real = getattr(where, name)
        setattr(where, name, no)
        try:
            def tried():
                try:
                    m._update_tune(a, GOAL, lambda g: g.update(floor=11) or "told", 60)
                except OSError as e:
                    return str(e)
            eq(as_it_was(a, tried), "made up: no room", name)
        finally:
            setattr(where, name, real)
    # nor can it be read: nothing's written over it
    real = m._to_change
    m._to_change = no
    try:
        eq(as_it_was(a, m._update_tune, a, GOAL, lambda g: g.update(floor=11) or "told", 60), None)
    finally:
        m._to_change = real
    was = rest(a, HERE)
    eq([m._update_tune(a, GOAL, lambda g: g.update(floor=11) or "told", 60), entries(a)[HERE]["floor"], rest(a, HERE)], ["told", 11, was], "and once it can, it is")


# ---------------------------------------------------------------- on the bench: with transition.py

class InTheFile(M.Through):
    """The way of writing that needs transition.py, and only here: the entry that's changed has its notes taken apart before main.py's own _update_tune, given to transition.py with what it did, and put together after. The others, it's main.py that
    writes them as they were."""

    def __enter__(self):
        super().__enter__()
        inner, me = m._update_tune, self

        def update(a, goal, fn, fps=None, ctx=None, **k):
            g = m.optimal.GOAL_OF_PRESET.get(goal, goal)
            way = m._tune_key(g, int(fps or m._game_fps(a, g)), ctx or m._tune_ctx(a, g))
            name, d = (str(a), who(a, way)["game"], way), m._load_tune()
            entry = d.get(str(a), {}).get(way)
            if entry is not None:
                d[str(a)][way], me.mine[name] = noted.apart(entry)
                m.TUNE_FILE.write_text(json.dumps(d))
            else:
                me.mine.pop(name, None)
            out = inner(a, goal, fn, fps, ctx, **k)
            d = m._load_tune()
            if way in d.get(str(a), {}):
                d[str(a)][way] = noted.together(d[str(a)][way], me.mine.get(name))
                m.TUNE_FILE.write_text(json.dumps(d))
            return out
        m._update_tune = update
        return self


@test
def with_transition_on_the_bench():
    """The entry that's changed takes its notes along: as much is known at each step as by who keeps them apart, it's learned the same, and the others' are as they were."""
    here = (CHARGER, TV, SMALL, FASTER, STOP, ELSEWHERE)  # (with none of these it starts from nothing, and not from an estimate, that nobody knows whose it is)
    for make, but in ((game, here), (pair, here), (game, ())):
        out = []
        for bench in (InTheFile, M.Through):
            a, B.CLOCK, steps = make(), itertools.count(1), []
            others(a, but)
            if bench is not InTheFile:
                without()
            was = rest(a, HERE)
            with bench() as o:
                for x in (*N.SEQ[:9], *N.SEQ[10:]):  # (its other entries would be of another version)
                    go_on(a, (x,))
                    e = entries(a).get(HERE) or {}
                    n = noted.apart(e)[1] if bench is InTheFile else M.notes(o, a)
                    steps.append([W.plain(noted.plain({"x": e})["x"], a), sorted(k for k, v in M.flat(origin.known({**e, "origin": n.get("origin")}, who(a, HERE))) if v), sorted(n)])
                    eq(rest(a, HERE), was)
            out.append(steps)
        eq(out[0], out[1], make.__name__)
        if but:
            assert any(len(k) > 2 for _, k, _ in out[0]) and {x for *_, n in out[0] for x in n} == {"origin", "support", "check", "unspent"}, "there was something known, in every place"


@test
def why_the_one_thats_changed_waits_for_it():
    """An offer taken back with the notes still in the entry, as main.py would do it by itself: the ones of what there was go over the ones of now, and what isn't of the offer is nobody's from then on. With transition.py taking them
    along each has its own. Nothing's learned otherwise, either way. Nobody keeps any yet, so today it's neither."""
    learned, out = (FAR, FAR, "optimize", (0.95, 97, 10.0), (0.95, 97, 10.0), "optimize", SPARE, SPARE, "optimize", SPARE, SPARE), []

    def looked(a, back):
        e, w = entries(a)[HERE], who(a, HERE)
        assert origin.known(e, w)["checked"] and e["unspent"]["was"]["origin"], e
        back()
        now = entries(a)[HERE]
        assert "unspent" not in now
        out.append([W.plain(noted.plain({"x": now})["x"], a), origin.known(now, w)["checked"], origin.known(now, w)["watts"]])
    a, B.CLOCK = game(), itertools.count(1)
    with InTheFile():
        go(a, *learned)
        looked(a, lambda: go(a, SHORT))
    b, B.CLOCK = game(), itertools.count(1)
    with M.Through() as o:
        go(b, *learned)
    retune(b, lambda g: g.update({HERE: noted.together(g[HERE], M.notes(o, b))}))
    looked(b, lambda: go(b, SHORT))
    eq([out[0][0], [x[1:] for x in out]], [out[1][0], [[True, True], [False, True]]])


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
