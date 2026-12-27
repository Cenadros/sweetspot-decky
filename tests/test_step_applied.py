"""A graphics step down is judged only if it was in the game's file (docs/design/b06/APPLIED.md, GROUPS.md). While the first one is being checked, the player's own value for that very setting keeps it from being written: the sessions that follow were taken as played with it.
Each case as it was, for the fault to be seen, and as the plugin is. Made-up games in a folder of the run's own.  Usage: python3 tests/test_step_applied.py"""
import contextlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_decision import pair  # noqa: E402
from test_group_step import before  # noqa: E402
from test_origin_real import GOAL, HERE, S, SHORT, STEADY, eq, game, go  # noqa: E402
from test_session_ids import R  # noqa: E402
from test_support_real import Beside  # noqa: E402

TESTS = []

def both():
    """As it was (the fault, a negative control: before(), in memory), and as the plugin is"""
    for was in (True, False):
        with before() if was else contextlib.nullcontext():
            yield was


def test(f):
    TESTS.append(f)
    return f


def wrote(a, k=S) -> str:
    return re.search(re.escape(k.rpartition("/")[2]) + r"\s*=\s*(\S+)", B.file_of(a).read_text()).group(1)


def own(a, k, v):
    B.run(m.Plugin().set_override(a, GOAL, k, v))


def says(a) -> dict:
    """What's concluded of lowering the graphics: that it helps, that it doesn't, what the player is told, and whether it's still being looked at"""
    e = entries(a)[HERE]
    return {"helps": bool(e.get("checked")), "doesnt": bool(e.get("cpu_limited")), "told": (m._tune_get(a, GOAL).get("note") or {}).get("kind"), "looking": len(e["check"]["after"]) if e.get("check") else None}


def checking(a):
    return (entries(a)[HERE].get("check") or {}).get("key")


NOTHING = {"helps": False, "doesnt": False, "told": None, "looking": None}


@test
def a_step_the_players_own_kept_out():
    """Shadows go from 3 to 2, and before it's applied the player sets them at 3: the file never has the 2. Two bad sessions, and lowering the graphics "didn't help", with a note to the player and no other step down; two good ones, for whatever reason, and it
    "helps". NOW: neither, and the player's own stays"""
    for kinds, was_says in (((SHORT, SHORT), {**NOTHING, "doesnt": True, "told": "cause_pending"}), ((STEADY, STEADY), {**NOTHING, "helps": True})):
        for was in both():
            a = game()
            go(a, SHORT, SHORT)
            eq([entries(a)[HERE]["gfx"], says(a)], [{S: "2"}, {**NOTHING, "looking": 0}])
            own(a, S, "3")
            go(a, "optimize", *kinds)
            eq(wrote(a), "3", "it was never written")
            x = says(a)
            if was:
                eq(x, was_says, kinds)
            else:
                eq([x["helps"], x["doesnt"], x["told"]], [False, False, None], kinds)
                eq((entries(a)[HERE].get("check") or {}).get("key") == S, False, "let go, and not waiting")
            eq([m._load_overrides(a), wrote(a)], [{GOAL: {S: "3"}}, "3"])


@test
def the_other_settings_go_on():
    """With that check let go, two bad sessions lower the next setting that isn't the player's, and that one is checked, for it's played"""
    with contextlib.nullcontext():
        a = game()
        go(a, SHORT, SHORT)
        own(a, S, "3")
        go(a, "optimize", SHORT, SHORT)
        e = entries(a)[HERE]
        eq([e["check"]["key"], e["gfx"][R], says(a)["looking"]], [R, "2", 0])
        go(a, "optimize", SHORT, SHORT)
        eq([wrote(a, R), says(a)["doesnt"]], ["2", True], "this one was, and it didn't help")


@test
def a_step_that_was_played():
    """CONTROL: with nothing of the player's, or theirs on another setting, both judge it the same: that it doesn't help, and that it does"""
    for was in both():
        for other in (False, True):
            for kinds, what in (((SHORT, SHORT), "doesnt"), ((STEADY, STEADY), "helps")):
                a = game()
                go(a, SHORT, SHORT)
                if other:
                    own(a, R, "3")
                go(a, "optimize", kinds[0])
                eq([wrote(a), says(a)["looking"]], ["2", 1], (was, other))
                go(a, kinds[1])
                eq(says(a)[what], True, (was, other, what))


@test
def set_between_its_two_sessions():
    """One session with the step, and then the player puts theirs: the second wasn't played with it. It was judged by both; now, by none"""
    for was in both():
        a = game()
        go(a, SHORT, SHORT, "optimize", SHORT)
        eq([wrote(a), says(a)["looking"]], ["2", 1])
        own(a, S, "3")
        go(a, "optimize", SHORT)
        eq([wrote(a), says(a)["doesnt"], checking(a)], ["3", was, None])


@test
def the_same_value_of_the_players():
    """The player sets the very value of the step: it was in the file, and it's theirs. It was judged; now it's let go all the same: nothing learned may move it back, and saying that it didn't help would undo what's the player's"""
    for was in both():
        a = game()
        go(a, SHORT, SHORT)
        own(a, S, "2")
        go(a, "optimize", SHORT, SHORT)
        eq([wrote(a), says(a)["doesnt"], entries(a)[HERE]["gfx"][S], checking(a) == S], ["2", was, "3" if was else "2", False])


@test
def nobody_can_tell_what_it_was_played_with():
    """The session's fingerprint isn't the file's now, as it was opened or as it was closed, or there's none: it was counted; now it isn't, and the check waits for one that can be told"""
    for was in both():
        for ends, change in ((("ctx0",), "another"), (("ctx1",), "another"), (("ctx0",), None), (("ctx0", "ctx1"), "another")):
            a = game()
            go(a, SHORT, SHORT, "optimize")
            real = m.Plugin._learn_from

            async def learns(p, x, rec, *y, **k):
                rec = json.loads(json.dumps(rec))
                for c in ends:  # noqa: B023
                    rec[c] = {**(rec.get(c) or rec["ctx0"]), "gfx": {**rec["ctx0"]["gfx"], "print": change}}  # noqa: B023
                return await real(p, x, rec, *y, **k)  # noqa: B023
            m.Plugin._learn_from = learns
            try:
                go(a, SHORT)
            finally:
                m.Plugin._learn_from = real
            eq(says(a)["looking"], 1 if was else 0, (was, ends, change))
            go(a, SHORT, SHORT)
            eq(says(a)["doesnt"], True, "and by the ones that can, it's judged")


@test
def theirs_on_the_one_that_goes_along():
    """Two settings that move together, and the player has their own on the second: the step is there by half. It was judged; now it's let go, and neither is lowered again: it doesn't go down step by step with nobody looking"""
    for was in both():
        a = pair()
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["check"][k] for k in ("key", "also")], [S, [R]])
        own(a, R, "3")
        go(a, "optimize", SHORT, SHORT)
        eq([wrote(a), wrote(a, R), says(a)["doesnt"]], ["2", "3", was])
        if not was:
            go(a, *["optimize", SHORT, SHORT] * 4)
            e = entries(a)[HERE]
            eq([e["gfx"], e.get("check"), says(a)["doesnt"], wrote(a, R)], [{S: "2", R: "2"}, None, False, "3"])


@test
def theirs_on_the_second_place():
    """The group is kept in a second place too, and the player set that one: the file says one thing in each, and nobody knows which one the game goes by. (Which is the second place of which is made up here)"""
    for was in both():
        a = game()
        go(a, SHORT, SHORT)
        own(a, R, "3")
        real = m._second_places
        m._second_places = lambda files: {m._gkey(f): next(x for x in files if x["key"] == S) for f in files or [] if f["key"] == R}
        try:
            go(a, "optimize", SHORT, SHORT)
        finally:
            m._second_places = real
        eq([wrote(a), wrote(a, R), says(a)["doesnt"], checking(a), entries(a)[HERE]["gfx"].get(S)], ["2", "3", was, None, "3" if was else "2"], "let go, and not lowered again")


@test
def one_the_game_writes_itself():
    """THE LIMIT, as it was and as it is: the game rewrites that very setting, by itself in its menu. Its fingerprint leaves it out, and nobody can tell what it was played with: it's judged all the same. (One of some that go together isn't: test_group_step.py)"""
    for was in both():
        for same in (True, False):
            a = game()
            go(a, SHORT, SHORT, "optimize")
            f = next(x for x in m._load_profile(a)["presets"][GOAL]["files"] if x["key"] == S)
            m._set_last(a, game_sets=[m._gkey(f if same else {**f, "file": "{user}/Docs/other.ini"})])
            go(a, SHORT, SHORT)
            eq(says(a)["doesnt"], True, (was, same))


@test
def what_isnt_what_optimize_writes():
    """What was learned doesn't get to what Optimize writes, whatever the reason (a step that would turn frame generation on goes back whole): it was judged; now it's let go, nor does it wait for good. Said another way (2 and "2") it's the same value"""
    real = m._load_profile
    for was in both():
        for value, there in (("3", False), (2, True)):
            a = game()
            go(a, SHORT, SHORT)

            def loads(x, *y, **k):
                d = real(x, *y, **k)
                for f in ((d or {}).get("presets") or {}).get(GOAL, {}).get("files") or []:
                    if x == a and f["key"] == S and m._same_value(f["value"], "2"):  # noqa: B023
                        f["value"] = value  # noqa: B023
                return d
            m._load_profile = loads
            try:
                go(a, "optimize", SHORT, SHORT)
            finally:
                m._load_profile = real
            eq([wrote(a), says(a)["doesnt"], checking(a)], [str(value), was or there, None if was or there else R], (was, value, "let go, and the next one is checked"))


@test
def what_only_happens_at_the_close():
    """The step was played, and as the session is learned from something passing changes what Optimize would write: the charger is in by then, and there it was learned otherwise; or the profile can't be read that time. The check isn't lost, that session isn't
    counted, and the next ones judge it"""
    for passing in ("charger", "profile", "one reading"):
        a = game()
        go(a, SHORT, SHORT, "optimize")
        d = json.loads(m.TUNE_FILE.read_text())
        d[str(a)][HERE.replace("|bat", "|ac")] = {**d[str(a)][HERE], "gfx": {S: "3"}, "check": None}
        m.TUNE_FILE.write_text(json.dumps(d))
        with contextlib.nullcontext():
            real, load, seen, once = m.Plugin._learn_from, m._load_profile, [], []

            async def learns(p, x, rec, *y, **k):
                with W.at(plugged=passing == "charger"):  # noqa: B023
                    if passing == "profile":  # noqa: B023
                        m._load_profile = lambda *z, **q: None
                    if passing == "one reading":  # noqa: B023  (only the one learning takes what's written from)
                        m._load_profile = lambda *z, **q: None if sys._getframe(1).f_code.co_name == "run" and not once.append(1) and len(once) == 1 else load(*z, **q)  # noqa: B023
                    pr = ((m._load_profile(x) or {}).get("presets") or {}).get(GOAL) or {}
                    seen.append({f["key"]: str(f.get("value")) for f in pr.get("files") or []}.get(S))  # noqa: B023
                    try:
                        return await real(p, x, rec, *y, **k)  # noqa: B023
                    finally:
                        m._load_profile = load  # noqa: B023
            m.Plugin._learn_from = learns
            try:
                go(a, SHORT)
            finally:
                m.Plugin._learn_from = real
            eq([seen, wrote(a), checking(a), says(a)["looking"], bool(once)], [[{"charger": "3", "one reading": "2"}.get(passing)], "2", S, 0, passing == "one reading"], passing)
            go(a, SHORT, SHORT)
            eq(says(a)["doesnt"], True, passing)


def told(a, *kinds) -> list:
    """What the game's file had as each session was played, whatever is said of it"""
    out = []
    for x in kinds:
        go(a, x)
        if x != "optimize":
            out.append({k: wrote(a, k) for k in (S, R)})
    return out


def moved(before, after) -> dict:
    """{setting: from what to what}, of the ones that weren't the same in the sessions it's asked from and in the ones it's judged by. The last value alone doesn't say it"""
    one = [{k: {x[k] for x in side} for k in (S, R)} for side in (before, after)]
    return {k: tuple("/".join(sorted(x[k])) for x in one) for k in (S, R) if one[0][k] != one[1][k] or len(one[1][k]) > 1}


@test
def theirs_since_before_the_step():
    """Two that go together, and the second is the player's since before: at 1, where the step doesn't put it, and at 2, that's just what the step gives. In both only the first one moved, both were judged, and undoing it put in the entry a 3 for the second, that it never had. NOW: they aren't lowered at all"""
    for value in ("1", "2"):
        for was in both():
            a = pair()
            own(a, R, value)
            go(a, "optimize")
            before = told(a, SHORT, SHORT)
            go(a, "optimize")
            after = told(a, SHORT, SHORT)
            eq(before, [{S: "3", R: value}] * 2)
            eq(moved(before, after), {S: ("3", "2")} if was else {}, "never the whole group")
            eq([says(a)["doesnt"], entries(a)[HERE].get("gfx"), wrote(a, R)], [was, {S: "3", R: "3"} if was else None, value], (was, value))


@test
def there_already_with_nothing_of_the_players():
    """Two that go together, and what Optimize writes had the second at 2 already, or lower. The step wrote 2 in both and all was as it says: only one moved; or the second went UP, in a step to lower. It was judged as the step, and undoing it raised the second to a 3 that wasn't there. NOW: they aren't moved"""
    for value in ("2", "1"):
        for was in both():
            a = pair(((S, "3"), (R, value)))
            go(a, "optimize")
            before_ = told(a, SHORT, SHORT)
            go(a, "optimize")
            after = told(a, SHORT, SHORT)
            eq([before_[0], moved(before_, after)], [{S: "3", R: value}, {S: ("3", "2"), **({R: ("1", "2")} if value == "1" else {})} if was else {}])
            eq([says(a)["doesnt"], entries(a)[HERE].get("gfx")], [was, {S: "3", R: "3"} if was else None], (value, was))


@test
def what_support_says_of_them():
    """support.py, that nothing of the plugin calls yet, next to what was decided (as it was: now those aren't). It does tell another setting that changed ("together"), whenever it was. It doesn't tell a group that moved by half: it asks where each one ended, and that the first one moved"""
    with before():
        for values, own_r, credited in ((((S, "3"), (R, "2")), None, True), (((S, "3"), (R, "1")), None, True), (((S, "3"), (R, "3")), "2", True), (((S, "3"), (R, "3")), "1", False)):
            a = pair(values)
            if own_r:
                own(a, R, own_r)
            go(a, "optimize")
            with Beside() as o:
                go(a, SHORT, SHORT, "optimize", SHORT, SHORT)
                eq([Beside.seen[-1]["kind"], o.last["credited"]], ["undo", credited], (values, own_r))
        for kind, says_ in ((SHORT, "undo"), (STEADY, "checked")):
            for there in (["1", "1"], ["3", "1"], ["1", "3"], ["3", "3"]):
                a = game()
                with Beside() as o:
                    go(a, SHORT, SHORT, "optimize")
                    for value in there:
                        if value != wrote(a, R):
                            own(a, R, value)
                            go(a, "optimize")
                        go(a, kind)
                    eq([Beside.seen[-1]["kind"], o.last["together"], o.last["credited"]], [says_, there == ["3", "3"], there == ["3", "3"]], there)


@test
def another_setting_changed_meanwhile():
    """The step is there whole, and the player changes another setting before its first session, or between the two, or only for the first. What's compared isn't the step alone, and it was concluded all the same, that it helps or that it doesn't. NOW: only with nothing else changed"""
    for was in both():
        for kind, what in ((SHORT, "doesnt"), (STEADY, "helps")):
            for when, there in {"before": ["1", "1"], "between": ["3", "1"], "only the first": ["1", "3"], "never": ["3", "3"]}.items():
                a = game()
                before = told(a, SHORT, SHORT)
                go(a, "optimize")
                after = []
                for value in there:
                    if value != wrote(a, R):
                        own(a, R, value)
                        go(a, "optimize")
                    after += told(a, kind)
                want = {S: ("3", "2"), **({} if when == "never" else {R: ("3", "/".join(sorted(set(there))))})}
                eq([x[R] for x in after], there)
                eq([moved(before, after), says(a)[what]], [want, was or when == "never"], (was, when, what))


@test
def what_comes_with_nothing_left_to_lower():
    """All of them the player's: more power, as it's always been. Only one is: it was the same, and now it isn't asked for because some were left out"""
    for was in both():
        for theirs in ({S: "2", R: "2"}, {R: "2"}, {R: "1"}):
            a = pair()
            for k, v in theirs.items():
                own(a, k, v)
            go(a, "optimize", SHORT, SHORT)
            e = entries(a)[HERE]
            want = {"watts": 17, "gfx": None} if S in theirs else {"watts": None, "gfx": {S: "2", R: "2"} if was else None}
            eq({k: e.get(k) for k in ("watts", "gfx")}, want, (was, theirs))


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
