"""Whose each vote and each look is, and whether what a decision went by proves anything (advisor/support.py, docs/design/b06/SUPPORT.md): on made-up sessions, votes and decisions, said as
docs/design/b06/DECISION.md has it. Pure: no game, no backend.  Usage: python3 tests/test_support.py"""
import ast
import copy
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import evidence, identity as I, origin as O, support as P  # noqa: E402

TESTS, N = [], itertools.count(1)
MARK, THEIRS = I.new_mark(), I.new_mark()
FILE = "{user}/a.ini"
PLACES = {"A/b": [[FILE, "A/b"]], "A/c": [[FILE, "A/c"]]}
WAY = "equilibrado@=60|own|1920x1080|bat"
ME = O.who("1", WAY, "rog_ally_x")
NEW = O.who("1", WAY, "generic", MARK)


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def saved(x):
    return json.loads(json.dumps(x))


def session(fps=48, w=ME, limit=15, target=60, version="1", gfx="3", other="1", launch=None, part=1, doubt=None, plugged=False, sid=None, installed=None) -> dict:
    """A session's row, as the history has it. gfx: the setting that's tried, as it was played; other: another one of the game's."""
    n = next(N)
    c = {"goal": "equilibrado", "target": target, "fps_limit": {"value": target, "source": "confirmed"}, "plugged": plugged, "power": {"source": "steam", "limit": limit, "pending": False},
         "gfx": {"state": "confirmed", "print": gfx, "at_goal": True}, "where": {"device": w["device"], "screen": "own", "size": [1920, 1080]}, "version": version}
    c["gfx"]["print"] = I.hashlib.sha256(f"{gfx} {other}".encode()).hexdigest()[:16]
    c["whole"] = I.graphics([{"file": FILE, "key": k, "name": k, "value": v, "mine": True} for k, v in (("A/b", gfx), ("A/c", other))])
    sid = sid or f"s{n:06d}"
    i = {"sid": sid, "launch": launch or f"l{n}", "part": part, "doubt": doubt}
    if w["device"] == "generic" and (installed or w["mark"]):
        i["install"] = I.sealed(installed or w["mark"], sid)
    return {"at": f"2026-01-{1 + n // 1440 % 28:02d} {n // 60 % 24:02d}:{n % 60:02d}", "min": 12, "fps": fps, "low": fps - 3, "w": 9.0, "gpu": 80 if fps == 60 else 97, "opt": "equilibrado", "perf": {"state": "met" if fps >= target else "below", "fps": fps, "low": fps - 3}, "target": target, "limit": limit, "build": version, "v0": version, "goal": "equilibrado",
            "id": i, "ctx0": c, "ctx1": copy.deepcopy(c)}


def vote(row, kind="gpu") -> dict:
    return {"kind": kind, "fps": row["fps"], "power": True, "as": evidence.same_config(row)}


NOTHING = {"kind": None, "decided": [], "moved": [], "watts": None, "taken": None, "voted": False, "votes": [], "check": None, "dropped": None, "unsettled": False, "forgot": [], "estimate": None}
GOES_BY = {"gfx": 2, "power": 2, "settled": 3}


class Life:
    """An entry of tune.json as main.py's step() leaves its votes and its check, and what it says of it; with the notes of whose they are apart, going out as JSON and back."""

    def __init__(self, w=ME, notes=None, entry=None):
        self.w, self.entry, self.notes, self.rows, self.said, self.judged = w, entry or {}, notes or {}, [], [], []

    def over(self, row, does, kept=30):
        """A session ends: does(entry, said) changes the entry as main.py would."""
        was, now, said = saved(self.entry), saved(self.entry), saved(NOTHING)
        v = evidence.version(row)
        if now.get("build") and v != now["build"]:
            said["dropped"] = "version" if now.get("check") else None
            now["votes"] = []
            now.pop("check", None)
        now["build"] = v
        does(now, said)
        self.rows = [*self.rows, row][-kept:]
        given = [saved(x) for x in (self.notes, was, now, said, self.w, row, self.rows)]
        j = P.judged(*[saved(x) for x in (self.notes, was, said, self.w, row, self.rows, PLACES)])
        self.notes = saved(P.counted(self.notes, was, now, said, self.w, row))
        eq(given[1:4], [was, now, said], "what it's given isn't changed")
        self.entry = now
        self.said.append(said)
        self.judged.append(j)
        return j

    def votes(self, row, decides=None, kind="gpu", check=None):
        """It votes, and it may decide something with the last ones like it."""
        def does(now, said):
            v = vote(row, kind)
            now["votes"] = [*(now.get("votes") or []), v][-8:]
            said["voted"] = True
            if decides:
                like = [i for i, x in enumerate(reversed(now["votes"])) if x["as"] == v["as"]][:GOES_BY[decides]]
                said.update(kind=decides, votes=[{"ago": i, "vote": now["votes"][-1 - i]} for i in like])
                if decides != "settled":
                    base = round(sum(x["vote"]["fps"] for x in said["votes"]) / len(like), 1)
                    now["votes"] = []
                    if check:
                        now["gfx"] = {**(now.get("gfx") or {}), "A/b": "2"}
                        now["check"] = {"key": "A/b", "also": [], "before": "3", "base": base, "target": row["target"], "limit": row["limit"], "after": []}
                        said["check"] = {"event": "started", **{k: now["check"][k] for k in ("key", "also", "before", "base", "after")}, "used": []}
        return self.over(row, saved_said(does))

    def looks(self, row, comes_to=None):
        """It's played with the step that's being checked, and that may end it: passed or failed."""
        def does(now, said):
            ck = now["check"]
            ck["after"] = [*ck["after"], row["fps"]]
            seen = [n for n, f in enumerate(ck["after"]) if f is not None][-2:] if comes_to else []
            said["check"] = {"event": comes_to or "looked", **{k: ck[k] for k in ("key", "also", "before", "base", "after")}, "used": [len(ck["after"]) - 1 - n for n in seen]}
            if comes_to:
                said["kind"] = {"passed": "checked", "failed": "undo"}[comes_to]
                now.pop("check")
                now["votes"] = []
        return self.over(row, saved_said(does))

    def quiet(self, row):
        """It wasn't played optimized: it's in the history, and says nothing to who learns."""
        return self.over({k: v for k, v in row.items() if k != "opt"}, lambda now, said: None)

    def sids(self, what="votes") -> list:
        return [n and n["sid"] for n in self.notes.get(what) or []]


def saved_said(does):
    def f(now, said):
        does(now, said)
        said.update(saved(said))
    return f


def states(j) -> list:
    return [x["state"] for x in j["supports"]]


def of(*rows) -> list:
    return [r["id"]["sid"] for r in rows]


# ---------------------------------------------------------------- whose each one is

@test
def each_vote_has_its_session():
    a = Life()
    s = [session(fps) for fps in (48, 48, 47)]
    for r in s:
        a.votes(r)
    eq([a.sids(), len(a.entry["votes"])], [of(*s), 3])
    a.quiet(session())  # one that says nothing doesn't move them
    eq(a.sids(), of(*s))
    last = session()
    j = a.votes(last, "gfx")
    eq([j, a.notes], [{"credited": True, "together": True, "supports": [{"what": "vote", "ago": 0, "state": "proved"}, {"what": "vote", "ago": 1, "state": "proved"}]}, {}], "it went by its own and the last one, and they're gone")


@test
def eight_alike_and_cut():
    """The list says nothing of which one went: it's told by who says whether the session was counted."""
    a, s = Life(), [session(60) for _ in range(12)]
    for n, r in enumerate(s):
        a.votes(r, kind="ok")
        eq(a.sids(), of(*s[max(0, n - 7):n + 1]), str(n))
    was = saved(a.entry["votes"])
    a.quiet(session(60))
    eq([a.entry["votes"] == was, a.sids()], [True, of(*s[4:])], "it wasn't counted, and the list is the same")
    late = session(60, doubt="unseen")
    a.votes(late, kind="ok")
    eq([a.entry["votes"] == was, a.sids()], [True, [*of(*s[5:]), None]], "counted, and nobody's")
    # with nobody saying whether it was, a full list all alike can't be told
    e = a.entry
    for said in (None, {}, {"voted": "yes"}, {"votes": []}):
        eq(P.counted(a.notes, e, e, said, ME, s[0]), {"votes": [None] * 8}, str(said))
    short = {"votes": e["votes"][:3]}
    eq(P.counted({"votes": a.notes["votes"][:3]}, short, short, None, ME, s[0]), {"votes": a.notes["votes"][:3]}, "and one with room is as it was")


@test
def changed_by_somebody_else():
    """An older version, or by hand: what isn't how it'd be is nobody's."""
    a, s = Life(), [session(f) for f in (48, 47, 46)]
    for r in s:
        a.votes(r)
    e, n = saved(a.entry), saved(a.notes)
    v = e["votes"]
    for votes in (v[:2], [v[1], v[0], v[2]], [*v, v[0], v[1]], [{**v[0], "fps": 1}, *v[1:]], []):
        new = session(45)
        now = {**e, "votes": [*votes, vote(new)]}
        out = P.counted(n, e, now, {**NOTHING, "voted": True}, ME, new)
        eq(out.get("votes"), [None] * len(now["votes"]), f"{len(votes)}")
    # changed in between: the notes are there, and each one says which vote it's of
    b = Life(entry={**e, "votes": [v[0], {**v[1], "fps": 1}, v[2]]}, notes=n)
    b.rows = list(s)
    j = b.votes(session(46), "gfx")
    eq([j["credited"], states(j)], [True, ["proved", "proved"]], "the last one is still the one that was noted")
    for votes, state in (([v[0], v[2], v[1]], "invalid"), ([v[0], v[1], {**v[2], "fps": 48}], "invalid"), ([v[0], v[1]], "missing"), ([*v, v[2]], "missing")):
        b = Life(entry={**e, "votes": votes}, notes=n)
        b.rows = list(s)
        j = b.votes(session(46), "gfx")
        eq([j["credited"], states(j)], [False, ["proved", state]], str(len(votes)))
    for bad in (None, 3, "x", [], {"votes": 3}, {"votes": [None] * 3}, {"votes": ["x", 1, {}]}, {"votes": n["votes"][:2]}, {"votes": [{**x, "sid": "other"} for x in n["votes"]]}, {"votes": [{**x, "of": "other"} for x in n["votes"]]}):
        b = Life(entry=e, notes=bad)
        b.rows = list(s)
        eq(b.votes(session(46), "gfx")["credited"], False, str(bad)[:40])


# ---------------------------------------------------------------- what a decision goes by

@test
def two_votes_and_three_to_settle():
    for kind, need in GOES_BY.items():
        a, says = Life(), "ok" if kind == "settled" else "gpu"
        for _ in range(need - 1):
            eq(a.votes(session(), kind=says), {"credited": False, "together": False, "supports": []}, "it decides nothing")
        j = a.votes(session(), kind, kind=says)
        eq([j["credited"], states(j)], [True, ["proved"] * need], kind)
        # one fewer than it goes by, one more, another order, without its own, or one said not to have voted
        said, was, row = saved(a.said[-1]), {"votes": [vote(r, says) for r in a.rows[:-1]], "build": "1"}, a.rows[-1]
        notes = {"votes": [P._note(ME, "vote", vote(r, says), r["id"]["sid"]) for r in a.rows[:-1]]}
        ask = lambda **k: P.judged(notes, was, {**said, **k}, ME, row, a.rows)  # noqa: E731
        eq(ask()["credited"], True)
        v = said["votes"]
        # one that went before a nearer one that's just like it, though all of them are proved
        more = session(47)
        was2, notes2 = {**was, "votes": [*was["votes"], vote(more, says)]}, {"votes": [*notes["votes"], P._note(ME, "vote", vote(more, says), more["id"]["sid"])]}
        skips = {**said, "votes": [v[0], *({**x, "ago": x["ago"] + 1} for x in v[1:])]}
        j = P.judged(notes2, was2, skips, ME, row, [*a.rows[:-1], more, row])
        eq([j["credited"], set(states(j))], [False, {"proved"}], "it left one out")
        for name, k in {"fewer": {"votes": v[:-1]}, "none": {"votes": []}, "another order": {"votes": v[::-1]}, "one twice": {"votes": [*v[:-1], v[0]]}, "more": {"votes": [*v, v[-1]]}, "not its own": {"votes": v[1:]}, "didn't vote": {"voted": False}, "no word": {"voted": None}, "no kind": {"kind": None},
                        "said nothing": {"kind": "cant_reach"}, "a wrong place": {"votes": [v[0], *({**x, "ago": 99} for x in v[1:])]}, "no place": {"votes": [v[0], *({**x, "ago": None} for x in v[1:])]}, "yes and no": {"votes": [v[0], *({**x, "ago": True} for x in v[1:])]},
                        "another vote": {"votes": [v[0], *({**x, "vote": {**x["vote"], "fps": 1}} for x in v[1:])]}, "its own another": {"votes": [{"ago": 0, "vote": {**v[0]["vote"], "fps": 1}}, *v[1:]]}, "a check": {"kind": "undo"}}.items():
            eq(ask(**k)["credited"], False, f"{kind} {name}")


@test
def votes_in_between():
    """It goes by the ones played just like it, wherever they are."""
    a = Life()
    a.votes(session(limit=15), kind="ok")
    a.votes(session(limit=15), kind="ok")
    a.votes(session(limit=17, doubt="unseen"), kind="ok")
    j = a.votes(session(limit=15), "settled", kind="ok")
    eq([j["credited"], [x["ago"] for x in j["supports"]]], [True, [0, 2, 3]], "the one that isn't known has nothing to do with it")
    a.votes(session(limit=17), kind="ok")
    j = a.votes(session(limit=17), "settled", kind="ok")
    eq([j["credited"], states(j)], [False, ["proved", "proved", "missing"]])


@test
def a_check_and_where_it_comes_from():
    def life(*step, w=ME):
        a = Life(w)
        for n, r in enumerate(step):
            a.votes(r, "gfx" if n else None, check=n)
        return a
    for event, kind in (("passed", "checked"), ("failed", "undo")):
        a = life(s1 := session(48), s2 := session(47))
        eq([a.sids("step"), a.notes.get("votes"), a.entry["check"]["base"]], [of(s2, s1), None, 47.5], "the votes are gone, and whose the step is stays")
        l1, l2 = (session(f, gfx="2") for f in ((50, 51) if event == "passed" else (48, 49)))
        eq([a.looks(l1), a.sids("after")], [{"credited": False, "together": False, "supports": []}, of(l1)], "one look says nothing yet")
        a.quiet(session(gfx="2"))
        j = a.looks(l2, event)
        eq([a.said[-1]["kind"], j["credited"], [(x["what"], x["ago"]) for x in j["supports"]], set(states(j)), a.notes], [kind, True, [("look", 1), ("look", 0), ("step", None), ("step", None)], {"proved"}, {}])
    # a look that isn't known, one of the step's, or its own
    for which in range(4):
        d = ["unseen" if n == which else None for n in range(4)]
        a = life(session(48, doubt=d[0]), session(48, doubt=d[1]))
        a.looks(session(50, gfx="2", doubt=d[2]))
        j = a.looks(session(50, gfx="2", doubt=d[3]), "failed")
        eq([j["credited"], sorted(set(states(j)))], [False, ["proved", "unproven"] if which == 3 else ["missing", "proved"]], str(which))
    # one that measured nothing isn't used, and the ones that are, are
    a = life(session(48), session(48))
    a.looks(session(50, gfx="2"))
    a.looks({**session(50, gfx="2"), "fps": None})
    j = a.looks(session(50, gfx="2"), "failed")
    eq([j["credited"], [x["ago"] for x in j["supports"]][:2], a.said[-1]["check"]["after"]], [True, [2, 0], [50, None, 50]])
    # said to have come to something else, or gone by others
    a = life(session(48), session(48))
    a.looks(session(50, gfx="2"))
    notes, was = saved(a.notes), saved(a.entry)
    a.looks(session(50, gfx="2"), "failed")
    said, row = a.said[-1], a.rows[-1]
    ask = lambda n=notes, e=was, k="undo", **c: P.judged(n, e, {**said, "kind": k, "check": {**said["check"], **c}}, ME, row, a.rows, PLACES)["credited"]  # noqa: E731
    eq(ask(), True)
    for name, x in {"it helped": ask(event="passed"), "only looked": ask(event="looked"), "it says it helped": ask(k="checked"), "one look": ask(used=[0]), "none": ask(used=[]), "twice the same": ask(used=[0, 0]), "not its own": ask(used=[1, 1]), "a wrong one": ask(used=[5, 0]),
                    "a word": ask(used="10"), "others": ask(after=[50, 51]), "another base": ask(base=1), "another key": ask(key="x"), "no step": ask({**notes, "step": []}), "half of it": ask({**notes, "step": notes["step"][:1]}),
                    "the same twice": ask({**notes, "step": [notes["step"][0]] * 2}), "no looks": ask({"step": notes["step"]}), "a base nobody measured": ask(e={**was, "check": {**was["check"], "base": 40.0}}, base=40.0)}.items():
        eq(x, False, name)


@test
def a_check_played_with_something_else():
    """The four sessions are of here and proved, and it isn't the step that made the difference, or nobody can tell."""
    def life(step=({}, {}), looks=({}, {}), event="failed", fps=(48, 48), places=PLACES, spoil=None, also=(), before="3"):
        a = Life()
        a.votes(session(48, **step[0]))
        second = session(48, **step[1])

        def both(now, said):
            """It votes, and the step is said to come from the two, whatever they were played with: main.py never puts together two that aren't alike."""
            v = vote(second)
            said.update(kind="gfx", voted=True, votes=[{"ago": 0, "vote": v}, {"ago": 1, "vote": now["votes"][-1]}])
            now.update(votes=[], gfx={k: "2" for k in ("A/b", *also)}, check={"key": "A/b", "also": [*also], "before": before, "base": 48.0, "target": 60, "limit": 15, "after": []})
            said["check"] = {"event": "started", **{k: now["check"][k] for k in ("key", "also", "before", "base", "after")}, "used": []}
        a.over(second, both)
        eq(None in a.sids("step"), False)
        a.looks(session(fps[0], **{"gfx": "2", **looks[0]}))
        last = session(fps[1], **{"gfx": "2", **looks[1]})
        was, notes, rows = saved(a.entry), saved(a.notes), [*a.rows, last]
        a.looks(last, event)
        if spoil:
            spoil(rows)
        return P.judged(notes, was, a.said[-1], ME, last, rows, places)
    ok = life()
    eq([ok["credited"], ok["together"]], [True, True])
    eq(life(fps=(52, 52), event="passed")["credited"], True)
    for name, k in {"the player changed another one half way": {"looks": ({}, {"other": "2"})}, "or before both": {"looks": ({"other": "2"}, {"other": "2"})}, "it was never put in": {"looks": ({"gfx": "3"}, {"gfx": "3"})},
                    "only the second time": {"looks": ({"gfx": "3"}, {})}, "another value than the step's": {"looks": ({"gfx": "1"}, {"gfx": "1"})}, "the step came from two ways of playing": {"step": ({"other": "2"}, {})}, "it was played with another before": {"step": ({"gfx": "5"}, {"gfx": "5"})}, "or with the step's already": {"step": ({"gfx": "2"}, {"gfx": "2"})}, "or from two limits": {"step": ({"limit": 25}, {})}, "or both at another": {"step": ({"limit": 25}, {"limit": 25})},
                    "nobody says where the setting is": {"places": None}, "or it's somewhere else": {"places": {"A/b": [["{user}/b.ini", "A/b"]]}}, "or only of another": {"places": {"A/c": [[FILE, "A/c"]]}}, "or it isn't said how": {"places": {"A/b": [FILE]}},
                    "it helped, and it's said it didn't": {"fps": (57, 57)}, "it didn't, and it's said it did": {"event": "passed"},
                    "nobody knows all its graphics": {"spoil": lambda rows: rows[-1]["ctx0"].pop("whole")}, "nor at the end": {"spoil": lambda rows: rows[-1]["ctx1"].pop("whole")},
                    "something nobody knows by its name is another": {"spoil": lambda rows: [x[c]["whole"].update(loose="x") for x in rows[2:] for c in ("ctx0", "ctx1")]}, "one that measured more than there is": {"spoil": lambda rows: rows[0].update(fps=10 ** 400)},
                    "they changed while it was played": {"spoil": lambda rows: rows[2]["ctx1"].update(whole=rows[0]["ctx0"]["whole"])}}.items():
        j = life(**k)
        eq([j["credited"], j["together"]], [False, False], name)
    eq(set(states(life(looks=({}, {"other": "2"})))), {"proved"}, "each of them is what it is")
    # with one that goes along: where it is has to be known too, and it's the first one that has to move
    along = {"also": ("A/c",), "looks": ({"other": "2"}, {"other": "2"})}
    eq([life(**along)["credited"], life(**along, places={"A/b": PLACES["A/b"]})["credited"], life(also=("A/c",), places={"A/b": PLACES["A/b"]})["credited"]], [True, False, False])
    eq([life(**along, step=({"gfx": "2"}, {"gfx": "2"}), before="2")["credited"], life(step=({"gfx": "2"}, {"gfx": "2"}), looks=({"other": "2"}, {"other": "2"}), places={"A/b": [[FILE, "A/c"]]})["credited"]], [False, False])


@test
def a_setting_in_two_places():
    """Unreal's groups are said twice: Optimize moves both, and the entry only names the group."""
    def life(second="2", places=None, before="3"):
        a = Life()
        what = lambda x, y: {"gfx": x, "other": y}  # noqa: E731
        a.votes(session(**what("3", before)))
        a.votes(session(**what("3", before)), "gfx", check=True)
        a.looks(session(48, **what("2", second)))
        last = session(48, **what("2", second))
        was, notes = saved(a.entry), saved(a.notes)
        a.looks(last, "failed")
        return P.judged(notes, was, a.said[-1], ME, last, a.rows, places or {"A/b": [[FILE, "A/b"], [FILE, "A/c"]]})["credited"]
    eq([life(), life(places=PLACES), life(second="1"), life(before="2")], [True, False, False, True], "both, one that nobody says, one that went somewhere else, and one that was already there")


@test
def sessions_nothing_is_learned_from():
    """A trial's, one that was cut short, warmed up or mixed: main.py doesn't go by them, and noted they prove nothing."""
    for x in ({"trial": {"id": "t"}}, {"trial": 3}, {"min": 1}, {"warm": True}, {"mixed": True}, {"fps_n": 1}):
        a = Life()
        a.votes(r := session())
        a.rows = [{**saved(r), **x}]
        j = a.votes(session(), "gfx")
        eq([j["credited"], states(j)[0]], [False, "proved"], str(x))
        assert states(j)[1] in ("unproven", "disagrees"), (x, j)
    a = Life()
    trial = {**session(), "trial": {"id": "t", "n": 1}}
    a.votes(trial)
    eq([a.sids(), states(a.votes({**session(), "trial": {"id": "t", "n": 2}}, "gfx"))], [of(trial), ["unproven", "unproven"]], "whose it is, is known")


@test
def what_was_decided_is_what_they_say():
    a = Life()
    for k in ("ok", "gpu"):
        a.votes(session(60), kind=k)
    j = a.votes(session(60), "settled", kind="ok")
    eq([j["credited"], j["together"], set(states(j))], [False, False, {"proved"}], "it only settles with three that held")


@test
def a_vote_nobody_noted_in_a_full_list():
    """A version that doesn't note lets one more in: the list is the same, and each note is one place off. The history has it, and with it it can't be told."""
    a, s = Life(), [session(60) for _ in range(8)]
    for r in s:
        a.votes(r, kind="ok")
    was, notes = saved(a.entry), saved(a.notes)
    a.rows.append(session(60, doubt="unseen"))
    last = session(60)
    j = a.votes(last, "settled", kind="ok")
    eq([j["credited"], j["together"], set(states(j))], [False, False, {"proved"}])
    b = Life(entry=was, notes=notes)
    b.rows = list(s)
    eq(b.votes(session(60), "settled", kind="ok")["credited"], True, "with none in between, it's known")
    for x in ({"gpu": "-"}, {"fps_n": 1}, {"trial": {"scene": "s", "confirmed": True}, "opt": "-"}, {"mixed": True}, {"opt": "-"}):  # (they say nothing to who learns, and didn't vote)
        b = Life(entry=was, notes=notes)
        b.rows = [*s, {k: v for k, v in {**session(60), **x}.items() if v != "-"}]  # ("-": it isn't there)
        eq(b.votes(session(60), "settled", kind="ok")["credited"], True, str(x))
    # it needn't be full: what was there goes, and another one just like it comes
    c = Life()
    c.votes(one := session(60), kind="ok")
    c.rows += [session(48), session(48), session(60, doubt="unseen")]
    c.votes(session(60), kind="ok")
    j = c.votes(session(60), "settled", kind="ok")
    eq([j["credited"], set(states(j))], [False, {"proved"}])
    # one that used all the power it had says so, though nothing read the GPU
    c, power = Life(), lambda **k: {**session(48, **k), "gpu": None, "w": 15.0}  # noqa: E731
    c.votes(power(), kind="power")
    c.rows.append(power(doubt="unseen"))
    j = c.votes(power(), "power", kind="power")
    eq([j["credited"], set(states(j))], [False, {"proved"}])
    b = Life(entry=was, notes=notes)
    b.rows = [*s, session(60, limit=17)]
    eq(b.votes(session(60), "settled", kind="ok")["credited"], True, "nor with one that was played otherwise")


@test
def a_damaged_row_in_between():
    """It can't be told whose it is. If it may be the very vote, by what can still be read of it, nobody knows whose that vote is; if it says another thing, it's nothing to do with it."""
    a = Life()
    a.votes(first := session())
    notes, was = saved(a.notes), saved(a.entry)
    last = session()
    a.votes(last, "gfx")
    said = a.said[-1]
    ask = lambda *between, before=(): P.judged(notes, was, said, ME, last, [*before, first, *between, last], PLACES)  # noqa: E731
    eq(ask()["credited"], True)
    names = ([], {}, [1], {"a": 1}, None, 3, 1.5, True, "", float("nan"))
    for sid in names:
        same, other, limit = (session(**k) for k in ({}, {"fps": 47}, {"limit": 17}))
        for r in (same, other, limit):
            r["id"]["sid"] = copy.deepcopy(sid)
        j = ask(same)
        eq([j["credited"], j["together"], set(states(j))], [False, False, {"proved"}], f"{sid!r}: it may be that one")
        eq([ask(other)["credited"], ask(limit)["credited"], ask(other, limit)["credited"]], [True] * 3, f"{sid!r}: and these aren't")
        eq(ask(before=(same,))["credited"], True, f"{sid!r}: nor one from before the first it goes by")
    for id_ in names[:-1]:
        same, other = session(), session(fps=47)
        same["id"], other["id"] = copy.deepcopy(id_), copy.deepcopy(id_)
        eq([ask(same)["credited"], ask(other)["credited"]], [False, True], f"id {id_!r}")
    # what can't be read of it isn't taken for another thing
    for name, spoil in {"no context": lambda r: r.pop("ctx0"), "a broken one": lambda r: r.update(ctx0="x"), "at its end": lambda r: r.update(ctx1=[1]), "no figures": lambda r: r.pop("fps"), "a word for them": lambda r: r.update(fps="48"), "a list": lambda r: r.update(fps=[]),
                        "broken inside": lambda r: r["ctx0"].update(gfx="x"), "nothing said of being learned from": lambda r: r.pop("opt")}.items():
        r = session()
        r["id"]["sid"] = []
        spoil(r)
        eq(ask(r)["credited"], False, name)
        if name != "nothing said of being learned from":  # (with a name nobody noted: that one says by itself that nothing was learned from it)
            r = session(doubt="unseen")
            spoil(r)
            eq(ask(r)["credited"], False, f"{name}, with its name")
    r = session(doubt="unseen")
    r["gpu"], r["perf"] = "x", None
    eq(ask(r)["credited"], False, "nor what nobody can say whether it was a vote")
    for junk in (None, 3, "x", [], [1], {}, True):
        eq([ask(junk)["credited"], ask(before=(junk,))["credited"]], [False, True], f"{junk!r} in a session's place")
    # whole ones that aren't noted go by the same rule as ever
    eq([ask(session(doubt="unseen"))["credited"], ask(session(fps=47, doubt="unseen"))["credited"]], [False, True])


def paths(x, at=()):
    """Every place there is in something."""
    yield at
    for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
        yield from paths(v, (*at, k))


def put(x, at, v):
    for k in at[:-1]:
        x = x[k]
    x[at[-1]] = copy.deepcopy(v)


def got(x, at):
    for k in at:
        x = x[k]
    return x


@test
def the_very_vote_damaged_anywhere():
    """The session of a vote that nobody noted, with something that can't be there in any one of its places: it may be that vote each time, and it's never let by. And with one more thing that can be read
    and says otherwise, it isn't, wherever the damage is."""
    a = Life()
    a.votes(first := session())
    notes, was, last = saved(a.notes), saved(a.entry), session()
    a.votes(last, "gfx")
    ask = lambda r: P.judged(notes, was, a.said[-1], ME, last, [first, r, last], PLACES)["credited"]  # noqa: E731
    wrong = {str: ("", [], {}, [1], {"a": 1}, 3, True), int: ("x", "48", [], {}, True, float("nan")), float: ("x", [], {}, True, float("nan")), bool: ("x", [], {}, 3), dict: ("x", [], [1], 3, True), list: ("x", {}, 3, [None]), type(None): ([], {}, [1], {"a": 1})}
    n = 0
    for named in (True, False, None):  # (with a name nobody noted, with something else in its place, or from before they had one)
        like = session(doubt="unseen")
        if named is None:
            like.pop("id")
        elif not named:
            like["id"]["sid"] = []
        elsewhere = {"fps": ({"fps": 47}, ("fps",)), "limit": ({"limit": 17}, ("ctx0", "power")), "charger": ({"plugged": True}, ("ctx0", "plugged")), "priority": ({}, ("ctx0", "goal"))}
        for at in [p for p in paths(like) if p]:
            for v in wrong[type(got(like, at))]:
                r = copy.deepcopy(like)
                put(r, at, v)
                eq(ask(r), False, f"{at} {v!r} {named}")
                n += 1
        for name, (k, where) in elsewhere.items():
            other = {**session(**k), "id": copy.deepcopy(like.get("id"))}
            if named is None:
                other.pop("id")
            if name == "priority":
                other["ctx0"]["goal"] = other["ctx1"]["goal"] = other["goal"] = "calidad"
            for at in [p for p in paths(other) if p and not (set(p) >= set(where)) and p[0] not in ("ctx0", "ctx1") or p[:1] == ("ctx0",) and len(p) == 2 and p[1] not in where]:
                for v in wrong[type(got(other, at))]:
                    r = copy.deepcopy(other)
                    put(r, at, v)
                    eq(ask(r), True, f"{name} {at} {v!r} {named}")
    assert n > 200
    # nothing at all where every version said something, and figures that no session gives
    for how in ("named", "nameless", "older"):
        for c in ("ctx0", "ctx1"):
            for at in ((), ("goal",), ("target",), ("fps_limit",), ("power",), ("gfx",), ("fps_limit", "source"), ("power", "source"), ("gfx", "state"), ("gfx", "print"), ("where",), ("where", "device")):
                for v in (None, {}) if at in ((), ("fps_limit",), ("power",), ("gfx",), ("where",)) else (None,):
                    if at == () and v is None and c == "ctx1":
                        continue  # (that's how it says that it couldn't be read)
                    r = session(doubt="unseen")
                    put(r, (c, *at), v)
                    r.pop("id") if how == "older" else r["id"].update(sid=[]) if how == "nameless" else None
                    eq(ask(r), False, f"{c} {at} {v!r} {how}")
        for minutes in (0, 1, 1.5, -3, 12.5):
            r = {**session(doubt="unseen"), "min": minutes}
            r.pop("id") if how == "older" else r["id"].update(sid=[]) if how == "nameless" else None
            eq(ask(r), False, f"{minutes} minutes {how}")
        for fps in (-1, float("inf"), float("-inf"), float("nan"), 10 ** 400, 1e15, True):
            r = {**session(doubt="unseen"), "fps": fps}
            r.pop("id") if how == "older" else r["id"].update(sid=[]) if how == "nameless" else None
            eq(ask(r), False, f"{fps} {how}")
    scene = {**session(doubt="unseen"), "trial": {"scene": "s", "confirmed": True}}
    eq([ask(scene), ask({**scene, "fps": None}), P._sound({**scene, "trial": {"id": "t", "n": 1}, "fps": None})], [False, False, True], "only a controlled trial may have measured nothing")
    # a word main.py doesn't use there, or a number that can't be
    for at, v in ((("goal",), "x"), (("target",), 0), (("fps_limit", "source"), "x"), (("fps_limit", "value"), -1), (("power", "source"), "x"), (("power", "limit"), 0), (("gfx", "state"), "x"), (("where", "screen"), "x"), (("where", "size"), [0, 1080]), (("where", "size"), [1])):
        for c in ("ctx0", "ctx1"):
            for old in (False, True):
                r = session(doubt="unseen")
                put(r[c], at, v)
                r.pop("id") if old else None
                eq(ask(r), False, f"{c} {at} {v!r}")
    # what it does write as something isn't known, or in a trial: they taught nothing
    r = session(doubt="unseen")
    r["ctx1"] = None
    eq([P._sound(r), ask(r)], [True, True], "the context at its close couldn't be read")
    r = {**session(doubt="unseen"), "trial": {"id": "t", "n": 1}}
    r["ctx1"]["power"]["limit"] = "moved"
    eq([P._sound(r), ask(r)], [True, True], "a trial whose limit moved")
    r["min"] = "x"
    eq([P._sound(r), ask(r)], [False, True], "and damaged, it still says whose it is")
    for x in ({"ctx0": None}, {"ctx0": None, "ctx1": None}):
        eq(P._sound({**{k: v for k, v in session().items() if k != "opt"}, **x}), True, str(x))
    eq([P._sound(x := {**session(doubt="unseen"), "ctx0": None}), ask(x)], [False, False], "learned from, with nothing said of how it was played")
    r = session(doubt="unseen")
    for c in ("ctx0", "ctx1"):
        r[c]["gfx"] = {"state": "unknown"}
    eq([P._sound(r), ask(r)], [True, True], "its graphics couldn't be read")
    # one from before there was a name, a place or a version, or any context: it says less, and it isn't damaged. main.py didn't put it with these
    for without in (("where",), ("version",), ("where", "version"), None):
        r = session()
        r.pop("id")
        for c in ("ctx0", "ctx1"):
            if without is None:
                r.pop(c)
            else:
                for k in without:
                    r[c].pop(k)
        eq(P._sound(r), True, str(without))
        assert ask(r) == (evidence.same_config(r) != a.said[-1]["votes"][0]["vote"]["as"]), without
    # taken out or said to be nothing, place by place: only where main.py itself says so when it isn't known, or it's a session that says that nothing's learned from it
    may = {("opt",), ("ctx1",), *((c, *x) for c in ("ctx0", "ctx1") for x in (("plugged",), ("version",), ("where", "screen"), ("where", "size"), ("power", "limit"), ("fps_limit", "value")))}
    for how in ("named", "nameless", "older"):
        like = session(doubt="unseen")
        like.pop("id") if how == "older" else like["id"].update(sid=[]) if how == "nameless" else None
        for at in [p for p in paths(like) if p and not isinstance(p[-1], int)]:
            for gone in (True, False):
                r = copy.deepcopy(like)
                if gone:
                    del got(r, at[:-1])[at[-1]]
                else:
                    put(r, at, None)
                if gone and at == ("id",):
                    continue  # (it's one from before, whole)
                if not ask(r):
                    continue
                assert how != "nameless", (at, gone)
                assert at in may and at != ("opt",) and not gone or gone and at in (("opt",), ("gpu",), ("v0",)) or not gone and at in (("build",), ("v0",)) or how == "older" and gone and at[1:] in (("where",), ("version",)), (how, at, gone)
    # something that's always said, and it isn't there
    for c in ("ctx0", "ctx1"):
        for at in [p for p in paths(session()[c]) if p and p[0] not in ("whole",) and p not in (("gfx", "at_goal"), ("power", "pending")) and len(p) < 3 and not isinstance(p[-1], int)]:
            r = session(doubt="unseen")
            del got(r[c], at[:-1])[at[-1]]
            eq(ask(r), False, f"{c} {at} isn't there")
        for at in (("goal",), ("target",), ("fps_limit", "source"), ("power", "source"), ("gfx", "state"), ("where", "device")):
            r = session(doubt="unseen")
            put(r[c], at, None)
            eq(ask(r), False, f"{c} {at} is never nothing")
    # who sets the limit counts: Power Control's is known by a look at whichever end, and nobody's is the one in force
    for source, limit, other, credited in (("panel", 15, 15, False), ("panel", 15, 17, False), ("steam", None, None, False)):
        def seen(x, **k):
            y = session(**k)
            for c in ("ctx0", "ctx1"):
                y[c]["power"] = {"source": source, "limit": x, "auto": False, "pending": False} if source == "panel" else {"source": source, "limit": None, "pending": False}
                y[c]["watts_on"] = 15
            return y
        b = Life()
        b.votes(one := seen(limit))
        kept, had, end = saved(b.notes), saved(b.entry), seen(limit)
        b.votes(end, "gfx")
        odd = seen(other, doubt="unseen")
        odd["ctx1"]["power"]["limit"] = limit
        odd["min"] = "x"
        eq(P.judged(kept, had, b.said[-1], ME, end, [one, end], PLACES)["credited"], True, source)
        eq(P.judged(kept, had, b.said[-1], ME, end, [one, odd, end], PLACES)["credited"], credited, f"{source} {other}")


@test
def a_step_from_a_vote_nobody_knows():
    """What wasn't credited as it was decided isn't as it's checked either: whose the step's first vote was still can't be told."""
    for extra, credited in ((None, True), ({}, False), ({"fps": 47}, True), ({"sid": []}, False), ({"sid": [], "fps": 47}, True), ({"limit": 17}, True)):
        a = Life()
        a.votes(session())
        if extra is not None:
            r = session(**{k: v for k, v in extra.items() if k != "sid"}, doubt="unseen")
            if "sid" in extra:
                r["id"]["sid"] = extra["sid"]
            a.rows.append(r)
        eq(a.votes(session(), "gfx", check=True)["credited"], credited, str(extra))
        a.rows.append(session())  # (the step wasn't put in yet: it's no vote of its)
        a.looks(session(48, gfx="2"))
        eq(a.looks(session(48, gfx="2"), "failed")["credited"], credited, f"{extra} as it ends")


@test
def names_that_arent():
    """The session that decides, and whose the step is, with something else in the place of a name: nobody's, and nothing breaks."""
    for sid in ([], {}, [1], {"a": 1}, None, 3, True, ""):
        a = Life()
        a.votes(session())
        r = session()
        r["id"]["sid"] = copy.deepcopy(sid)
        j = a.votes(r, "gfx", check=True)
        eq([j["credited"], states(j), a.sids("step")], [False, ["unproven", "proved"], [None, of(a.rows[0])[0]]], repr(sid))
        a.looks(session(48, gfx="2"))
        eq(a.looks(session(48, gfx="2"), "failed")["credited"], False, repr(sid))
        # in the notes, and as the check ends
        for what in ("step", "after"):
            b = Life()
            b.votes(session())
            b.votes(session(), "gfx", check=True)
            b.looks(session(48, gfx="2"))
            b.notes[what][0] = {**b.notes[what][0], "sid": copy.deepcopy(sid)}
            j = b.looks(session(48, gfx="2"), "failed")
            eq([j["credited"], states(j).count("missing")], [False, 1], f"{what} {sid!r}")
        b = Life()
        b.votes(session())
        b.votes(session(), "gfx", check=True)
        b.looks(session(48, gfx="2"))
        end = session(48, gfx="2")
        end["id"]["sid"] = copy.deepcopy(sid)
        eq(b.looks(end, "failed")["credited"], False, repr(sid))
        n = {"votes": [{"sid": copy.deepcopy(sid), "of": "x"}]}
        eq(P.counted(n, was := {"votes": [vote(session())]}, was, {**NOTHING}, ME, session()), {"votes": [None]}, repr(sid))


@test
def under_way_already():
    """A check that was there before anybody noted: it's never known where it comes from."""
    ck = {"key": "A/b", "also": [], "before": "3", "base": 48.0, "target": 60, "limit": 15, "after": []}
    a = Life(entry={"build": "1", "check": ck})
    a.looks(session(50, gfx="2"))
    j = a.looks(session(50, gfx="2"), "failed")
    eq([j["credited"], states(j)], [False, ["proved", "proved"]], "its looks are, and what it's measured against isn't")


# ---------------------------------------------------------------- what changes in between

@test
def each_seal_is_of_one_thing():
    a = Life()
    a.votes(s1 := session(48))
    a.votes(s2 := session(48))
    x = ["A/b", 1]
    eq(len({P._seal(ME, what, x, "s") for what in ("vote", "look", "step")}), 3, "one of a vote isn't one of a look")
    # a step that comes from a vote that was changed: that one's nobody's, and so the check
    b = Life(notes=saved(a.notes), entry=saved(a.entry))
    b.entry["votes"][-1]["power"] = False
    b.rows = [s1, s2]
    b.votes(s3 := session(48), "gfx", check=True)
    eq(b.sids("step"), [*of(s3), None])
    # a look that isn't what its session says, or at another check than the one there was
    a.votes(session(48), "gfx", check=True)
    was = saved(a.entry)
    a.looks(session(50, gfx="2", limit=17))
    eq(a.sids("after"), [None])
    notes, l = a.notes, session(50, gfx="2")
    now = {**was, "check": {**was["check"], "before": "9", "after": [50]}}
    eq(P.counted(notes, was, now, {**NOTHING, "check": {"event": "looked"}}, ME, l), {"after": [None]}, "it was changed: whose it is and where it comes from, nobody says")


@test
def the_sessions_say_otherwise_now():
    """What was noted is right, and the history isn't what it was."""
    for w, other in ((ME, {"device": "steam_deck_lcd"}), (NEW, None)):
        a = Life(w)
        a.votes(r := session(w=w))
        x = saved(r)
        if other:
            x["ctx0"]["where"].update(other)
            x["ctx1"]["where"].update(other)
        else:
            x["id"]["install"] = I.sealed(THEIRS, x["id"]["sid"])
        a.rows = [x]
        j = a.votes(session(w=w), "gfx")
        eq([j["credited"], states(j)], [False, ["proved", "elsewhere"]], w["device"])
    # the two sessions a step came from don't give what it's measured against
    a = Life()
    a.votes(session(48))
    a.votes(session(48), "gfx", check=True)
    a.looks(session(50, gfx="2"))
    a.rows[0] = {**a.rows[0], "fps": 20}
    j = a.looks(session(50, gfx="2"), "failed")
    eq([j["credited"], states(j)], [False, ["proved"] * 4], "each one's there, and they don't add up")
    # two of here, and played in two ways: they don't say the same thing twice
    a = Life()
    a.votes(session(48, limit=17))
    was, notes, row = saved(a.entry), saved(a.notes), session(48)
    j = P.judged(notes, was, {**NOTHING, "kind": "gfx", "voted": True, "votes": [{"ago": 0, "vote": vote(row)}, {"ago": 1, "vote": was["votes"][0]}]}, ME, row, [*a.rows, row])
    eq([j["credited"], states(j)], [False, ["proved", "proved"]])
    # a vote said to be another than the one there is
    a = Life()
    a.votes(session(48))
    was, notes, row = saved(a.entry), saved(a.notes), session(48)
    said = {**NOTHING, "kind": "gfx", "voted": True, "votes": [{"ago": 0, "vote": vote(row)}, {"ago": 1, "vote": {**was["votes"][0], "kind": "ok"}}]}
    eq(states(P.judged(notes, was, said, ME, row, [*a.rows, row])), ["proved", "disagrees"])


@test
def another_version():
    a = Life()
    a.votes(session())
    j = a.votes(r := session(version="2"))
    eq([a.sids(), j["credited"]], [of(r), False], "they start over")
    j = a.votes(session(version="2"), "gfx", check=True)
    eq(j["credited"], True)
    a.looks(session(gfx="2", version="2"))
    a.votes(r := session(version="3"))
    eq([a.notes, a.said[-1]["dropped"]], [{"votes": [P._note(ME, "vote", vote(r), r["id"]["sid"])]}, "version"], "and the check, with whose it was")
    # one of the old ones said to be used
    was = {"build": "2", "votes": [vote(session(version="2"))]}
    row = session(version="3")
    eq(P.judged({}, was, {**NOTHING, "kind": "gfx", "voted": True, "votes": [{"ago": 0, "vote": vote(row)}, {"ago": 1, "vote": was["votes"][0]}]}, ME, row, [row])["credited"], False)


@test
def another_target_game_place_or_console():
    """The notes under another entry's name, or taken to another console, aren't of there; and back, they are."""
    for w in (ME, NEW):
        a = Life(w)
        a.votes(session(w=w))
        a.votes(session(w=w))
        for name, x in {"target": {"way": WAY.replace("60", "45")}, "charger": {"way": WAY.replace("bat", "ac")}, "screen": {"way": WAY.replace("own", "ext")}, "game": {"game": "2"}, "a shortcut's program": {"game": "1\nprogram"}, "console": {"device": "steam_deck_lcd", "mark": None},
                        **({"installation": {"mark": THEIRS}, "no mark": {"mark": None}, "a damaged one": {"mark": "x"}} if w is NEW else {"a console nobody knows": {"device": "generic", "mark": MARK}})}.items():
            other = {**w, **x}
            b = Life(other, notes=saved(a.notes), entry=saved(a.entry))
            b.rows = list(a.rows)
            j = b.votes(session(w=other) if other["mark"] in (None, MARK, THEIRS) else session(w=w), "gfx")
            # (on another console it isn't even played like the others, and there's only its own)
            eq([j["credited"], states(j)[1:]], [False, ["invalid"] if other["device"] == w["device"] else []], f"{w['device']} {name}")
            n = saved(a.notes)["votes"][-1]
            eq(P._stands(n, other, "vote", a.entry["votes"][-1]), False, name)
        eq(a.votes(session(w=w), "gfx")["credited"], True, "it's where it was")
    # of a check too: another one with the same looks
    a = Life()
    a.votes(session())
    a.votes(session(), "gfx", check=True)
    a.looks(session(50, gfx="2"))
    for x in ({"target": 45}, {"limit": 17}, {"key": "x"}, {"before": "9"}, {"also": ["y"]}):
        b = Life(notes=saved(a.notes), entry=saved({**a.entry, "check": {**a.entry["check"], **x}}))
        b.rows = list(a.rows)
        j = b.looks(session(50, gfx="2"), "failed")
        eq([j["credited"], set(states(j)[2:]), states(j)[0]], [False, {"invalid"}, "invalid"], str(x))


@test
def a_mark_that_comes_and_goes():
    a = Life(NEW)
    a.votes(s1 := session(w=NEW))
    lost = {**NEW, "mark": None}
    a.w = lost
    a.votes(session(w=lost))
    eq(a.sids(), [s1["id"]["sid"], None], "the one there was isn't thrown away")
    a.w = NEW
    a.votes(session(w=NEW))
    eq(a.votes(session(w=NEW), "gfx")["credited"], True)
    # sealed by another installation, and it says it's this one's
    a = Life(NEW)
    a.votes(session(w=NEW, installed=THEIRS))
    eq([a.sids(), a.votes(session(w=NEW), "gfx")["credited"]], [[None], False])


@test
def loaded_again_half_way():
    """One launch in two parts is one session, and neither of them proves anything, also once it's been noted."""
    for same in (True, False):  # (with its name kept, or with another one and the same launch)
        a = Life()
        a.votes(one := session(launch="L"))
        eq(a.sids(), of(one), "it doesn't know yet")
        a.votes(session(launch="L", part=2, doubt="resumed", sid=one["id"]["sid"]) if same else session(launch="L"))
        j = a.votes(session(), "settled", kind="ok")
        eq([j["credited"], states(j)], [False, ["proved", "missing" if same else "unproven", "unproven"]], str(same))
    a = Life()
    a.votes(session())
    a.votes(session(launch="M"), "gfx", check=True)
    a.looks(session(50, gfx="2", launch="M"))  # the step's own session went on
    j = a.looks(session(50, gfx="2"), "failed")
    eq([j["credited"], states(j)], [False, ["unproven", "proved", "unproven", "proved"]])


@test
def the_same_session_twice():
    a = Life()
    r = session()
    a.votes(r)
    a.votes(r)
    a.rows = [r]
    eq([a.sids(), states(a.votes(session(), "settled", kind="ok"))], [of(r, r), ["proved", "proved", "repeated"]])
    # saved twice, it's one; saying two things, it's none
    a = Life()
    a.votes(r := session())
    a.rows.append(saved(r))
    eq(a.votes(session(), "gfx")["credited"], True)
    a = Life()
    a.votes(r := session())
    a.rows.append({**saved(r), "fps": 20, "min": 40})
    eq(states(a.votes(session(), "gfx")), ["proved", "unproven"])


@test
def it_says_another_thing():
    """The session is there and it's whole, and what's noted as its own isn't what it says."""
    a = Life()
    a.votes(r := session(48))
    for x in ({"fps": 47}, {"ctx0": {**r["ctx0"], "power": {"source": "steam", "limit": 25, "pending": False}}}, {"ctx0": {**r["ctx0"], "plugged": True}}):
        b = Life(notes=saved(a.notes), entry=saved(a.entry))
        b.rows = [{**saved(r), **x}]
        j = b.votes(session(48), "gfx")
        eq([j["credited"], states(j)[1]], [False, "disagrees"], str(x)[:30])
    # nor is one noted that doesn't say what the entry does
    b = Life()
    b.over(session(48), lambda now, said: (now.update(votes=[vote(session(47))]), said.update(voted=True)))
    eq(b.sids(), [None])
    # looks at two limits, places or versions are of no check
    for x in ({"limit": 17}, {"plugged": True}, {"target": 45}):
        a = Life()
        a.votes(session())
        a.votes(session(), "gfx", check=True)
        a.looks(session(50, gfx="2", **x))
        eq(a.looks(session(50, gfx="2"), "failed")["credited"], False, str(x))


@test
def out_of_the_history():
    """Its session is no longer kept: nobody can ask it any more. It isn't believed, nor said to be false, nor thrown away."""
    a = Life()
    a.votes(first := session(limit=15), kind="ok")
    for _ in range(4):
        a.over(session(limit=17), lambda now, said: None, kept=4)
    eq([first in a.rows, a.sids()], [False, of(first)], "it's still noted")
    was, notes = saved(a.entry), saved(a.notes)
    j = a.votes(last := session(limit=15), "gfx")
    eq(j, {"credited": False, "together": True, "supports": [{"what": "vote", "ago": 0, "state": "proved"}, {"what": "vote", "ago": 1, "state": "out_of_history"}]})
    # told apart from one nobody noted, and from one that's there and proves nothing; and with its row back, it does
    said = a.said[-1]
    eq([states(P.judged(n, was, said, ME, last, rows))[1] for n, rows in ((notes, [last]), ({}, [last]), (notes, [{**saved(first), "id": {**first["id"], "doubt": "unseen"}}, last]), (notes, [first, last]))],
       ["out_of_history", "missing", "unproven", "proved"])
    # not even its own, if it wasn't kept
    eq(P.judged(notes, was, said, ME, last, [first]), {"credited": False, "together": True, "supports": [{"what": "vote", "ago": 0, "state": "out_of_history"}, {"what": "vote", "ago": 1, "state": "proved"}]})
    for rows in ([], None, "x", [None, 3, {}]):
        eq(P.judged(notes, was, said, ME, last, rows)["credited"], False, str(rows))


@test
def a_part_out_of_the_history():
    """The first part of a launch goes out before the second, and that one says itself that it isn't whole: what's left never passes for a whole session."""
    kept = I.opened("L", None)
    second = I.opened("L", kept)
    lost = I.opened("L", {"sid": 3})  # the note there was of it was damaged
    late = I.opened("L", None, late=True)
    eq([I.whole({"id": x}) for x in (kept, second, lost, late)], [True, False, False, False])
    a = Life()
    a.votes({**session(), "id": kept})
    a.votes({**session(), "id": second})
    a.rows = a.rows[1:]
    eq(states(a.votes(session(), "settled", kind="ok")), ["proved", "missing", "unproven"])


@test
def older_sessions():
    """From before sessions had a name: they vote as ever, and are nobody's."""
    a, old = Life(), session()
    old.pop("id")
    a.votes(old)
    eq([a.sids(), states(a.votes(session(), "gfx"))], [[None], ["proved", "missing"]])
    a = Life(entry={"build": "1", "votes": [vote(session())], "kinds": ["gpu"]})
    eq(a.votes(session(), "gfx")["credited"], False)


# ---------------------------------------------------------------- nothing of it gets out, nor changes anything

@test
def nothing_of_it_in_what_goes_out():
    a = Life(NEW)
    a.votes(session(w=NEW))
    a.votes(session(w=NEW), "gfx", check=True)
    a.looks(session(50, w=NEW, gfx="2"))
    entry = {**a.entry, "watts": 15}
    told = O.decided({}, entry, [("watts",)], NEW, "s1")
    full = {**told, P.KEY: a.notes, "unspent": {"was": {"watts": 17, "origin": told["origin"]}}, "check": {**entry["check"], P.KEY: a.notes}}
    panel = {"appid": 1, "tune": {"equilibrado": full}, "list": [full, (full, 1)], "deep": {"x": [{"y": a.notes["step"], "z": a.notes["after"][0], "n": None}]}}
    out = P.bare(panel)
    text = json.dumps(out)
    names = {n["sid"] for v in a.notes.values() for n in v} | {n["of"] for v in a.notes.values() for n in v} | {told["origin"]["watts"][k] for k in ("sid", "of")}
    eq([x for x in names if x in text], [])
    eq([w in text for w in (MARK, f'"{P.KEY}"', '"origin"', '"sid"')], [False] * 4)
    clean = {**entry, "unspent": {"was": {"watts": 17}}}
    eq(out, {"appid": 1, "tune": {"equilibrado": clean}, "list": [clean, [clean, 1]], "deep": {"x": [{"y": [], "n": None}]}}, "and all the rest is as it was")
    eq(json.dumps(full).count('"of"') > 5, True, "it was there")
    out["tune"]["equilibrado"]["watts"] = 1
    eq(full["watts"], 15, "another one")
    # another module's word is left: evidence.json's samples say "origin": "session"
    eq(P.bare({"origin": "session", "support": 3, "rows": [{"sid": "x"}]}), {"origin": "session", "support": 3, "rows": [{"sid": "x"}]})
    eq([P.bare(a.notes["after"][0]), P.bare({P.KEY: [a.notes["after"][0], None], "x": {**a.notes["after"][0], "more": 1}})], [None, {}], "by itself, in a list, or with something more")
    # nor does what's judged say who
    j = json.dumps(a.looks(session(50, w=NEW, gfx="2"), "failed"))
    assert not [r for r in a.rows if r["id"]["sid"] in j] and MARK not in j and "proved" in j, j
    # and the notes say nothing of the game, the console nor the mark
    assert not [x for x in ("rog", "generic", "equilibrado", "Video", "A/b", MARK, '"1"') if x in json.dumps(full[P.KEY])]


@test
def damaged_things_break_nothing():
    rnd = random.Random(3)
    a = Life()
    a.votes(session())
    a.votes(session(), "gfx", check=True)
    a.looks(session(50, gfx="2"))
    a.votes(session())
    good = [a.notes, a.entry, a.entry, a.said[-1], ME, a.rows[-1], a.rows]

    def spoil(x, depth=0):
        if rnd.random() < 0.12 + depth * 0.05:
            return rnd.choice([None, 0, -1, "x", [], {}, [1], {"a": 1}, float("nan"), True, 10 ** 30, 10 ** 400])
        if isinstance(x, dict):
            return {k: spoil(v, depth + 1) for k, v in x.items() if rnd.random() > 0.03}
        return [spoil(v, depth + 1) for v in x] if isinstance(x, list) else x
    fine = 0
    for _ in range(4000):
        n, was, now, said, w, row, rows = (spoil(copy.deepcopy(x)) for x in good)
        c = P.counted(n, was, now, said, w, row)
        assert isinstance(c, dict) and all(isinstance(v, list) and all(x is None or set(x) == {"sid", "of"} for x in v) for v in c.values()), c
        assert set(c) <= {"votes", "step", "after"} and len(c.get("votes") or []) in (0, len((now or {}).get("votes") or []) if isinstance(now, dict) and isinstance(now.get("votes"), list) else 0), c
        for k in ("gfx", "undo", said.get("kind") if isinstance(said, dict) else None):
            j = P.judged(n, was, {**said, "kind": k} if isinstance(said, dict) else said, w, row, rows)
            fine += j["credited"]
            assert set(j) == {"credited", "together", "supports"} and j["credited"] in (True, False)
        P.bare([n, was, said])
    eq(fine, 0, "none of those was a decision")


@test
def one_row_damaged_at_a_time():
    """All the rest as it should be, and anything at all in one place of one row: it never breaks."""
    rnd, junk = random.Random(5), [None, 0, -1, "", "x", [], {}, [1], {"a": 1}, True, float("nan"), 10 ** 400]
    a = Life()
    a.votes(session())
    a.votes(session(), "gfx", check=True)
    a.looks(session(48, gfx="2"))
    b = Life()
    b.votes(session())
    for life, end in ((a, lambda r: a.looks(r, "failed")), (b, lambda r: b.votes(r, "gfx"))):
        notes, was, last = saved(life.notes), saved(life.entry), session(48, gfx="2" if life is a else "3")
        assert end(last)["credited"]
        rows = [*life.rows[:-1], session(47), last]
        for n, r in enumerate(rows):
            for at in list(paths(r)):
                for v in rnd.sample(junk, 4):
                    bad = copy.deepcopy(rows)
                    if not at:
                        bad[n] = v
                    else:
                        x = bad[n]
                        for k in at[:-1]:
                            x = x[k]
                        x[at[-1]] = copy.deepcopy(v)
                    j = P.judged(notes, was, life.said[-1], ME, last if n < len(rows) - 1 else bad[n], bad, PLACES)
                    assert at or life is a and n == len(rows) - 2 or not j["credited"], (n, at, v)  # (after the step was decided, what's in between isn't one of its votes)


@test
def made_up_lives():
    """Next to who really voted, and what's really in the history: never more than it should, and nothing's lost with whole sessions of here."""
    rnd, credited, refused = random.Random(8), 0, 0
    for life in range(300):
        w = rnd.choice([ME, NEW])
        clean = life % 3 == 0
        a, truth, launches = Life(w), [], {}
        for _ in range(rnd.randrange(4, 40)):
            bad = None if clean else rnd.choice([None, None, None, "unseen", "launch", "mark", "theirs", "old"])
            lim = rnd.choice([15, 15, 15, 17])
            v = "2" if rnd.random() < 0.04 or a.entry.get("build") == "2" else "1"
            r = session(rnd.choice([48, 60]), w, lim, version=v, doubt="unseen" if bad == "unseen" else None, launch=rnd.choice(list(launches)) if bad == "launch" and launches else None,
                        installed=THEIRS if bad == "theirs" and w is NEW else None)
            if bad == "old":
                r.pop("id")
            else:
                launches.setdefault(r["id"]["launch"], []).append(r)
            a.w = {**w, "mark": None} if bad == "mark" and w is NEW else w
            ok = bad in (None, "launch") or w is ME and bad in ("mark", "theirs")
            if a.entry.get("build") and a.entry["build"] != v:
                truth = []
            if a.entry.get("check") and a.entry.get("build") == v:
                a.quiet(r) if rnd.random() < 0.3 or lim != a.entry["check"]["limit"] else a.looks(r, rnd.choice(["passed", "failed"]) if len(a.entry["check"]["after"]) else None)
            else:
                before = [t for t in truth if t[1] == evidence.same_config(r)]
                kind = rnd.choice([None, "gfx", "power", "settled"])
                kind = kind if kind and len(before) >= GOES_BY[kind] - 1 else None
                j = a.votes(r, kind, kind="ok", check=kind == "gfx" and rnd.random() < 0.5)
                truth = [*truth, (r, evidence.same_config(r), ok)][-8:]
                eq(a.sids() if a.entry["votes"] else [], [t[0]["id"]["sid"] if t[2] else None for t in truth] if a.entry["votes"] else [], f"{life}")
                if kind:
                    used = [t for t in reversed(truth) if t[1] == evidence.same_config(r)][:GOES_BY[kind]]
                    # (a launch's other part counts while it's in the history: once it's out nobody can tell, SUPPORT.md)
                    alone = all(t[2] and sum((x.get("id") or {}).get("launch") == t[0]["id"]["launch"] for x in a.rows) == 1 for t in used)
                    kept = all(any(x is t[0] for x in a.rows) for t in used)
                    eq(j["credited"], alone and kept, f"{life} {kind} {bad}")
                    credited, refused = credited + j["credited"], refused + (not j["credited"])
                if not a.entry["votes"]:
                    truth = []
            if clean:
                assert all(x["state"] == "proved" for y in a.judged for x in y["supports"]), (life, a.judged[-1])
    assert credited > 200 and refused > 200, (credited, refused)


@test
def asking_decides_nothing():
    """What's given isn't touched, and it's the same each time: whoever decides goes on as if nobody asked."""
    a = Life()
    a.votes(session())
    x = [a.notes, a.entry, a.entry, {**NOTHING, "voted": True}, ME, session(), a.rows]
    before = copy.deepcopy(x)
    out = [[P.counted(*x[:6]), P.judged(x[0], x[1], x[3], *x[4:])] for _ in range(3)]
    eq([x, out[0], out[1]], [before, out[1], out[2]])


@test
def nobody_calls_it_and_it_touches_nothing():
    src = (ROOT / "py_modules/advisor/support.py").read_text()
    brings = lambda s: {a.name for n in ast.walk(ast.parse(s)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}  # noqa: E731
    eq(brings(src), {"copy", "evidence", "identity", "learn", "origin", "performance"})
    calls = {n.func.id if isinstance(n.func, ast.Name) else n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time", "token_hex", "print"}, calls
    eq([p.name for p in (ROOT / "main.py", *(ROOT / "py_modules").rglob("*.py")) if "support" in brings(p.read_text())], ["transition.py"], "but for one that nobody calls either (test_transition.py)")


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
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:600])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
