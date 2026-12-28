"""Watching (advisor/watching.py, plan block 06), simulated: made-up games and a made-up player, with what today's learning says and what
block 06 would, side by side. Pure. Usage: python3 tests/test_watching.py"""
import ast
import asyncio
import contextlib
import copy
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
from advisor import evidence, experiment as X, gains as G, identity as I, watching as W  # noqa: E402
from test_experiment import FILES, at, saved, ses, whole  # noqa: E402
from test_gains import FOUR, R, ROWS, S, T, TOP  # noqa: E402
from test_one_session import kept  # noqa: E402

TESTS, DAY = [], 24 * 3600
LIMITS = {"min_w": 7, "max_w": 30, "step_w": 2, "fps_lower": 45}


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def close(values, gpu, costs, w=10, goal="equilibrado", plug=False, **k):
    """A session that closes, as the plugin would note it."""
    r = ses(values, 1, costs, **{"base": 50, **k})[0]
    ctx = {**r["ctx0"], "goal": goal, "plugged": plug}
    r.update(gpu=gpu, w=w, goal=goal, opt=goal, limit=k.get("limit", 15), ctx0=ctx, ctx1=ctx)
    r["ev"] = evidence.assess(r)
    return r


def game(values, goal="equilibrado", **k):
    return {"goal": goal, "values": dict(values), "whole": whole(values), "files": FILES, "rows": ROWS, "limits": dict(LIMITS), **k}


def moved(values, key, steps):
    v = {**values, key: str(int(values[key]) + steps)}
    return {**v, "Reflections2": v[R]}


def play_on(n, costs, gpu, values=TOP, obeys=True, seen=None, goal="equilibrado", t=0, **k):
    """A player that plays n sessions and, if obeys, applies what today's learning says of the graphics → (reports, values, noted)."""
    out = []
    for i in range(n):
        rec, g = close(values, gpu, costs, goal=goal, **k), game(values, goal)
        before = saved([rec, g, seen])
        seen, r = W.look(seen, rec, g, t + i * 3600)
        eq(saved([rec, g]), before[:2], "what it's given isn't changed")
        eq([r["writes"], W.read(saved(seen)), saved(seen) == seen], [[], True, True])
        seen = saved(seen)
        out.append(r)
        d = r["today"]
        if obeys and d and d["kind"] == "gfx":
            values = moved(values, d["key"], d["steps"])
    return out, values, seen


@test
def both_say_the_same_first_and_then_what_it_gave_is_told():
    # the GPU is what's short; shadows are the first in the table, and in this game they give nothing
    rs, values, seen = play_on(5, {S: 0.0, R: 5.0}, 97)
    eq([rs[0]["beside"], rs[0]["offer"], rs[0]["today"]], ["none", None, None], "one session says nothing")
    eq([rs[1]["beside"], rs[1]["today"], {k: rs[1]["offer"][k] for k in ("key", "from", "to", "dir", "hint")}], ["same", {"kind": "gfx", "key": S, "steps": -1}, {"key": S, "from": "3", "to": "2", "dir": "down", "hint": None}])
    eq([r["following"] for r in rs[1:4]], ["offered", "applied", "applied"], "the player did it, by today's learning: it's followed")
    # today goes on lowering the same; block 06 would be waiting to know what the first one gave
    eq([rs[3]["today"], rs[3]["beside"]], [{"kind": "gfx", "key": S, "steps": -1}, "waits"])
    eq([rs[4]["concluded"]["why"], rs[4]["concluded"]["result"]], ["edited", None], "it was lowered again before it was known: it can't say")
    eq(values[S], "1")


@test
def they_say_the_same_only_if_the_file_ends_the_same():
    def last(values, gpu=97, **k):
        r = play_on(2, {}, gpu, values=values, obeys=False, **k)[0][1]
        return [r["beside"], r["today"]["steps"], r["today_moves"], r["offer"]["moves"]]
    # very short of FPS, today goes two steps
    eq(last(TOP, base=30), ["another_step", -2, {S: "1"}, {S: "2"}])
    eq(last({**TOP, S: "1"}, base=30), ["same", -2, {S: "0"}, {S: "0"}], "its scale has only one left")
    eq(last(TOP), ["same", -1, {S: "2"}, {S: "2"}])
    # with the key that goes with it
    low = {**TOP, S: "0"}
    eq(last(low, base=30), ["another_step", -2, {R: "1", "Reflections2": "1"}, {R: "2", "Reflections2": "2"}])
    eq(last({**low, R: "1", "Reflections2": "1"}, base=30)[0], "same")
    # one place of it that today doesn't know of isn't the same change
    rows = [{**r, "also": []} if r["key"] == R else r for r in ROWS]
    moves = W._moves({"kind": "gfx", "key": R, "steps": -1}, {**game(low), "rows": rows})
    eq([moves, W._beside({"kind": "gfx", "steps": -1}, moves, {"moves": {R: "2", "Reflections2": "2"}, "dir": "down"}, False)], [{R: "2"}, "another"])
    eq(W._moves({"kind": "gfx", "key": R, "steps": -1}, game(low, fixed=["Reflections2"])), {R: "2"}, "nor does it touch what the player set, whatever goes with it")
    eq([W._moves(d, game(low)) for d in (None, {"kind": "power", "watts": 9}, {"kind": "gfx", "key": S, "steps": -1}, {"kind": "gfx", "key": "Gone", "steps": -1})], [{}] * 4, "nothing would move")


@test
def what_the_player_sets_is_theirs_at_once():
    """Also at the very value it had, by either of the keys that go together, and before its time is up."""
    for first, keys in ((TOP, [S]), ({**TOP, S: "0"}, [R, "Reflections2"])):
        rs, v, seen = play_on(2, {}, 97, values=first)
        eq(rs[1]["beside"], "same")
        for mine in ([k] for k in keys):
            # only offered: it's gone
            y, r = W.look(seen, close(first, 97, {}), game(first, fixed=mine), 7200)
            eq(r["concluded"], None, str(mine))
            assert not y["following"] or not set(y["following"]["exp"]["keys"]) & {*mine}, mine
            on, r = W.look(seen, close(v, 97, {}), game(v), 7200)
            eq(r["following"], "applied")
            for later in (3 * 3600, 7200 + 15 * DAY):
                y, r = W.look(on, close(v, 97, {}), game(v, fixed=mine), later)
                eq([r["concluded"]["why"], r["concluded"]["offers"], r["concluded"]["hint"]], ["edited", [], None], f"{mine} {later}")
                assert not y["following"] or not set(y["following"]["exp"]["keys"]) & {*mine}, "what comes next is about something else"
            # somebody else's isn't its
            y, r = W.look(on, close(v, 97, {}), game(v, fixed=[T]), 3 * 3600)
            eq([y["following"]["state"], r["concluded"]], ["applied", None])


@test
def no_margin_is_spent_without_knowing_the_resolution():
    low = {**TOP, S: "1"}
    for goal in ("equilibrado", "calidad"):
        rs, _, seen = play_on(4, {}, 50, values=low, base=62, size=None, obeys=False, goal=goal)
        eq([(r["today"], r["offer"], r["no_offer"], r["beside"]) for r in rs[1:]], [(None, None, "resolution_unknown", "none")] * 3, "and it says why")
        eq([seen["following"], W.summary(rs)["no_offer"]], [None, {"resolution_unknown": 3}])
        eq(play_on(2, {}, 50, values=low, base=62, obeys=False, goal=goal)[0][1]["beside"], "same", "knowing it, it is")
    eq(play_on(2, {}, 97, size=None, obeys=False)[0][1]["beside"], "same", "going down spends none")


@test
def a_session_seen_again_is_compared_once():
    rec, seen, rs = close(TOP, 97, {}), None, []
    for r in (rec, rec, kept(rec)):
        seen, o = W.look(seen, r, game(TOP), 0)
        rs.append(o)
    x = W.summary(rs)
    eq([x["sessions"], x["beside"], sum(x["beside"].values())], [1, {"none": 1}, 1])
    # however long ago it was
    seen, rs = None, []
    many = [close(TOP, 80, {}, base=62) for _ in range(W.KEEP + 15)]
    for r in [*many, many[0], kept(many[1]), many[-1]]:
        seen, o = W.look(seen, r, game(TOP), 0)
        rs.append(o)
    eq([o["repeated"] for o in rs[-3:]] + [W.summary(rs)["sessions"], sum(W.summary(rs)["beside"].values())], [True] * 3 + [len(many)] * 2)
    # and one that comes back told in another way still brings to an end what was built on it
    rs, v, seen = play_on(2, {}, 97)
    first = seen["rows"][0]
    seen, o = W.look(seen, close(v, 97, {}), game(v), 7200)
    seen, end = W.look(seen, {**first, "fps": 1}, game(v), 7300)
    eq([end["repeated"], end["beside"], end["concluded"]["why"], seen["following"]], [True, None, "no_reference", None])
    x = W.summary([*rs, o, end])
    eq([x["sessions"], sum(x["beside"].values()), x["concluded"]], [3, 3, {"no_reference": 1}], "it's no session more, and the end is counted")


@test
def a_copy_neither_votes_nor_takes_the_vote():
    """Its reduced copy may come before its session, after it, or once something was offered: what comes out is the same."""
    a, b = close(TOP, 97, {}), close(TOP, 97, {})

    def run(rows, back=saved):
        seen, rs = None, []
        for i, r in enumerate(rows):
            seen, o = W.look(back(seen), r, game(TOP), i)
            rs.append(o)
        return seen, rs
    plain, _ = run([a, b])
    for back in (lambda s: s, saved):
        for rows in ([a, kept(a), b], [kept(a), a, b], [a, b, kept(a)], [a, b, kept(b)], [kept(a), kept(a), a, kept(b), b, kept(b)], [kept(a), a, a, b], [a, b, a], [a, b, {**a, "ev": {**a["ev"], "n": 1}}], [kept(b), a, b, kept(a)]):
            seen, rs = run(rows, back)
            eq([[r["today"] for r in rs if r["today"]], [r["offer"]["key"] for r in rs if r["offer"]]], [[{"kind": "gfx", "key": S, "steps": -1}], [S]], str([("ctx0" in r, r["at"]) for r in rows]))
            eq([seen["following"]["state"], seen["following"]["exp"], len(seen["following"]["sides"][0])], ["offered", plain["following"]["exp"], 2])
            x = W.summary(rs)
            eq([x["sessions"], x["beside"]], [2, {"none": 1, "same": 1}])
    _, rs = run([kept(a), kept(b)])
    eq([W.summary(rs)["sessions"], W.summary(rs)["beside"], [r["kind"] for r in rs]], [0, {}, [None, None]], "copies alone don't say how it was played")
    # with the change already there, its copy neither pauses it nor counts
    low = moved(TOP, S, -1)
    c = close(low, 97, {})
    on, _ = W.look(plain, c, game(low), 9)
    for r in (kept(c), kept(a), c, a):
        y, o = W.look(saved(on), r, game(low), 10)
        eq([y["following"]["state"], y["following"]["paused"], len(y["following"]["sides"][1]), o["concluded"], o["counted"]], ["applied", None, 1, None, False])
    # nor does it if it comes before its session, with the change already in the file
    for rows in ([c, kept(c)], [kept(c), c], [kept(b), kept(c), c], [kept(c), kept(a), c, a]):
        y = plain
        for r in rows:
            y, o = W.look(saved(y), r, game(low), 10)
            assert o["concluded"] is None, o
        eq([y["following"]["state"], len(y["following"]["sides"][1])], ["applied", 1])
    # however many come, they take nobody's place
    y = plain
    for r in [kept(a), kept(b), a] * W.KEEP:
        y, _ = W.look(saved(y), r, game(TOP), 5)
    eq([y["following"]["state"], len(y["rows"])], ["offered", 2])
    # one from before, played with something else or at another version, isn't how it's played now
    old = [close(moved(TOP, T, -1), 97, {}), close(TOP, 97, {}, build="0")]
    seen, _ = run([*old, a, b])
    eq(seen["following"]["state"], "offered")
    for r in old:
        eq(W.look(seen, r, game(TOP), 9)[0]["following"]["state"], "offered")
    seen, _ = W.look(seen, c, game(low), 9)
    for r in old:
        y, o = W.look(seen, r, game(low), 10)
        eq([y["following"]["state"], o["concluded"]], ["applied", None])


@test
def with_or_without_copies_it_comes_to_the_same():
    """Random lives, with their compatible copies and repeats thrown in anywhere, reloading each time: the same offers and ends."""
    rnd = random.Random(3)
    for _ in range(150):
        v, real = dict(TOP), []
        for _ in range(rnd.randint(4, 12)):
            real.append((close(v, 97, {S: 1.0, R: 3.0}, limit=rnd.choice([15] * 9 + [12]), build="1" if rnd.random() < 0.97 else "2"), v))
            if rnd.random() < 0.35:
                k = rnd.choice([S, R, T])
                v = moved(v, k, rnd.choice([-1, 1]) if v[k] not in "03" else 1 if v[k] == "0" else -1)
        both = []
        for noisy in (False, True):
            seen, said, been = None, [], []
            for i, (rec, values) in enumerate(real):
                more = [rec]
                if noisy:
                    been.append(rec)
                    more = [*(kept(rec) if rnd.random() < 0.3 else rnd.choice(been[:-1]) for _ in range(rnd.randint(0, 2)) if len(been) > 1), rec, *(rnd.choice([kept(x), x]) for x in rnd.sample(been, rnd.randint(0, min(2, len(been)))))]
                step = []  # (what's changed in the file may be noticed with a copy, just before its session: the same step)
                for r in more:
                    seen, o = W.look(saved(seen), r, game(values), i * 3600)
                    step += [json.dumps([k, o[k]]) for k in ("today", "offer", "concluded") if o[k]]
                said.append(sorted(step))
            both.append([said, saved(seen["following"] and {k: seen["following"][k] for k in ("state", "exp", "reference")})])
        eq(both[1], both[0])


@test
def what_does_change_something_still_lets_it_go():
    a, b = close(TOP, 97, {}), close(TOP, 97, {})
    low, bad = moved(TOP, S, -1), lambda r: {**r, "fps": 1, "perf": {**r["perf"], "state": "met"}}
    seen = None
    for r in (a, b):
        seen, _ = W.look(seen, r, game(TOP), 0)
    for r in (bad(kept(a)), bad(a), {**a, "at": "2026-12-20 23:10", "id": I.opened(a["id"]["launch"], a["id"])}):
        eq(W.look(saved(seen), r, game(TOP), 1)[0]["following"], None, "one it was built on tells another story, or was half of one")
        on, _ = W.look(saved(seen), close(low, 97, {}), game(low), 1)
        y, o = W.look(saved(on), r, game(low), 2)
        eq([y["following"], o["concluded"]["why"]], [None, "no_reference"])
    # in either order it's said the same: today votes with its session, as the plugin does, and nothing is built on it
    for rows in ([a, bad(kept(a)), b], [bad(kept(a)), a, b]):
        s = None
        for r in rows:
            s, o = W.look(saved(s), r, game(TOP), 0)
        eq([o["today"]["key"], o["offer"], o["no_offer"], s["following"]], [S, None, "reference_short", None])
    # a copy says nothing of how it's played, but what's in the file and what the player set are looked at all the same
    for g in (game(moved(TOP, T, -1)), game(moved(low, T, -1)), game({**TOP, S: "1"}), game(TOP, fixed=[S]), game(low, fixed=[S])):
        eq(W.look(saved(seen), kept(a), g, 1)[0]["following"], None)
    # the very change it's waiting for isn't one of those, unless what it was built on doesn't hold
    y, _ = W.look(saved(seen), kept(a), game(low), 1)
    eq([y["following"]["state"], y["following"]["reference"]], ["offered", {S: "3"}])
    eq(W.look(saved(y), close(low, 97, {}), game(low), 2)[0]["following"]["state"], "applied")
    eq(W.look(saved(seen), bad(kept(a)), game(low), 1)[0]["following"], None)
    eq(W.look(saved(seen), close(moved(TOP, T, -1), 97, {}), game(TOP), 1)[0]["following"], None, "played with something else, and put back")
    # another setting put back to where other sessions have it: they aren't those it was offered from
    floor, s = {**TOP, S: "0"}, None
    for v in (TOP, TOP, TOP, floor, floor):
        r = close(v, 97, {})
        s, _ = W.look(saved(s), r, game(v), 0)
    eq([s["following"]["exp"]["key"], s["following"]["state"]], [R, "offered"])
    assert (W.look(saved(s), kept(r), game(TOP), 1)[0]["following"] or {"exp": {"key": None}})["exp"]["key"] != R
    on, _ = W.look(saved(seen), close(low, 97, {}), game(low), 1)
    for g in (game(TOP), game(low, fixed=[S])):
        eq(W.look(saved(on), kept(a), g, 2)[1]["concluded"]["why"], "edited")
    eq(W.look(saved(on), kept(a), game(low), 1 + 15 * DAY)[1]["concluded"]["why"], "idle", "nor is it progress")


@test
def a_player_that_only_does_one_gets_a_hint():
    costs = {S: 0.0, R: 5.0}
    rs, _, seen = play_on(3, costs, 97, obeys=False)
    low = moved(TOP, S, -1)
    more, _, seen = play_on(3, costs, 97, values=low, obeys=False, seen=seen, t=3 * 3600)
    end = [r["concluded"] for r in more if r["concluded"]]
    eq([len(end), end[0]["why"], end[0]["result"], end[0]["hint"]["state"], end[0]["hint"]["confidence"]], [1, "three_each", None, "same", "weak"], "nobody said where: never more than a hint")
    eq([o["do"] for o in end[0]["offers"]], ["back", "mine"], "what it would offer; nobody's asked")
    notes = list(seen["notes"].values())[0]
    eq([notes["keys"], notes["seen"], list(notes["hints"]["keys"])], [{}, {}, [S]])
    # back to where it was, and it's told when it comes up again: the same, in the same order
    again, _, _ = play_on(3, costs, 97, obeys=False, seen=seen, t=9 * 3600)
    offers = [r["offer"] for r in again if r["offer"]]
    eq([offers[0]["key"], offers[0]["hypothesis"], offers[0]["hint"]["state"]], [S, "cost", "same"])


@test
def room_to_spare_goes_the_same_way():
    low = {**TOP, R: "2", "Reflections2": "2"}
    for goal in ("equilibrado", "calidad"):
        rs, _, _ = play_on(2, {S: 0.0, R: 0.0}, 50, values=low, obeys=False, goal=goal, base=62)
        eq([rs[1]["kind"], rs[1]["today"]["kind"], rs[1]["today"]["steps"], rs[1]["offer"]["dir"], rs[1]["beside"]], ["spare", "gfx", 1, "up", "same"], goal)
    rs, _, _ = play_on(2, {}, 50, values=low, obeys=False, goal="bateria", base=62)
    eq([rs[1]["today"]["kind"], rs[1]["offer"], rs[1]["beside"]], ["power", None, "only_today"], "Battery spends it in watts, and block 06 doesn't move them")
    # raised, and nothing measured against it: it's still only a hint
    up, _, _ = play_on(3, {}, 50, values=low, obeys=False, base=62)
    seen = play_on(3, {}, 50, values=low, obeys=False, base=62)[2]
    key = up[1]["offer"]["key"]
    more, _, _ = play_on(3, {}, 50, values=moved(low, key, 1), obeys=False, seen=seen, base=62, t=9 * 3600)
    eq([(r["concluded"] or {}).get("hint", {}).get("state") for r in more if r["concluded"]], ["same"])


@test
def what_isnt_about_the_graphics_is_only_todays():
    rs, _, _ = play_on(2, {}, 95, w=14.9)
    eq([rs[1]["kind"], rs[1]["today"], rs[1]["offer"], rs[1]["beside"]], ["power", {"kind": "power", "watts": 17}, None, "only_today"])
    rs, _, _ = play_on(4, {}, 80, base=62)
    eq([[r["today"] and r["today"]["kind"] for r in rs], {r["beside"] for r in rs}], [[None, None, "settled", None], {"none"}], "it goes well: neither has anything to say")
    rs, _, _ = play_on(2, {}, 50, w=8)
    eq([rs[1]["today"], rs[1]["offer"]], [{"kind": "cause_pending"}, None], "nobody knows what's short")


@test
def the_same_care_as_today_with_what_isnt_proved():
    def two(rec_of, goal="equilibrado", values=TOP):
        seen = None
        for i in range(2):
            seen, r = W.look(seen, rec_of(), game(values, goal), i)
        return r
    # watts that are no evidence of energy: nobody is short of them, nor are they moved
    def dark():
        return no_power(close(TOP, 95, {}, w=14.9))

    def no_power(rec):
        return {**rec, "ev": {**rec["ev"], "power": {"ok": False}}}
    eq([two(dark)["kind"], two(dark)["today"]["kind"]], ["gpu", "gfx"])
    eq(two(lambda: no_power(close(TOP, 50, {}, base=62, goal="bateria")), "bateria")["today"], None)
    # one it doesn't learn from at all
    for odd in ({"ev": {}}, {"ev": None}, {"opt": None}, {"ev": {"graphics": {"ok": False}, "power": {"ok": True}}}):
        eq([two(lambda: {**close(TOP, 97, {}), **odd})[k] for k in ("kind", "today", "offer")], [None] * 3, str(odd))

    def docked():
        rec = close(TOP, 97, {})
        return {**rec, "ctx1": {**rec["ctx1"], "plugged": True}}
    eq(two(docked)["kind"], None, "docked half way: nobody's lesson")
    # nor is the room spent if it can't be told at which resolution it was drawn
    low = {**TOP, S: "1"}
    eq([two(lambda: close(low, 50, {}, base=62, size=z), values=low)["today"] is None for z in ([1920, 1080], None)], [False, True])


@test
def they_part_where_one_knows_more():
    # what block 06 learned for sure in another moment comes first; today's table doesn't know it
    a = close(TOP, 97, {})
    exp = G.propose(ROWS[1:2], TOP, {}, G.context(a))
    known = G.conclude({}, exp, {"state": "better", "why": "fps", "confidence": "strong", "fps": {"delta": 5, "rel": 0.1, "way": 1}}, G.context(a))
    vals = {**TOP, T: "1"}
    seen = {**W.new(), "notes": saved(known)}
    rs, _, _ = play_on(2, {R: 5.0}, 97, values=vals, seen=seen, obeys=False)
    eq([rs[1]["today"]["key"], rs[1]["offer"]["key"], rs[1]["offer"]["hypothesis"], rs[1]["beside"]], [S, R, "gave", "another"])
    # everything lowered: today asks for watts, and block 06 has nothing to try
    floor = {S: "0", R: "0", "Reflections2": "0", T: "0"}
    rs, _, _ = play_on(2, {}, 97, values=floor, obeys=False)
    eq([rs[1]["today"]["kind"], rs[1]["no_offer"], rs[1]["beside"]], ["power", "nothing_to_try", "only_today"])


@test
def why_nothing_is_offered():
    def two(change=None, g=None):
        seen = None
        for i in range(2):
            rec = close(TOP, 97, {})
            if change:
                change(rec)
            seen, r = W.look(seen, rec, {**game(TOP), **(g or {})}, i)
        return [r["today"] and r["today"]["kind"], r["offer"] and r["offer"]["key"], r["no_offer"]]

    def blind(rec):
        rec["ctx0"] = rec["ctx1"] = {k: v for k, v in rec["ctx0"].items() if k != "whole"}
    eq(two(), ["gfx", S, None])
    eq(two(blind), ["gfx", None, "reference_short"], "today's sessions don't carry the whole print yet: this is what it'd say of them")
    eq(two(g={"whole": None}), ["gfx", None, "graphics_unknown"])
    eq(two(g={"files": {}}), ["gfx", None, "graphics_unknown"])
    eq(two(g={"fixed": [S]}), ["gfx", R, None], "the player's own isn't moved by either")
    eq(two(g={"hidden": [S, R]}), ["gfx", T, None])


@test
def an_unknown_consoles_by_this_installations_mark():
    mark = "a" * 32
    theirs = "b" * 32

    def through(seals, has=mark, seen=None, values=TOP):
        for i, seal in enumerate(seals):
            seen, r = W.look(saved(seen), at([close(values, 97, {})], seal)[0], game(values, mark=has), i)
        return seen, r
    for seal, has, says in ((mark, mark, S), (mark, None, None), (theirs, mark, None), (None, mark, None)):
        seen, r = through([seal, seal], has)
        eq([r["today"] and r["today"]["kind"], r["offer"] and r["offer"]["key"], r["counted"]], [says and "gfx", says, bool(says)], f"{seal} {has}")
    # a copy, or a session whose context couldn't be read, says nothing of where: it takes nothing from the ones there were
    for odd in (lambda r: {k: v for k, v in kept(r).items()}, lambda r: {**r, "at": "2026-12-31 10:00", "id": {**r["id"], "sid": "other"}, "ctx0": None}):
        a_, b_ = at([close(TOP, 97, {}), close(TOP, 97, {})], mark)
        seen = None
        for i, r in enumerate((a_, odd(a_), b_)):
            seen, o = W.look(saved(seen), r, game(TOP, mark=mark), i)
        eq([o["today"] and o["today"]["kind"], o["offer"] and o["offer"]["key"]], ["gfx", S])
    # nor do many of another's take the place of its own
    seen, r = through([mark, *[theirs] * (W.KEEP + 5), mark])
    eq([r["today"]["kind"], r["offer"] and r["offer"]["key"]], ["gfx", S])
    # one of each: another's isn't the second vote, and takes nothing from the ones there were
    seen, r = through([mark, theirs])
    eq([r["today"], r["offer"]], [None, None])
    seen, r = through([mark], seen=seen)
    eq([r["today"]["kind"], r["offer"]["key"], [i["sid"][0] for i in (x["id"] for x in seen["following"]["sides"][0])]], ["gfx", S, ["a", "a"]])
    # what's followed isn't moved by another's session, with the change or without it
    low = moved(TOP, S, -1)
    for values in (TOP, low):
        was = saved(seen["following"])
        again, r = W.look(saved(seen), at([close(values, 97, {})], theirs)[0], game(TOP, mark=mark), 5)
        eq([{k: v for k, v in again["following"].items() if k != "known"}, r["following"], r["concluded"]], [{k: v for k, v in was.items() if k != "known"}, "offered", None])
    # gone on with under another mark, or with none
    follows, r = through([mark], seen=seen, values=low)
    eq(r["following"], "applied")
    votes = saved(follows["entries"])
    none, r = through([mark], None, follows, low)
    eq([none["following"], none["entries"], none["notes"], r["following"]], [follows["following"], votes, follows["notes"], "applied"], "with no mark nothing moves")
    other, r = through([theirs], theirs, follows, low)
    eq([other["following"], r["concluded"]["why"], r["concluded"]["result"], [o["do"] for o in r["concluded"]["offers"]]], [None, "another_install", None, ["back", "mine"]])
    eq([r["today"], {k: v for k, v in other["entries"].items() if k in votes}, [len(e["votes"]) for k, e in other["entries"].items() if k not in votes]], [None, votes, [1]], "its votes are its own, and the other's are as they were")
    assert mark not in json.dumps(follows) and theirs not in json.dumps(other)


@test
def two_consoles_nobody_knows_and_one_history():
    """One's data brought to the other and back: neither goes by what the other found, and nothing's lost."""
    a, b = "a" * 32, "b" * 32

    def lives(mark, seen, n=10, values=TOP):
        reports = []
        for i in range(n):
            seen, r = W.look(saved(seen), at([close(values, 97, {S: 0.0, R: 5.0})], mark)[0], game(values, mark=mark), i)
            d = r["today"]
            # (a player that waits to know what a change gave before making another)
            values = moved(values, d["key"], d["steps"]) if d and d["kind"] == "gfx" and r["following"] != "applied" else values
            reports.append(r)
        return seen, reports
    first, told = lives(a, None)
    assert first["notes"] and any(r["concluded"] and r["concluded"]["hint"] for r in told), "it found something, if only a hint (nobody confirmed the place)"
    second, again = lives(b, first)
    alone, fresh = lives(b, None)
    # (what it was following ends as another's, and the rest comes out as if it had come with nothing)
    eq([[r[k] for k in ("today", "offer", "following")] for r in again], [[r[k] for k in ("today", "offer", "following")] for r in fresh])
    eq({k: v for k, v in second["notes"].items() if k in first["notes"]}, first["notes"], "the first one's notes are as they were")
    assert set(second["notes"]) - set(first["notes"]) and not set(alone["notes"]) & set(first["notes"])
    ctx = G.context(at([close(TOP, 97, {})], a)[0])
    eq([G.key_of(ctx, a) in second["notes"], G.key_of(ctx, b) in second["notes"], G.key_of(ctx, None), G.key_of(ctx, a) == G.key_of(ctx, b)], [True, True, None, False])
    # what was being followed waits for its mark, with its change in the file, and going back is told each time
    seen, r = None, None
    low = moved(TOP, S, -1)
    for i, values in enumerate((TOP, TOP, low)):
        seen, r = W.look(saved(seen), at([close(values, 97, {})], a)[0], game(values, mark=a), i)
    was = seen["following"]
    eq(was["state"], "applied")
    for i in range(3):
        seen, r = W.look(saved(seen), at([close(low, 97, {})], b)[0], game(low, mark=b), 3 + i)
        eq([[[o["do"] for o in x] for x in r["aside"]], seen["aside"], W.read(saved(seen))], [[["back", "mine"]], [was], True], str(i))
        eq(bool(r["concluded"]), i == 0)
    eq(seen["following"]["state"], "offered", "and here another one is offered meanwhile")
    theirs = seen["following"]
    # with no mark, or with the change no longer in the file, it still waits
    blank, r = W.look(saved(seen), at([close(low, 97, {})], b)[0], game(low), 7)
    eq([blank["aside"], blank["following"]], [[was], theirs])
    gone, r = W.look(saved(seen), at([close(TOP, 97, {})], b)[0], game(TOP, mark=b), 7)
    eq([gone["aside"], r.get("aside")], [[was], None])
    # its mark is back: it goes on where it was, and the other's waits
    back, r = W.look(saved(seen), at([close(low, 97, {})], a)[0], game(low, mark=a), 8)
    eq([r["following"], len(back["following"]["sides"][1]), back["following"]["seal"], back["aside"]], ["applied", len(was["sides"][1]) + 1, was["seal"], [theirs]])
    late, r = W.look(saved(seen), at([close(low, 97, {})], a)[0], game(low, mark=a), 8 + 10 * X.IDLE_S)
    eq([r["following"], late["following"]["gone"]], ["applied", 0], "however long it waited")
    # a copy that doesn't say where it was played: nobody's set aside nor taken up by it, with a mark or with none
    for m_ in (a, b, None):
        for s_ in (seen, {**saved(seen), "following": was, "aside": [theirs]}):
            s, _ = W.look(saved(s_), kept(at([close(low, 97, {})], a)[0]), game(low, mark=m_), 9)
            eq([s["aside"], s["following"]["seal"], s["following"]["state"]], [s_["aside"], s_["following"]["seal"], s_["following"]["state"]], str(m_))
    # brought to a known console, that has no mark: it holds nothing there, and it still waits
    s, o, day = {**saved(seen), "following": was, "aside": []}, None, 24 * 3600
    got, plain = [], None
    for i in range(3):
        rec = close(low, 97, {})
        s, o = W.look(saved(s), rec, game(low), i * day)
        plain, p_ = W.look(saved(plain), rec, game(low), i * day)
        got.append([o[k] == p_[k] for k in ("today", "offer", "following", "beside")] + [len(s["aside"]), len(o["aside"])])
    eq(got, [[True] * 4 + [1, 1]] * 3, "as if it had come with nothing")
    back, r = W.look(saved(s), at([close(low, 97, {})], a)[0], game(low, mark=a), 4 * day)
    eq([r["following"], back["following"]["seal"]], ["applied", was["seal"]])
    assert "aside" not in alone and "aside" not in first
    # a damaged one that waits is left out alone
    eq(W.look({**saved(seen), "aside": [{"v": 1}, was]}, at([close(low, 97, {})], b)[0], game(low, mark=b), 9)[0]["aside"], [was])
    # from before there was a mark: by the name they had, and not gone by
    old = {**W.new(), "notes": {G.key_of(ctx, a).partition("-")[0]: next(iter(first["notes"].values()))}}
    eq([[r[k] for k in ("today", "offer")] for r in lives(a, old)[1]], [[r[k] for k in ("today", "offer")] for r in told])


@test
def the_same_session_again_is_no_other_vote():
    rec, seen, votes = close(TOP, 97, {}), None, []
    for r in (rec, rec, kept(rec), {**rec, "ev": {**rec["ev"], "note": 1}}):
        seen, o = W.look(seen, r, game(TOP), 0)
        votes.append([sum(len(e["votes"]) for e in seen["entries"].values()), o["repeated"], o["today"], o["offer"]])
    eq(votes, [[1, False, None, None], *[[1, True, None, None]] * 3])


@test
def what_changes_half_way_is_let_go():
    def offered():
        return play_on(2, {}, 97, obeys=False)[2]
    low = moved(TOP, S, -1)
    x = offered()
    eq(x["following"]["state"], "offered")
    eq(W.look(x, close(moved(TOP, T, -1), 97, {}), game(moved(TOP, T, -1)), 9)[0]["following"], None, "played with something else: the offer was for other values")
    on = W.look(x, close(low, 97, {}), game(low), 9)[0]
    eq(on["following"]["state"], "applied")
    y, r = W.look(on, close(low, 97, {}, limit=12), game(low), 10)
    eq([y["following"]["state"], y["following"]["paused"], len(y["following"]["sides"][1])], ["applied", ["power_limit"], 1], "another limit pauses it, and it isn't compared")
    y, r = W.look(on, close(low, 97, {}, build="2"), game(low), 10)
    eq([y["following"], r["concluded"]["why"], r["concluded"]["hint"]], [None, "another_version", None])
    y, r = W.look(on, close(TOP, 97, {}), game(TOP), 10)
    eq([y["following"], r["concluded"]["why"], r["concluded"]["offers"]], [None, "edited", []])
    y, r = W.look(on, close(low, 97, {}), game(low), 20 * DAY)
    eq([y["following"]["reference"], r["concluded"]["why"], r["offer"]["from"]], [{S: "2"}, "idle", "2"], "and from there, the next one")
    # and with a note that can't be read, it starts again
    for bad in (None, {}, [], "x", {**on, "v": 2}, {**on, "entries": [1]}, {**on, "entries": {"x": {}}}, {**on, "entries": {"x": {"votes": [{}], "settled": None, "build": "1"}}}, {**on, "notes": {k: "x" for k in on["notes"]} or 3}, {**on, "rows": None}, {**on, "following": {}}, {**on, "following": {**on["following"], "gone": -1}}, {k: v for k, v in on.items() if k != "notes"}):
        y, r = W.look(bad, close(low, 97, {}), game(low), 11)
        eq([len(y["rows"]), y["following"], r["today"]], [1, None, None], str(bad)[:60])
    # nor does anything damaged inside break it, whatever is left
    two = play_on(1, {}, 97, obeys=False)[2]  # the next one asks what to try
    for bad in (*({**two, "rows": [r] * 2} for r in ({"ctx0": "x"}, {**two["rows"][0], "ctx0": {"goal": {}}}, {**two["rows"][0], "id": 3, "perf": "x"}, {})),
                *({**two, "notes": n} for n in ({k: "x" for k in on["notes"]}, {G.key_of(G.context(two["rows"][0])): {"build": "1", "keys": "x", "seen": 3, "hints": "x"}}))):
        y, r = W.look(bad, close(TOP, 97, {}), game(TOP), 11)
        eq([r["writes"], W.read(saved(y))], [[], True])


class Real:
    """main.py's own _learn_from, in the isolated bench, on a made-up game: only what it reads and where it keeps it are ours. What this
    simulation says it leaves out (the check of the first step, and its way back) is taken away after each session."""

    def __init__(self):
        import test_device as D
        self.m, self.kept, self.said, self.values, self.goal = D.import_main(), {}, None, TOP, "equilibrado"
        m = self.m
        key = lambda goal, fps, ctx: json.dumps([goal, fps, ctx])  # noqa: E731

        def update(appid, goal, fn, fps=None, ctx=None, owner=None, opened=None):
            gt = self.kept.setdefault(key(goal, fps, ctx), {})
            out = fn(gt)
            for k in ("check", "checked", "raised", "lowered", "spent", "floor", "cpu_limited", "no_raise", "note"):
                gt.pop(k, None)
            return out
        rows = sorted((r for r in ROWS), key=lambda r: W.optimal.COST_ORDER.index(r["category"]))

        def get(appid, goal, fps=None, ctx=None, raw=False, kept=None):
            assert kept is None, "nobody says here what there was as it was opened"
            return self.kept.get(key(goal, fps, ctx), {})
        ours = {"_tune_get": get, "_update_tune": update, "_load_overrides": lambda a: {}, "_tdp_step": lambda: 2,
                "_load_profile": lambda a: {"presets": {self.goal: {"files": [{"file": FILES[k], "key": k, "value": v} for k, v in self.values.items()]}}}, "_generates": lambda *a, **k: False,
                "_optimal_table": lambda a, goal, *x: {"rows": [{"key": r["key"], "category": r["category"], "also": r.get("also"), "optimal": "3" if x else self.values[r["key"]]} for r in rows],
                                                       "scales": {k: r["scale"] for r in rows for k in (r["key"], *(r.get("also") or []))}}}
        self.was = {k: getattr(m, k) for k in ours}
        for k, f in ours.items():
            setattr(m, k, f)
        self.detect, self.decide = m.device.detect, m.learn.decide
        m.device.detect = lambda: {"known": True, "tdp_range": (7, 30)}

        def decide(kinds, ctx):
            self.said = self.decide(kinds, ctx)
            return self.said
        m.learn.decide = decide
        self.plugin = m.Plugin.__new__(m.Plugin)

        async def notice(appid, data):
            self.told = data
        self.plugin._notice = notice

    def session(self, rec, values, goal):
        self.said, self.told, self.values, self.goal = None, None, values, goal
        rec = copy.deepcopy(rec)
        if rec.get("opt") and ((rec.get("ev") or {}).get("graphics") or {}).get("ok"):  # (as its caller asks)
            asyncio.run(self.plugin._learn_from(1, rec))
        d = self.said
        return None if d and d["kind"] in ("gfx", "power") and self.told is None else d  # (decided, and held back: it wasn't sure of the resolution)

    def leave(self):
        for k, f in self.was.items():
            setattr(self.m, k, f)
        self.m.device.detect, self.m.learn.decide = self.detect, self.decide


@test
def todays_answer_is_the_plugins_own():
    """The same sessions through main.py's real _learn_from: whatever block 06 has going on, what's said of today is what it says."""
    rnd, seen_kinds = random.Random(11), set()
    for _ in range(60):
        real, seen, values, build, plug, goals = Real(), None, dict(TOP), "1", False, rnd.sample(["bateria", "equilibrado", "calidad"], 2)
        goal, gpu = goals[0], rnd.choice([97, 50, 80, 95])
        try:
            for i in range(16):
                if rnd.random() < 0.15:
                    gpu = rnd.choice([97, 50, 80, 95])
                plug = plug != (rnd.random() < 0.2)
                goal = rnd.choice(goals) if rnd.random() < 0.2 else goal
                build = rnd.choice("12") if rnd.random() < 0.1 else build
                w, base = {97: (10, rnd.choice([40, 50])), 50: (10, 62), 80: (10, 62), 95: (rnd.choice([14.9, 11.9]), 50)}[gpu]
                rec = close(values, gpu, {S: 1.0, R: 5.0}, w=w, base=base, goal=goal, plug=plug, build=build, limit=12 if w == 11.9 else 15, size=rnd.choice([[1920, 1080]] * 5 + [None]))
                odd = rnd.random()
                if odd < 0.08:
                    rec["ctx1"] = {**rec["ctx1"], "plugged": not plug}
                elif odd < 0.14:
                    rec["ev"] = {**rec["ev"], rnd.choice(["graphics", "power"]): {"ok": False}}
                elif odd < 0.18:
                    rec["ctx0"] = rec["ctx1"] = {**rec["ctx0"], "gfx": {**rec["ctx0"]["gfx"], "state": "unknown"}}
                want = real.session(rec, values, goal)
                seen, r = W.look(saved(seen), rec, game(values, goal), i * DAY)
                eq([r["today"], r["writes"]], [want, []], f"{i} {goal} {gpu} {plug} {build}")
                seen_kinds.add((want or {}).get("kind"))
                if want and want["kind"] == "gfx" and rnd.random() < 0.6:
                    values = moved(values, want["key"], max(want["steps"], -int(values[want["key"]])))
                elif rnd.random() < 0.05:
                    values = moved(TOP, rnd.choice([S, R]), -1)
        finally:
            real.leave()
    assert seen_kinds >= {None, "gfx", "power", "settled"}, seen_kinds


@test
def an_update_starts_over_in_both():
    for builds in ("121", "1212", "1122", "11211"):
        real, seen = Real(), None
        try:
            for i, b in enumerate(builds):
                rec = close(TOP, 97, {}, build=b)
                want = real.session(rec, TOP, "equilibrado")
                seen, r = W.look(seen, rec, game(TOP), i)
                eq([r["today"], bool(r["offer"])], [want, bool(want)], f"{builds} {i}")
        finally:
            real.leave()


@test
def each_way_of_playing_has_its_own_votes():
    def run(*how, **k):
        seen, out = None, []
        for h in how:
            rec = close(TOP, h.pop("gpu", 97), {}, **{**k, **h})
            seen, r = W.look(seen, rec, game(TOP, h.get("goal", "equilibrado")), len(out))
            out.append([r["today"] and r["today"]["kind"], bool(r["offer"])])
        return out
    on, off = {"plug": True}, {"plug": False}
    eq(run(dict(off), dict(on), dict(on), dict(off)), [[None, False], [None, False], ["gfx", True], ["gfx", True]])
    fine = {"gpu": 80, "base": 62}
    eq([x[0] for x in run(*[dict(fine) for _ in range(3)], {**fine, **on}, dict(fine))], [None, None, "settled", None, None], "settled once")
    eq(run({"build": "1"}, {"build": "2"}, {"build": "1"}), [[None, False]] * 3, "an update starts over")
    seen = None
    for _ in range(2):
        seen, r = W.look(seen, close(TOP, 95, {}, w=11.9, limit=12), game(TOP), 0)
    eq([r["today"], r["offer"]], [{"kind": "power", "watts": 14}, None], "the session's own limit")


@test
def not_knowing_the_graphics_it_agrees_with_none():
    seen = None
    for i in range(3):
        rec = close(TOP, 97, {})
        for k in ("ctx0", "ctx1"):
            rec[k] = {**rec[k], "gfx": {**rec[k]["gfx"], "state": "unknown"}}
        seen, r = W.look(seen, rec, game(TOP), i)
        eq([r["kind"], r["today"], r["offer"]], ["gpu", None, None])


@test
def it_looks_back_only_so_far():
    rs, _, seen = play_on(W.KEEP + 5, {}, 80, base=62)
    eq([len(seen["rows"]), len(seen["known"]) == W.KEEP + 5, max(len(e["votes"]) for e in seen["entries"].values())], [W.KEEP, True, W.VOTES])


@test
def an_offer_isnt_for_other_values_in_the_file():
    seen = play_on(2, {}, 97, obeys=False)[2]
    other = moved(TOP, T, -1)
    eq(W.look(seen, close(TOP, 97, {}), game(other), 9)[0]["following"], None, "played as it was, and changed before it closed")


@test
def the_table_is_the_one_learn_takes():
    eq([r["key"] for r in W.table(ROWS, TOP)][:2], [S, R], "the most expensive first")
    eq([(r["lowest"], r["highest"]) for r in W.table(ROWS[:1], {**TOP, S: "0"}) + W.table(ROWS[:1], {**TOP, S: "3"})], [(True, False), (False, True)])
    eq([W.table(ROWS[:1], TOP, [S]), W.table(ROWS[:1], {}), W.table([{**ROWS[0], "scale": None}], TOP), W.table([{**ROWS[0], "category": None}], TOP)], [[]] * 4)


@test
def many_games_in_figures():
    worlds = {"shadows for nothing": ({S: 0.0, R: 5.0}, 97, {}), "all of it gives": ({S: 4.0, R: 4.0}, 97, {}), "short of watts": ({}, 95, {"w": 14.9}), "room to spare": ({}, 50, {"base": 62, "values": {**TOP, S: "1"}}), "fine as it is": ({}, 80, {"base": 62})}
    every = {}
    for name, (costs, gpu, k) in worlds.items():
        rs, _, seen = play_on(10, costs, gpu, **k)
        every[name] = W.summary(rs)
        eq([every[name]["writes"], every[name]["sessions"]], [0, 10], name)
        for n in seen["notes"].values():
            eq([n["keys"], n["seen"]], [{}, {}], "watching never knows for sure")
    eq([every[n]["beside"].get("same", 0) > 0 for n in worlds], [True, True, False, True, False])
    eq(every["fine as it is"]["beside"], {"none": 10})
    eq(set(every["short of watts"]["beside"]), {"none", "only_today"})
    if "-v" in sys.argv:
        print(json.dumps(every, indent=1))


R2, SHORT, SPARE = "Reflections2", {"gpu": 97}, {"gpu": 50, "base": 62}
SWAP = [{**r, "key": R2, "also": [R]} if r["key"] == R else r for r in ROWS]  # the same two, named by the other one
HALVES = [r if r["key"] != R else {**r, "also": []} for r in ROWS] + [{"key": R2, "category": "effects", "scale": FOUR, "also": [R]}]  # and one of whose rows doesn't say it


def twice(values, how, **k):
    """Two sessions alike → (noted, the last report)"""
    seen = None
    for i in range(2):
        seen, r = W.look(saved(seen), close(values, how["gpu"], {}, **{x: y for x, y in how.items() if x != "gpu"}), game(values, **k), i * 3600)
    return seen, r


def tried(r):
    return r["offer"] and r["offer"]["moves"], r["no_offer"]


@contextlib.contextmanager
def trying_the_games():
    """As it was, the negative control: what the game writes was tried like any other"""
    real, W.linked = W.linked, lambda rows, r: set()
    try:
        yield
    finally:
        W.linked = real


@test
def what_the_game_writes_isnt_tried():
    """Optimize doesn't write it (docs/design/b06/APPLIED.md): there'd be no change to look at. What else there is, is tried as if it were the player's; with nothing else, it's said why. What today's learning says isn't touched by it. NEGATIVE CONTROL: as it was"""
    for how, sign, end in ((SHORT, -1, "0"), (SPARE, 1, "3")):
        for v in ("1", "2"):
            values = {**TOP, S: v, R: "2", R2: "2"}
            to = str(int(v) + sign)
            eq(tried(twice(values, how)[1])[0], {S: to} if sign < 0 else {R: "3", R2: "3"}, "CONTROL: nobody's")
            a, b = twice(values, how, by_the_game=[S])[1], twice(values, how, fixed=[S])[1]
            eq([tried(a), a["offer"]], [({R: str(2 + sign), R2: str(2 + sign)}, None), b["offer"]], (how, v))
            alone = {"fixed": [R, R2, T], "by_the_game": [S]}
            r = twice(values, how, **alone)[1]
            eq([tried(r), r["following"]], [(None, "the_games"), None], (how, v))
            with trying_the_games():
                old = twice(values, how, **alone)[1]
            eq([tried(old), old["today"]], [({S: to}, None), r["today"]], (how, v))
            for theirs in ({"fixed": [S, R, R2, T]}, {"hidden": [S]}):
                eq(tried(twice(values, how, **{**alone, **theirs})[1]), (None, "nothing_to_try"), "left out by the player, or the menu, already")
        values = {**TOP, S: end}
        eq(tried(twice(values, how, fixed=[R, R2, T], by_the_game=[S])[1]), (None, "nothing_to_try"), "it couldn't go that way, whoever writes it")
    # (by what the file has, and not by what Optimize would write)
    eq(tried(twice({**TOP, S: "0"}, SHORT, fixed=[R, R2, T], by_the_game=[S], writes={S: "3"})[1]), (None, "nothing_to_try"))


@test
def nor_what_goes_with_it():
    """By either of the two, whichever names the other, and also if it's another row that says that they go together"""
    for table in (ROWS, SWAP, HALVES):
        for how, sign, v in ((SHORT, -1, {**TOP, S: "0"}), (SPARE, 1, {**TOP, S: "3", R: "2", R2: "2"})):
            for theirs in ([R], [R2], [R, R2]):
                more = {"rows": table, "fixed": [T], "by_the_game": theirs}
                eq(tried(twice(v, how, **more)[1]), (None, "the_games"), (theirs, sign))
                with trying_the_games():
                    assert twice(v, how, **more)[1]["offer"], (theirs, sign)
                r = twice({**v, S: "2"}, how, **more)[1]
                eq(tried(r)[0], {S: str(2 + sign)}, "the other one is tried")


@test
def the_game_takes_what_was_being_tried():
    """Offered: it's gone, and a change that the game made isn't taken for an accepted one. Applied: it ends there, nothing is concluded nor learned of it, and going back isn't offered, for Optimize wouldn't write it. By either of a pair, whatever the file has by then"""
    for first, keys in ((TOP, [S]), ({**TOP, S: "0"}, [R, R2])):
        offered, r = twice(first, SHORT)
        eq([r["following"], list(r["offer"]["moves"])], ["offered", keys])
        low = {**first, **r["offer"]["moves"]}
        on, r = W.look(saved(offered), close(low, 97, {}), game(low), 7200)
        on, r = W.look(on, close(low, 97, {}), game(low), 3 * 3600)
        eq([r["following"], len(on["following"]["sides"][1])], ["applied", 2], "CONTROL, and the limit: with nobody saying that the game writes it, it's followed")
        for theirs in (*([k] for k in keys), keys):
            for now in (first, low):
                y, r = W.look(saved(offered), close(now, 97, {}), game(now, by_the_game=theirs), 7200)
                eq([r["concluded"], y["notes"]], [None, offered["notes"]], theirs)
                assert not y["following"] or not set(y["following"]["exp"]["keys"]) & {*keys}, theirs
            for now in (low, first, {k: v for k, v in low.items() if k != keys[0]}):
                for later in (4 * 3600, 15 * DAY):  # its time up too
                    for copy_ in (False, True):
                        rec = close(now, 97, {})
                        y, r = W.look(saved(on), kept(rec) if copy_ else rec, game(now, by_the_game=theirs), later)
                        eq([r["concluded"], y["notes"]], [{"why": "the_games", "result": None, "hint": None, "offers": []}, on["notes"]], (theirs, later, copy_))
                        assert not y["following"] or not set(y["following"]["exp"]["keys"]) & {*keys}, theirs
                        eq([W.read(saved(y)), r["writes"]], [True, []])
            y, r = W.look(saved(on), close(low, 97, {}), game(low, by_the_game=theirs, fixed=theirs), 4 * 3600)
            eq(r["concluded"]["why"], "edited", "the player's too: it's theirs")
        y, r = W.look(saved(on), close(low, 97, {}), game(low, by_the_game=[T]), 4 * 3600)
        eq(r["concluded"]["why"], "three_after", "another one isn't its: it goes on to its end")
        assert r["concluded"]["offers"]
        # the file can't be read, and what's written by the game isn't told: as ever, it waits
        y, r = W.look(saved(on), close(low, 97, {}), game({}, rows=[]), 4 * 3600)
        eq([r["concluded"], r["following"]], [None, "applied"])
        for g in (game({}, rows=[], by_the_game=[keys[0]]), game({}, by_the_game=[keys[0]])):
            eq(W.look(saved(on), close(low, 97, {}), g, 4 * 3600)[1]["concluded"], {"why": "the_games", "result": None, "hint": None, "offers": []}, "told, it ends there too")
    # one that goes with it only by another row: it wouldn't be tried by now, nor is it gone on with
    v, seen = {**TOP, S: "0"}, None
    for i, now in enumerate((v, v, {**v, R: "2"})):
        seen, r = W.look(saved(seen), close(now, 97, {}), game(now, rows=HALVES, fixed=[T]), i * 3600)
    eq([r["following"], seen["following"]["exp"]["keys"]], ["applied", [R]])
    for theirs, why in (([R2], "the_games"), ([T], None)):
        r = W.look(saved(seen), close(now, 97, {}), game(now, rows=HALVES, fixed=[T], by_the_game=theirs), 3 * 3600)[1]
        eq(r["concluded"] and r["concluded"]["why"], why, theirs)


@test
def one_that_waits_from_another_installation():
    """Its change is in the file, and going back isn't offered with the game writing it by now; back on its own, it ends"""
    a, b = "a" * 32, "b" * 32
    seen, low = None, {**TOP, S: "2"}
    for i, v in enumerate((TOP, TOP, low)):
        seen, r = W.look(saved(seen), at([close(v, 97, {})], a)[0], game(v, mark=a), i)
    eq(r["following"], "applied")
    for theirs, backs in (([], True), ([S], False), ([R], True)):
        g = game(low, mark=b, by_the_game=theirs)
        s, r = W.look(saved(seen), at([close(low, 97, {})], b)[0], g, 3)
        eq([r["concluded"]["why"], bool(r["concluded"]["offers"]), "aside" in r, len(s["aside"])], ["another_install", backs, backs, 1], theirs)
        s, r = W.look(saved(s), at([close(low, 97, {})], a)[0], game(low, mark=a, by_the_game=theirs), 4)
        eq(r["concluded"] and [r["concluded"]["why"], r["concluded"]["offers"]], None if backs else ["the_games", []], theirs)


@test
def whats_decided_isnt_whats_written():
    """Today's learning takes back a raise of what the game writes by now, as the plugin does: that's said as it is, and that it wouldn't get to the file, apart"""
    v = {**TOP, S: "0", R: "2", R2: "2"}
    for theirs in ([], [R], [R2], [R, R2], [T]):
        r = twice(v, SHORT, fixed=[S], by_the_game=theirs, limits={**LIMITS, "last_raised": R, "undo_first": "gfx"})[1]
        eq([r["today"].get("undo_raise"), r["today_moves"], r.get("not_written"), r["writes"]], [True, {R: "1", R2: "1"}, [k for k in theirs if k != T] or None, []], theirs)


@test
def nobody_calls_it_and_it_touches_nothing():
    src = (ROOT / "py_modules" / "advisor" / "watching.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"copy", "json", "evidence", "experiment", "gains", "identity", "learn", "optimal"})
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open" for n in ast.walk(ast.parse(src)))
    assert not any("import watching" in p.read_text() or "watching," in p.read_text() for p in [ROOT / "main.py", *(ROOT / "py_modules" / "advisor").glob("*.py")] if p.name != "watching.py")


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, e)
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
