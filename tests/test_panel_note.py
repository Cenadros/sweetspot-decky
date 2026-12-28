"""What the panel is told of a game that was updated (main.py, _without_old_notes): a note of another version isn't given as this one's, from the first get_game and with nothing played. Only what's shown: nothing is written, and nothing that's learned, recommended or applied changes.
Made-up games in a folder of the run's own.  Usage: python3 tests/test_panel_note.py"""
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_origin_real import GOAL, HERE, SHORT, SPARE, STEADY, eq, game, go  # noqa: E402

TESTS = []
MADE = (SHORT, SHORT, "optimize", SHORT, SHORT)  # lowering the graphics is looked at, and it doesn't help: a note, and the way back on offer
FIX = m._without_old_notes


def test(f):
    TESTS.append(f)
    return f


def build(a, n):
    """Steam puts another version of the game, or puts one back"""
    f = m.STEAM / f"steamapps/appmanifest_{a}.acf"
    f.write_text("" if n is None else f'"AppState"\n{{\n\t"appid"\t"{a}"\n\t"buildid"\t"{n}"\n}}\n')


def shown(a) -> dict:
    return B.run(m.Plugin().get_game(a))["tune"]


def note(a):
    return shown(a)[GOAL].get("note")


def put(a, **k):
    """In what's kept, by hand: a note of a kind that takes long to get to"""
    d = json.loads(m.TUNE_FILE.read_text())
    e = d.setdefault(str(a), {}).setdefault(HERE, {})
    e.update(k)
    for x in [x for x, v in e.items() if v is None]:
        del e[x]
    m.TUNE_FILE.write_text(json.dumps(d))


@contextlib.contextmanager
def without_it():
    """As it was before"""
    was, m._without_old_notes = m._without_old_notes, lambda a, tunes: tunes
    try:
        yield
    finally:
        m._without_old_notes = was


def everything() -> dict:
    """Each file there is in the run's own folder, as it is"""
    return {str(f): (f.read_bytes(), f.stat().st_mtime_ns) for f in sorted(B.OWN.rglob("*")) if f.is_file()}


@test
def from_the_first_look():
    """In 1 it's told; updated and with nothing played, it isn't; put back with nothing played in 2, it is again, just the same"""
    a = game()
    go(a, *MADE)
    was, offer = note(a), {k: v for k, v in shown(a)[GOAL].items() if k != "note"}
    eq([was["kind"], was["via"], "base" in was, offer["dir"]], ["cause_pending", "check", True, "undo"])
    build(a, 2)
    with without_it():
        eq(note(a), was, "before, it was given as this one's")
    eq(shown(a)[GOAL], offer, "the way back is on offer as it was, with no note: its card has its own words for that (src/improve.ts)")
    build(a, 1)
    eq(note(a), was, "the same version: it's its own")


@test
def nor_once_its_played():
    """A bad session in 2 puts the entry at 2 and takes the note of 1 out (docs/design/b06/BUILDS.md). One an earlier version of the plugin left with it still there: it doesn't come back. Nor in 1 again, where nobody can tell any more"""
    a = game()
    go(a, *MADE)
    was = entries(a)[HERE]["note"]
    build(a, 2)
    go(a, "optimize", SHORT)
    eq([entries(a)[HERE]["build"], entries(a)[HERE].get("note"), note(a)], ["2", None, None], "it's forgotten")
    put(a, note=was)
    eq([entries(a)[HERE]["build"], bool(entries(a)[HERE].get("note"))], ["2", True], "as an earlier version left it")
    eq(note(a), None)
    with without_it():
        eq(note(a)["via"], "check")
    build(a, 1)
    eq(note(a), None)
    go(a, SHORT)
    eq([entries(a)[HERE]["build"], note(a)], ["1", None])


@test
def one_made_in_the_new_one_is_told():
    """What's seen in 2 is of 2"""
    a = game()
    go(a, *MADE)
    build(a, 2)
    go(a, "optimize", *MADE)
    eq([entries(a)[HERE]["build"], note(a)], ["2", entries(a)[HERE]["note"]])
    assert note(a)["via"] == "check" and entries(a)[HERE]["cpu_limited"]
    build(a, 1)
    eq(note(a), None)


@test
def the_other_kinds():
    """"Can't reach it", and a cause nobody looked at, go the same way till something is played in 2. THE LIMIT: in what an earlier version of the plugin left after that, nothing kept says of which version they were, and they're told as they are"""
    for n in ({"kind": "cant_reach", "avg": 41, "target": 60, "fps": 45}, {"kind": "cause_pending", "avg": 41, "target": 60}):
        a = game()
        go(a, STEADY)
        put(a, note=n)
        eq(note(a), n)
        build(a, 2)
        eq(note(a), None, n["kind"])
        build(a, 1)
        eq(note(a), n)
        build(a, 2)
        put(a, build="2")
        eq(note(a), n, "THE LIMIT")


@test
def when_a_version_isnt_known():
    """Steam's isn't known now, or the entry doesn't say its own: nobody knows that it changed, and it's told as before"""
    a = game()
    go(a, *MADE)
    was = note(a)
    build(a, None)
    eq(note(a), was, "there's no build in the manifest")
    build(a, 2)
    put(a, build=None)
    eq(note(a), was, "from before it was kept")


@test
def a_shortcut_goes_by_its_program():
    """There's no build there: the program as it is"""
    a, real, one = m.STEAM_SHORTCUT_MIN + 5, m._version_now, {GOAL: {"note": {"kind": "cant_reach"}, "build": "aa", "watts": 13}}
    try:
        for now, there in (("aa", True), ("bb", False), (None, True)):
            m._version_now = lambda x: now  # noqa: B023
            eq("note" in FIX(a, one)[GOAL], there, now)
    finally:
        m._version_now = real


@test
def nothing_else_changes():
    """With a look at every step, or with none, and as it was before: the same in what's kept, recommended and written. And a look writes nothing"""
    lives = []
    for looks, fixed in ((True, True), (False, True), (True, False)):
        with contextlib.nullcontext() if fixed else without_it():
            a, out = game(), []
            for x in (*MADE, 2, "optimize", SHORT, SHORT, 1, SHORT, "optimize", SPARE, SPARE, 2, STEADY, STEADY):
                build(a, x) if isinstance(x, int) else go(a, x)
                if looks:
                    shown(a)  # (what a first look notes of its own is noted by now)
                    was = everything()
                    told = shown(a)
                    eq([k for k, v in everything().items() if was.get(k) != v] + [k for k in was if not Path(k).exists()], [], "a look writes nothing")
                    with without_it():
                        eq({g: {k: v for k, v in t.items() if k != "note"} for g, t in shown(a).items()}, {g: {k: v for k, v in t.items() if k != "note"} for g, t in told.items()})
                g = m._tune_get(a, GOAL)
                pr = m._load_profile(a)["presets"][GOAL]
                out.append([{k: v for k, v in entries(a)[HERE].items() if k != "at"} if entries(a) else None, g.get("watts"), g.get("gfx"), {f["key"]: f["value"] for f in pr["files"]}, pr["tdp_w"], B.file_of(a).read_text(),
                            m._load_overrides(a), (m._get_last(a) or {}).get("steam")])
        lives.append(json.loads(json.dumps(out).replace(str(a), "GAME")))
    eq(lives[0], lives[1])
    eq(lives[0], lives[2])


@test
def what_it_costs():
    """With no note, nothing; with one in each priority, one look at the version; and none if the mark already says it"""
    real, asked = m._version_now, []
    m._version_now = lambda a: asked.append(a) or real(a)
    try:
        a = game()
        go(a, STEADY)
        plain = {g: {"build": "1", "votes": []} for g in m.optimal.GOALS}
        full = {g: {**x, "note": {"kind": "cant_reach"}} for g, x in plain.items()}
        marked = {g: {**x, "note": {"kind": "cause_pending", "via": "check"}} for g, x in plain.items()}
        for given, looks, left in ((plain, 0, 0), (full, 1, 3), (marked, 0, 0)):
            asked.clear()
            was = json.dumps(given)
            got = FIX(a, given)
            eq([len(asked), sum("note" in x for x in got.values()), json.dumps(given)], [looks, left, was], "and what it's given isn't touched")
    finally:
        m._version_now = real


def main():
    only, bad = sys.argv[1:], 0
    todo = [f for f in TESTS if not only or f.__name__ in only]
    for f in todo:
        try:
            f()
            print(f"ok    {f.__name__}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                at += [tb.tb_lineno] if tb.tb_frame.f_code.co_filename == __file__ else []
                tb = tb.tb_next
            print(f"FAIL  {f.__name__} {at} {type(e).__name__} {e}")
    print(f"{len(todo) - bad}/{len(todo)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
