"""What's learned, as it leaves the plugin (advisor/outward.py, docs/design/b06/EXITS.md). Entries with made-up marks in every place where whose each thing is may be kept, on made-up games: no
answer of the backend's, no event and no line of the log has any, and what's kept, learned and written is the same.  Usage: python3 tests/test_outward.py"""
import ast
import asyncio
import copy
import functools
import inspect
import json
import re
import sys
import traceback
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench as W  # noqa: E402
from test_origin_real import FAR, HERE, POWER, SHORT, SPARE, STEADY, T as TEXTURE, entries, game, go, optimize, pair, retune  # noqa: E402, F401
from watch_bench import GOAL, R, S, m, plain  # noqa: E402

from advisor import origin, outward  # noqa: E402

ROOT, TESTS = Path(__file__).resolve().parent.parent, []
MARK = "MARCA"
PLACE = ["rog_ally_x", "own", [1920, 1080]]


def test(f):
    TESTS.append(f)
    return f


def by_itself(f):
    """The way out, with what's read of tune.json as it's kept: main.py already reads it without any (noted.plain, test_tune_plain.py), and nothing would get here."""
    @functools.wraps(f)
    def g():
        real, m.noted = m.noted, types.SimpleNamespace(plain=lambda x: x)
        try:
            f()
        finally:
            m.noted = real
    return g


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def note(n=[0]) -> dict:  # noqa: B006
    n[0] += 1
    return {"sid": f"{MARK}-name-{n[0]}", "of": f"{MARK}-seal-{n[0]}"}


def whose() -> dict:
    """All there may be of it, by one place."""
    return {"origin": {"watts": note(), "gfx": {S: note(), "origin": note()}, "lowered": [note(), None]}, "support": {"votes": [note(), None], "step": [note()], "after": [note()]}}


def marked(e: dict) -> dict:
    """An entry with it in every place it goes."""
    e = {**saved(e), **whose()}
    if isinstance(e.get("check"), dict):
        e["check"].update(whose(), fresh={S: note(), "fresh": note()})
    if isinstance(e.get("unspent"), dict):
        e["unspent"].update(whose())
        if isinstance(e["unspent"].get("was"), dict):
            e["unspent"]["was"].update(whose())
    return e


def mark_all(a):
    retune(a, lambda g: [g.update({k: marked(v)}) for k, v in list(g.items()) if isinstance(v, dict)])


FULL = {"watts": 15, "lowered": [17], "raised": [S], "no_raise": [R], "floor": 9, "spent": "watts", "gfx": {S: "2"}, "mirrors": {S: [R]}, "dir": "down", "new": ["watts"], "votes": [{"kind": "ok", "fps": 60, "as": ["1"]}],
        "note": {"kind": "cause_pending", "avg": 48}, "settled": True, "settled_as": ["1", 60], "cpu_limited": {"label": "x", "base": 48}, "place": PLACE, "build": "1", "at": 5,
        "check": {"key": S, "also": [R], "before": "3", "base": 48.0, "target": 60, "limit": 15, "after": [48], "label": "x"}, "unspent": {"as": ["1", "equilibrado", 60], "was": {"watts": 17, "gfx": {S: "3"}, "lowered": []}}}


# ---------------------------------------------------------------- by itself

@test
def all_of_it_goes_and_nothing_else():
    e = marked(FULL)
    was = copy.deepcopy(e)
    out = outward.tune(e)
    eq([out, list(out), e], [FULL, list(FULL), was], "the rest is as it was, in its order, and what's given isn't touched")
    out["check"]["after"].append(1)
    out["unspent"]["was"]["gfx"][S] = "9"
    eq(e, was, "it's another one")
    for k in FULL:
        one = {x: v for x, v in FULL.items() if x != k}
        eq(outward.tune(one), one, k)


@test
def settings_called_the_same():
    """A game's own: by where they are, they aren't it."""
    e = {**saved(FULL), "gfx": {"origin": "1", "support": "2", "fresh": "3"}, "mirrors": {"origin": ["support"], "support": ["origin"], "fresh": ["origin"]}, "raised": ["origin", "support", "fresh"], "no_raise": ["support", "fresh"], "new": ["origin", "fresh"]}
    e["check"] = {**e["check"], "key": "origin", "also": ["support", "fresh"], "label": "support"}
    e["unspent"]["was"] = {"gfx": {"origin": "0", "support": "1", "fresh": "2"}, "raised": ["origin", "fresh"]}
    e["note"] = {"kind": "x", "label": "origin", "origin": "kept", "support": 1, "fresh": "kept"}
    given = marked(e)
    was = copy.deepcopy(given)
    eq([outward.tune(e), outward.tune(given), given], [e, e, was])
    for key in ("origin", "support", "fresh"):  # each of them the one it's about
        one = {**e, "check": {**e["check"], "key": key, "also": [], "label": key, "before": key}}
        eq(outward.tune(marked(one)), one, key)


@test
def fresh_is_only_a_checks():
    """In a step being checked it's the plugin's own. Anywhere else nobody writes it, and it isn't taken for that."""
    e = {**saved(FULL), "fresh": 1}
    e["unspent"].update(fresh=2)
    e["unspent"]["was"].update(fresh=3)
    given = saved(e)
    for x in ({S: note()}, {}, None, [note()], "x", 3):
        given["check"]["fresh"] = x
        was = copy.deepcopy(given)
        eq([outward.tune(given), given], [e, was], repr(x))
    # it isn't a thing that a check has said until now: with it there, nothing of a check's own goes
    tree = ast.parse((ROOT / "main.py").read_text())
    said = [{k.value for k in x.value.keys if isinstance(k, ast.Constant)} for x in ast.walk(tree) if isinstance(x, ast.Assign) and isinstance(x.value, ast.Dict) and any(isinstance(y, ast.Subscript) and ast.unparse(y) == "gt['check']" for y in x.targets)]
    eq([len(said), {"key", "also", "before", "after"} <= said[0], said[0] & {*outward.INTERNAL, *outward.OF_A_CHECK}], [1, True, set()])
    later = {ast.literal_eval(y.slice) for x in ast.walk(tree) if isinstance(x, (ast.Assign, ast.AugAssign)) for y in (x.targets if isinstance(x, ast.Assign) else [x.target])
             if isinstance(y, ast.Subscript) and ast.unparse(y.value) in ("ck", "gt['check']") and isinstance(y.slice, ast.Constant)}
    eq(later, {"after"}, "nor is anything else put in it later")


@test
def of_any_shape():
    for e in (None, 3, "x", [], [{"origin": 1}]):
        eq(outward.tune(e), {}, repr(e))
    for x in (None, 3, "x", [], [note()], {}):
        eq(outward.tune({"watts": 1, "origin": x, "support": x}), {"watts": 1}, repr(x))
        eq(outward.tune({"check": x, "unspent": x}), {"check": x, "unspent": x} if not isinstance(x, dict) else {"check": {}, "unspent": {}}, repr(x))
        eq(outward.tune({"unspent": {"was": x, "as": 1}}), {"unspent": {"was": x, "as": 1}}, repr(x))


@test
def it_knows_what_origin_does():
    """The names it goes by are the ones that hold it, and it leaves no less than origin.py's own."""
    out = origin.decided({}, {"watts": 15, "gfx": {S: "2"}}, [("watts",), ("gfx", S)], origin.who("1", HERE, "rog_ally_x"), "s1")
    eq([set(out) - {"watts", "gfx"}, outward.tune(out)], [{"origin"}, origin.bare(out)])
    assert set(outward.INTERNAL).isdisjoint({*origin.VALUES, *(set(origin.REST) - {"origin"})}), "none of them is something that an entry says"


# ---------------------------------------------------------------- the backend's answers

A, WATTS = object(), 15
# what the frontend may call, and with what. None: not here, for what it'd do; none of those answers with what's learned (nobody_else_hands_it_out)
CALLS = {**dict.fromkeys("get_device get_install_info get_research_settings close_research_notice delete_research_results list_games diagnosis_preview get_tdp_pending list_custom_tools list_profiles steam_perf_ready update_info update_settings".split(), ()),
         **dict.fromkeys("presets_status presets_cancel get_game trial_get trial_prepare trial_cancel trial_retry trial_keep cancel_research research_preview discard_research game_status keep_for_situation restore_last learn_start learn_finish "
                         "learn_cancel tdp_pending_entry tdp_pending_shown launch_original has_launch_original get_crashes native_tdp_state dismiss_live get_lab get_battery".split(), (A,)),
         "set_lang": ("es",), "get_optimal": (A, GOAL), "game_state": (A, {}), "energy_evidence": (A, GOAL, 60), "controlled_trial": (A, "s", True), "steam_trial_check": (A, "{}"), "steam_trial_written": (A, "{}"), "record_apply": (A, {"power": {"ok": True}}),
         "set_research": (False,), "set_panel_state": (A, {"state": "not_optimized", "goal": GOAL}), "asked_stands": (A, {"goal": GOAL, "target": 60}), "tdp_pending_now": (A, {}), "panel_intent": (A, None), "panel_left": (A, {"watts": 15, "fps": 60}),
         "set_fps_cap": (A, 60), "set_goal": (A, 60, 2), "set_game_goal": (A, GOAL), "queue_graphics": (A, None), "set_fps_target": (A, None), "apply_graphics": (A, GOAL), "graphics_as_asked": (A, GOAL), "restore_backup": (A, "none"), "capture_preset": (A, "calidad"),
         "forget_detection": (A,), "get_editor": (A, GOAL), "set_override": (A, "calidad", S, "1"), "clear_overrides": (A, "calidad"), "clear_capture": (A, "calidad"), "set_tdp_pending": (A,), "tdp_pending_done": (A, {}), "tdp_pending_tried": (A, {}),
         "save_launch_original": (A, "x"), "drop_launch_original": (A, "x"), "set_session_tool": (A, "", ""), "add_fps": (A, 60.0, 55.0, 5), "steam_perf_check": (A, "{}"), "steam_written": (A, "{}"), "live_check": (A, 60), "get_sessions": (A, GOAL, 60),
         "view_stands": (A,), "order": (A, "", "view_stands", []),
         "look": (A, "", "get_optimal", [GOAL]),
         "research_game": (A, "Made up"), "update_prepare": ("9.9.9",),
         "learn_presets": None, "sample_fps": None, "set_native_tdp": None, "trial_set_limit": None}


def rpc() -> set:
    return {n for n, _ in inspect.getmembers(m.Plugin, inspect.iscoroutinefunction) if not n.startswith("_")}


class Out:
    """All that leaves: what's answered, the events and the log."""

    def __enter__(self):
        self.events, self.lines, self.real = [], [], (m.decky.emit, m.decky.logger)
        me = self

        async def emit(*x):
            me.events.append(x)

        class Log:
            def __getattr__(self, name):
                return lambda *x, **k: me.lines.append(" ".join(map(str, x)) + (traceback.format_exc() if name == "exception" else ""))
        m.decky.emit, m.decky.logger = emit, Log()
        return self

    def __exit__(self, *_):
        m.decky.emit, m.decky.logger = self.real

    def clean(self, secrets, *answers):
        for where, x in (("an answer", answers), ("an event", self.events), ("the log", self.lines)):
            text = json.dumps(x, default=str, ensure_ascii=False)
            eq([s for s in (MARK, *secrets) if s in text], [], where)


def names(a) -> set:
    """What the history says of who each session is."""
    return {str(x) for r in B.rows(a) for x in (r["id"]["sid"], r["id"]["launch"], r["id"].get("install")) if x}


def with_marks(make=game) -> int:
    """One that was played and learned from, with a step being checked and an offer, and another entry of another FPS target; all of them marked."""
    a = make()
    go(a, SHORT, SHORT, "optimize", SHORT)
    retune(a, lambda g: (g[HERE].update(unspent={"as": ["1", GOAL, 60], "was": {"watts": 15, "lowered": [17]}}, new=[S], dir="down"), g.update({"bateria@60": {**saved(FULL), "new": ["watts"]}, HERE.replace("60", "45"): saved(FULL)})))
    mark_all(a)
    return a


@test
@by_itself
def no_answer_has_it():
    """Each thing the frontend may ask, on a game of its own, with everything marked in the file."""
    eq(rpc(), set(CALLS), "a new one has to be told here")
    for name, args in CALLS.items():
        if args is None:
            continue
        a = with_marks()
        assert json.dumps(m._load_tune()[str(a)]).count(MARK) > 30
        with Out() as o:
            p = m.Plugin()
            said = asyncio.run(asyncio.wait_for(getattr(p, name)(*(a if x is A else x for x in args)), 30))
            o.clean(names(a), said)
        kept = json.dumps(m._load_tune().get(str(a)) or {})
        assert kept.count(MARK) > 30, f"{name} took it out of what's kept"


@test
@by_itself
def with_the_game_open():
    """Half way through a session, and with a trial prepared: there's more to answer, and none of it has it."""
    a = with_marks()
    p = B.plugin()
    W.B.LAUNCH[a] = next(W.LAUNCHES)
    with Out() as o:
        async def all_of_it():
            await B.play(p, a, end=False)
            said = {n: await getattr(p, n)(*x) for n, x in {"get_game": (a, True), "game_state": (a, {"power": {"backend": "steam", "current": 15}}), "get_sessions": (a, GOAL, 60), "add_fps": (a, 60.0, 55.0, 5), "live_check": (a, 60), "game_status": (a,),
                                                            "list_games": (), "native_tdp_state": (a,), "energy_evidence": (a, GOAL, 60), "dismiss_live": (a,), "trial_get": (a,), "trial_prepare": (a,), "trial_cancel": (a,)}.items()}
            open_ = {str(v) for k, v in p._sessions[a]["id"].items() if k in ("sid", "launch", "install") and v}
            await p._on_exit(a)
            return said, open_
        said, open_ = asyncio.run(all_of_it())
        assert said["get_sessions"]["live"] and said["add_fps"] and open_, "there was a session open"
        o.clean(names(a) | open_, said)


@test
@by_itself
def the_panel_gets_what_it_did():
    """The very answer it'd have with nobody having marked anything, for each priority, also as an estimate for another charger, target or from an older version."""
    for make in (game, pair, W.unreal):
        a = make()
        go(a, SHORT, SHORT, "optimize", SHORT)
        retune(a, lambda g: g.update({"bateria@60": saved(FULL), "calidad@60": {**saved(FULL), "new": ["watts"], "unspent": {"as": [None, None, 30], "was": {"watts": 11, "gfx": {}}}}}))
        file = m.TUNE_FILE.read_text()
        for plugged in (False, True):
            with W.at(plugged=plugged):
                m.TUNE_FILE.write_text(file)
                plain_ = [B.run(m.Plugin().get_game(a, True)), B.run(m.Plugin().get_optimal(a, GOAL)), B.run(m.Plugin().game_status(a))]
                eq(plain_[0]["tune"], {g: m._tune_get(a, g) for g in m.optimal.GOALS}, "with nothing in it, it's the whole entry")
                assert any(plain_[0]["tune"].values())
                mark_all(a)
                kept = m.TUNE_FILE.read_text()
                with Out() as o:
                    now = [B.run(m.Plugin().get_game(a, True)), B.run(m.Plugin().get_optimal(a, GOAL)), B.run(m.Plugin().game_status(a))]
                    o.clean(names(a), now)
                eq(saved(plain(now, a)), saved(plain(plain_, a)), f"{plugged}")
                eq(m.TUNE_FILE.read_text(), kept, "and what's kept has it whole")


@test
def a_game_with_settings_called_the_same():
    """origin, support and fresh in its own file: learned, shown and written as any other. As it's read, that takes the notes out too, and by the way out alone: neither takes any of them for a note."""
    settings_called_the_same_()
    by_itself(settings_called_the_same_)()


def settings_called_the_same_():
    a = W.bare({"Docs/a.cfg": "origin 3\nsupport 3\nfresh 3\nother 3\n"})
    f, levels = "{user}/Docs/a.cfg", W.LEVELS
    files = [{"file": f, "format": "kv", "key": k, "value": "3", "label": k, "options": levels} for k in ("origin", "support", "fresh")]
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": f"Game{a}", "adapter_verified": True, "capture": {"file": f, "format": "kv", "keys": ["origin", "support", "fresh", "other"]}, "presets": {GOAL: {"files": files, "tdp_w": 15}}}))
    e = {"gfx": {"origin": "1", "support": "2", "fresh": "1"}, "raised": ["origin", "support", "fresh"], "mirrors": {"support": ["origin"], "origin": ["support"], "fresh": ["origin"]}, "no_raise": ["support", "fresh"], "new": ["support"], "dir": "up", "place": PLACE,
         "check": {"key": "fresh", "also": ["support", "origin"], "before": "3", "after": []}, "unspent": {"as": ["1", GOAL, 60], "was": {"gfx": {"origin": "0", "fresh": "0"}, "raised": ["origin", "fresh"]}}}
    way = m._tune_key(GOAL, m._game_fps(a, GOAL), m._tune_ctx(a, GOAL))  # (its file says no resolution)
    retune(a, lambda g: g.update({way: saved(e)}))
    mark_all(a)
    g = B.run(m.Plugin().get_game(a, True))
    eq(g["tune"][GOAL], e)
    eq({x["key"]: x["value"] for x in g["profile"]["presets"][GOAL]["files"]}, {"origin": "1", "support": "2", "fresh": "1"})
    assert MARK not in json.dumps(g, default=str)
    eq(B.run(m.Plugin().apply_graphics(a, GOAL))["ok"], True)
    eq(m._expand(f, a).read_text(), "origin 1\nsupport 2\nfresh 1\nother 3\n")


def clear(x):
    """An entry as it's kept, without what was put in it: what today's learning did."""
    return {k: outward.tune(v) for k, v in x.items()}


@test
def learning_goes_on_the_same():
    """The same sessions with everything marked and with nothing: what's decided, the history, the notices, the log and the game's file are the same, and nothing of it is in what's told. What's kept keeps it."""
    seq = (SHORT, SHORT, "optimize", SHORT, SHORT, "optimize", SPARE, SPARE, SHORT, "optimize", STEADY, STEADY, STEADY)
    old = {"watts": 15, "lowered": [21], "spent": "watts", "raised": [R], "place": PLACE}
    for make, seed in ((game, None), (pair, None), (game, old)):
        out = []
        for marks in (False, True):
            a = make()
            if seed:
                retune(a, lambda g: g.update({HERE: saved(seed), "calidad@60": saved(FULL)}))
                optimize(a)
            with Out() as o:
                for x in seq:
                    if marks and entries(a):
                        mark_all(a)
                    go(a, x)
                o.clean(names(a))
                told = [json.loads(e[3]) if e[1] == "notice" else e[1] for e in o.events]
                lines = [re.sub(rf"{a}|\d{{8}}-\d{{6}}-\d\d|\d{{4}}-\d\d-\d\d \d\d:\d\d", "", x) for x in o.lines]
            kept = entries(a)
            if marks:
                assert any(set(outward.INTERNAL) <= set(e) for e in kept.values()), "it's still where it was put"
            out.append([plain([clear(kept), B.rows(a), told], a), lines, B.file_of(a).read_text()])
        eq(out[0], out[1], f"{make.__name__} {seed}")


@test
@by_itself
def nor_who_each_session_is():
    """What the history keeps of each session's name, launch and installation was the plugin's own already: on a console nobody knows, with its mark, none of it's told."""
    B.forget()
    try:
        with B.Unknown():
            a = game()
            go(a, SHORT, SHORT)
            mark_all(a)
            secrets = {*names(a), m.INSTALL_MARK.read_text().strip()}
            assert len(secrets) >= 6
            with Out() as o:
                said = [B.run(getattr(m.Plugin(), n)(*x)) for n, x in (("get_game", (a, True)), ("get_sessions", (a, GOAL, 60)), ("energy_evidence", (a, GOAL, 60)), ("list_games", ()), ("game_status", (a,)), ("get_lab", (a,)))]
                go(a, STEADY)
                o.clean(secrets | names(a), said)
    finally:
        B.forget()


@test
def nor_what_a_view_reads_through_look():
    """The same of each one that Plugin.look may ask for, that gives what it answers as it comes."""
    for name in m.LOOKS:
        args = CALLS[name]
        assert args and args[0] is A, name
        a = with_marks()
        with Out() as o:
            said = asyncio.run(asyncio.wait_for(m.Plugin().look(a, "", name, list(args[1:])), 30))
            assert said["done"], name
            o.clean(names(a), said)


@test
def nobody_else_hands_it_out():
    """Who reads what's learned, one by one. A new one has to be looked at: if what it reads leaves the plugin whole, it goes through outward.tune."""
    tree = ast.parse((ROOT / "main.py").read_text())
    who = {}

    def walk(n, at):
        at = n.name if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else at
        if isinstance(n, ast.Name) and n.id in ("_tune_get", "_tune_kept", "_offered", "_load_tune", "_with_estimate", "TUNE_FILE") and at:  # (also handed to a thread)
            who.setdefault(at, set()).add(n.id)
        for c in ast.iter_child_nodes(n):
            walk(c, at)
    walk(tree, None)
    eq(set(who), {"_load_tune", "_tune_kept", "_update_tune_in_turn", "_tune_get", "_stores",  # they keep it
                  "_optimal_table", "_apply_tune", "_start_lighter", "_panel_now", "_used_before", "_power_part", "_eval_here",  # they take some of its values
                  "_offered", "_as_opened", "_confirm_new", "game_state", "set_panel_state", "_learn_context", "_reconsider", "_learn_from", "_on_start",  # they look at it, and answer something else
                  "_read_game"})  # (what get_game tells)
    src = (ROOT / "main.py").read_text()
    eq([len(re.findall(r'"tune": \{g: outward\.tune\(_tune_get\(', src)), len(re.findall(r"outward\.", src))], [1, 1], "at the one way out, and nowhere on the way in")
    # the diagnosis is made of counts, and looks at none of it
    d = (ROOT / "py_modules/advisor/diagnostics.py").read_text()
    assert not re.search(r"""["'](tune|origin|support|fresh|unspent)["']""", d)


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
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
