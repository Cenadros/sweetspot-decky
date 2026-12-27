"""A graphics step down is judged only if it was in the game's file (docs/design/b06/APPLIED.md). While the first one is being checked, the player's own value for that very setting keeps it from being written: today the sessions that follow are taken as played with it. As it is
today, and with what's proposed, that's only put in here, in memory: nothing of the plugin changes. Made-up games in a folder of the run's own.  Usage: python3 tests/test_step_applied.py"""
import contextlib
import inspect
import json
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_decision import pair  # noqa: E402
from test_origin_real import GOAL, HERE, S, SHORT, STEADY, eq, game, go  # noqa: E402
from test_session_ids import R  # noqa: E402
from test_support_real import Beside  # noqa: E402

TESTS = []

# What's proposed, in _learn_from. Worked out before the entry's turn, with the same profile the candidates come from: whether the step that's checked was in the game's file as this session was played
SETS = """        ck0 = gt.get("check")
        entries_, seconds = pr.get("files") or [], _second_places(pr.get("files"))
        theirs = {_gkey(f) for f in entries_ if f["key"] in mine}
        by_the_game = set((_get_last(appid) or {}).get("game_sets") or [])
        def places(keys):  # where each is written: its own entries, and the second place of a group
            own = {_gkey(f) for f in entries_ if f["key"] in keys}
            return own | {c for c, group in seconds.items() if _gkey(group) in own}
        now_, prints = await asyncio.to_thread(_gfx_now, appid, goal), [((rec.get(c) or {}).get("gfx") or {}).get("print") for c in ("ctx0", "ctx1")]
        same = now_["state"] == "confirmed" and bool(now_.get("at_goal")) and prints[0] == now_["print"] and prints[1] in (None, now_["print"])  # the file is what Optimize writes, and what it was played with
        again = (((await asyncio.to_thread(_load_profile, appid)) or {}).get("presets") or {}).get(goal) or {}
        same = same and {f["key"]: f.get("value") for f in again.get("files") or []} == written  # (the one read above wasn't of another moment)
        def held(keys):  # it isn't there whole, nor will it be: the player's, the game's, or what was played isn't what was learned (that only if it's known: another charger by now, or a profile that can't be read, say nothing)
            at, g = places(keys), gt.get("gfx") or {}
            return bool(mine & set(keys) or at & (theirs | by_the_game) or same and any(k in g and not (k in written and _same_value(written[k], g[k])) for k in keys))
        played_with = ("held" if held([ck0["key"], *(ck0.get("also") or [])]) else "yes" if same else "unknown") if ck0 else None
        rows = []
"""
JUDGED = """            if ck and played_with == "held":
                gt.pop("check")  # the step isn't there whole, nor will it be: it neither helped nor didn't
                _tell(said, dropped="held")
                ck = None
            if ck and played_with != "yes":
                return None  # this time it can't be told: it isn't counted
            if ck:  # the first graphics step down"""
CHANGES = (("        rows = []\n", SETS), ('            if r["key"] in mine or pr.get("captured_at"):', '            if r["key"] in mine or held([r["key"], *(r.get("also") or [])]) or pr.get("captured_at"):'), ("            if ck:  # the first graphics step down", JUDGED))


@contextlib.contextmanager
def proposed():
    real, out = m.Plugin._learn_from, {}
    src = inspect.getsource(real)
    for a, b in CHANGES:
        assert src.count(a) == 1, a
        src = src.replace(a, b)
    exec(compile(textwrap.dedent(src), "learn_from_proposed", "exec"), m.__dict__, out)
    m.Plugin._learn_from = out["_learn_from"]
    try:
        yield
    finally:
        m.Plugin._learn_from = real


def both():
    for today in (True, False):
        with contextlib.nullcontext() if today else proposed():
            yield today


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
    """DEVIATION. Shadows go from 3 to 2, and before it's applied the player sets them at 3: the file never has the 2. Two bad sessions, and today lowering the graphics "didn't help", with a note to the player and no other step down; two good ones, for whatever reason, and it
    "helps". PROPOSED: neither, and the player's own stays"""
    for kinds, today_says in (((SHORT, SHORT), {**NOTHING, "doesnt": True, "told": "cause_pending"}), ((STEADY, STEADY), {**NOTHING, "helps": True})):
        for today in both():
            a = game()
            go(a, SHORT, SHORT)
            eq([entries(a)[HERE]["gfx"], says(a)], [{S: "2"}, {**NOTHING, "looking": 0}])
            own(a, S, "3")
            go(a, "optimize", *kinds)
            eq(wrote(a), "3", "it was never written")
            x = says(a)
            if today:
                eq(x, today_says, kinds)
            else:
                eq([x["helps"], x["doesnt"], x["told"]], [False, False, None], kinds)
                eq((entries(a)[HERE].get("check") or {}).get("key") == S, False, "let go, and not waiting")
            eq([m._load_overrides(a), wrote(a)], [{GOAL: {S: "3"}}, "3"])


@test
def the_other_settings_go_on():
    """PROPOSED: with that check let go, two bad sessions lower the next setting that isn't the player's, and that one is checked, for it's played"""
    with proposed():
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
    for today in both():
        for other in (False, True):
            for kinds, what in (((SHORT, SHORT), "doesnt"), ((STEADY, STEADY), "helps")):
                a = game()
                go(a, SHORT, SHORT)
                if other:
                    own(a, R, "3")
                go(a, "optimize", kinds[0])
                eq([wrote(a), says(a)["looking"]], ["2", 1], (today, other))
                go(a, kinds[1])
                eq(says(a)[what], True, (today, other, what))


@test
def set_between_its_two_sessions():
    """One session with the step, and then the player puts theirs: the second wasn't played with it. Today it's judged by both; proposed, by none"""
    for today in both():
        a = game()
        go(a, SHORT, SHORT, "optimize", SHORT)
        eq([wrote(a), says(a)["looking"]], ["2", 1])
        own(a, S, "3")
        go(a, "optimize", SHORT)
        eq([wrote(a), says(a)["doesnt"], checking(a)], ["3", today, None])


@test
def the_same_value_of_the_players():
    """The player sets the very value of the step: it was in the file, and it's theirs. Today it's judged; proposed, it's let go all the same: nothing learned may move it back, and saying that it didn't help would undo what's the player's"""
    for today in both():
        a = game()
        go(a, SHORT, SHORT)
        own(a, S, "2")
        go(a, "optimize", SHORT, SHORT)
        eq([wrote(a), says(a)["doesnt"], entries(a)[HERE]["gfx"][S], checking(a) == S], ["2", today, "3" if today else "2", False])


@test
def nobody_can_tell_what_it_was_played_with():
    """The session's fingerprint isn't the file's now, as it was opened or as it was closed, or there's none: today it's counted; proposed, it isn't, and the check waits for one that can be told"""
    for today in both():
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
            eq(says(a)["looking"], 1 if today else 0, (today, ends, change))
            go(a, SHORT, SHORT)
            eq(says(a)["doesnt"], True, "and by the ones that can, it's judged")


@test
def theirs_on_the_one_that_goes_along():
    """Two settings that move together, and the player has their own on the second: the step is there by half. Today it's judged; proposed, it's let go, and neither is lowered again: it doesn't go down step by step with nobody looking"""
    for today in both():
        a = pair()
        go(a, SHORT, SHORT)
        eq([entries(a)[HERE]["check"][k] for k in ("key", "also")], [S, [R]])
        own(a, R, "3")
        go(a, "optimize", SHORT, SHORT)
        eq([wrote(a), wrote(a, R), says(a)["doesnt"]], ["2", "3", today])
        if not today:
            go(a, *["optimize", SHORT, SHORT] * 4)
            e = entries(a)[HERE]
            eq([e["gfx"], e.get("check"), says(a)["doesnt"], wrote(a, R)], [{S: "2", R: "2"}, None, False, "3"])


@test
def theirs_on_the_second_place():
    """The group is kept in a second place too, and the player set that one: the file says one thing in each, and nobody knows which one the game goes by. (Which is the second place of which is made up here)"""
    for today in both():
        a = game()
        go(a, SHORT, SHORT)
        own(a, R, "3")
        real = m._second_places
        m._second_places = lambda files: {m._gkey(f): next(x for x in files if x["key"] == S) for f in files or [] if f["key"] == R}
        try:
            go(a, "optimize", SHORT, SHORT)
        finally:
            m._second_places = real
        eq([wrote(a), wrote(a, R), says(a)["doesnt"], checking(a), entries(a)[HERE]["gfx"].get(S)], ["2", "3", today, None, "3" if today else "2"], "let go, and not lowered again")


@test
def one_the_game_writes_itself():
    """The game rewrites that very setting: its fingerprint leaves it out, and nobody can tell what it was played with. Today it's judged; proposed, it's let go and not lowered again, and the other one is. Another file's of the same name is another setting"""
    for today in both():
        for same in (True, False):
            a = game()
            go(a, SHORT, SHORT, "optimize")
            f = next(x for x in m._load_profile(a)["presets"][GOAL]["files"] if x["key"] == S)
            m._set_last(a, game_sets=[m._gkey(f if same else {**f, "file": "{user}/Docs/other.ini"})])
            go(a, SHORT, SHORT)
            eq(says(a)["doesnt"], today or not same, (today, same))
            if same and not today:
                e = entries(a)[HERE]
                eq([e["gfx"], e["check"]["key"]], [{S: "2", R: "2"}, R])


@test
def what_isnt_what_optimize_writes():
    """What was learned doesn't get to what Optimize writes, whatever the reason (a step that would turn frame generation on goes back whole): today it's judged; proposed, it's let go, nor does it wait for good. Said another way (2 and "2") it's the same value"""
    real = m._load_profile
    for today in both():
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
            eq([wrote(a), says(a)["doesnt"], checking(a)], [str(value), today or there, None if today or there else R], (today, value, "let go, and the next one is checked"))


@test
def what_only_happens_at_the_close():
    """The step was played, and as the session is learned from something passing changes what Optimize would write: the charger is in by then, and there it was learned otherwise; or the profile can't be read that time. PROPOSED: the check isn't lost, that session isn't
    counted, and the next ones judge it"""
    for passing in ("charger", "profile", "one reading"):
        a = game()
        go(a, SHORT, SHORT, "optimize")
        d = json.loads(m.TUNE_FILE.read_text())
        d[str(a)][HERE.replace("|bat", "|ac")] = {**d[str(a)][HERE], "gfx": {S: "3"}, "check": None}
        m.TUNE_FILE.write_text(json.dumps(d))
        with proposed():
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
    """Two that go together, and the second is the player's since before: at 1, where the step doesn't put it, and at 2, that's just what the step gives. In both only the first one moves. Today both are judged, and undoing it puts in the entry a 3 for the second, that it never had. PROPOSED: that group
    isn't lowered at all"""
    for value in ("1", "2"):
        for today in both():
            a = pair()
            own(a, R, value)
            go(a, "optimize")
            before = told(a, SHORT, SHORT)
            go(a, "optimize")
            after = told(a, SHORT, SHORT)
            eq(before, [{S: "3", R: value}] * 2)
            eq(moved(before, after), {S: ("3", "2")} if today else {}, "never the whole group")
            eq([says(a)["doesnt"], entries(a)[HERE].get("gfx"), wrote(a, R)], [today, {S: "3", R: "3"} if today else None, value], (today, value))


@test
def there_already_with_nothing_of_the_players():
    """DIVERGENCE, WITH THE PROPOSAL TOO: two that go together, and what Optimize writes had the second at 2 already, or lower. The step writes 2 in both and all is as it says: only one moved; or the second went UP, in a step to lower. It's judged as the step, and undoing it raises the second to a 3 that
    wasn't there"""
    for value in ("2", "1"):
        for today in both():
            a = pair(((S, "3"), (R, value)))
            go(a, "optimize")
            before = told(a, SHORT, SHORT)
            go(a, "optimize")
            after = told(a, SHORT, SHORT)
            eq([before[0], moved(before, after)], [{S: "3", R: value}, {S: ("3", "2"), **({R: ("1", "2")} if value == "1" else {})}])
            eq([says(a)["doesnt"], entries(a)[HERE]["gfx"]], [True, {S: "3", R: "3"}], (value, today))


@test
def what_support_says_of_them():
    """support.py, that nothing of the plugin calls yet, next to today's decision. It does tell another setting that changed ("together"), whenever it was. It doesn't tell a group that moved by half: it asks where each one ended, and that the first one moved"""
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
    """DIVERGENCE, WITH THE PROPOSAL TOO: the step is there whole, and the player changes another setting before its first session, or between the two, or only for the first. What's compared isn't the step alone, and it's concluded all the same, that it helps or that it doesn't. (support.py does tell it: "together")"""
    for today in both():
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
                eq([moved(before, after), says(a)[what]], [want, True], (today, when, what))


@test
def both_all_the_players():
    """What comes when there's no graphics left to lower, for they're all the player's: the same with a group left out by the proposal as with each one theirs today"""
    seen = []
    for theirs in ({S: "2", R: "2"}, {R: "2"}, {R: "1"}):
        with contextlib.nullcontext() if S in theirs else proposed():
            a = pair()
            for k, v in theirs.items():
                own(a, k, v)
            go(a, "optimize", SHORT, SHORT)
            e = entries(a)[HERE]
            seen.append({k: e.get(k) for k in ("watts", "gfx", "note", "check", "dir")})
    eq(seen, [{"watts": 17, "gfx": None, "note": None, "check": None, "dir": "up"}] * 3, "more power is proposed, as with nothing to lower")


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
