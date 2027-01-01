"""A test that's offered while today's learning has its own step waiting (docs/design/b06/PENDING.md): what's offered and what may be applied, by three ways of doing it, side by side. A bench: nothing here is in the plugin, nor connected.
The learning is the plugin's own, at work but while a test is accepted. Made-up games in a folder of the run's own. Usage: python3 tests/test_offer_pending.py"""
import contextlib
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
import watch_bench  # noqa: E402
from test_group_step import own  # noqa: E402
from test_origin_real import HERE, eq, saved, updated  # noqa: E402
from test_plan_exit import ASK, Player, says  # noqa: E402
from test_raise_applied import by_the_game  # noqa: E402
from watch_bench import GOAL, IO, R, S, T, m, tree  # noqa: E402

from advisor import evidence, experiment, gains, identity, proposals  # noqa: E402

TESTS, DAY = [], 24 * 3600


def test(f):
    TESTS.append(f)
    return f


def as_the_file(entries: list, values: dict) -> list:
    """What's waiting set apart, only to look: as if Optimize's own were what the file has, for all that's worked out of it (the prints, and also what can still go up). Nothing's written, nor taken from what's learned."""
    return [{**e, "value": values[e["key"]]} if values.get(e["key"]) is not None and not m._same_value(e.get("value"), values[e["key"]]) else e for e in entries]


@contextlib.contextmanager
def apart(on=True):
    real = watch_bench.as_written
    if on:
        watch_bench.as_written = as_the_file
    try:
        yield
    finally:
        watch_bench.as_written = real


def kept(path: Path, none):
    """What a file of the plugin's says. none: what it is not to be there. ValueError or OSError: it's there and can't be told now, that isn't the same as saying nothing (the plugin's own readers give both as empty)"""
    if not path.exists():
        return none
    d = json.loads(path.read_text())
    if not isinstance(d, dict):
        raise ValueError(path.name)
    return d


def told(f):
    """What it reads, or None: it can't be told now"""
    try:
        return f()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def all_or_none(steps: list) -> bool:
    """[(the file, what writes it)], one after another. If one can't be written, or doesn't say what it should, all of them are put back as they were, and none is left half written"""
    was = [(f, f.read_bytes() if f.exists() else None) for f, _ in steps]
    try:
        for _, write in steps:
            write()
        return True
    except Exception:  # noqa: BLE001  (whatever it is, half of an answer is nobody's)
        for f, there in was:
            with contextlib.suppress(OSError):
                if (f.read_bytes() if f.exists() else None) != there:
                    f.unlink() if there is None else f.write_bytes(there)
        return False


def whose(keys: list, a: int) -> str | None:
    """Of any of them: "the player's", "the game's", "owner" (it can't be told now), or None: Optimize's. Each is read apart: what one says counts though the other can't be told"""
    mine = told(lambda: {*(kept(m.OVERRIDES_DIR / f"{a}.json", {}).get(GOAL) or {})})
    sets = told(lambda: {*(kept(m._last_file(a), None).get("game_sets") or ())})  # (it was optimized: there has to be one)
    files = told(lambda: [(f["key"], m._gkey(f)) for f in m._load_profile(a)["presets"][GOAL]["files"]])
    if mine and mine & {*keys}:
        return "the player's"
    if sets and files and any(k in keys and g in sets for k, g in files):
        return "the game's"
    return "owner" if None in (mine, sets, files) else None


def place(now: dict) -> dict:
    """What it's played for, and where: what's learned is told apart by it. None: it can't be told now. now: _session_ctx's"""
    w = now.get("where") or {}
    return {"goal": now.get("goal") and gains._goal(now["goal"]), "target": now.get("target"), "plugged": now.get("plugged"), "device": w.get("device"), "screen": w.get("screen"), "size": w.get("size")}


def another_way(x: dict, now: dict) -> bool:
    """Whether something of how it'd be played is known to be another, though the rest can't be told. now: _session_ctx's. A limit that isn't there any more, with nothing pending, is known: it's another"""
    was, fl, pw = dict(zip(experiment.FIELDS, x["context"])), now.get("fps_limit") or {}, now.get("power") or {}
    if any(v is not None and was[k] is not None and v != was[k] for k, v in place(now).items()):
        return True
    if fl.get("source") != "pending" and fl.get("value") != was["fps_limit"]:
        return True
    source = str(was["power_source"])
    if pw.get("pending") or source.endswith(evidence.IN_FORCE):
        return False  # (nobody's limit for the game: which one there is can't be asked with it closed)
    limit = "auto" if pw.get("auto") else pw.get("limit")
    seen = limit is not None or pw.get("source") in ("steam", "helper")  # (Power Control's, only if its panel has looked)
    return pw.get("source") != source or seen and limit != was["power_limit"]


def other_graphics(was: dict, now: dict | None) -> bool | None:
    """Whether they're known to be others than the ones it was offered from. None: it can't be told now. One that can't be read hides nothing of the rest"""
    if not now:
        return None
    if now.get("v") != was.get("v") or now.get("why") in ("twice", "split") or {*now["game"]} - {*was["game"]} or any(was["marks"].get(k, v) != v for k, v in now["marks"].items()):
        return True
    if now.get("why") or not now.get("print") or now.get("loose") is None:
        return None
    return identity.compared(was, now)[0] != "same"  # (read well, so one that isn't the game's any more is known too: what can't be compared won't be by waiting)


def as_it_is(x: dict, a: int) -> tuple:
    """A test, against how the game is right now, and not in its last session → ("same" | "other" | "unknown", what of it). other: it's known to be another, and what the test was made for is over. unknown: part of it can't be told now; nothing known is another.
    build, whose its keys are, which go together, the graphics, and how it'd be played (limit, charger, screen, target…)."""
    keys, dunno = x["exp"]["keys"], []
    build = m._version_now(a)
    if build is None:
        dunno.append("build")
    elif build != gains.build_of(x["context"]):
        return "other", "build"
    who = whose(keys, a)
    if who == "owner":
        dunno.append(who)
    elif who:
        return "other", who
    # (its priority, its limits and which settings are the game's are said there: without it they'd pass for others)
    record = told(lambda: kept(m._last_file(a), None)) is not None
    others = other_graphics(x["whole"], m.Plugin._whole(a) if record else None)
    if others:
        return "other", "graphics"
    if others is None:
        dunno.append("graphics")
    if not dunno:
        with apart():
            g = watch_bench.gather(B.plugin(), a, {})
        row = next((q for q in g["rows"] if q["key"] == x["exp"]["key"]), None)
        if g.get("blind") or not g["rows"]:
            dunno.append("graphics")
        elif row is None or {row["key"], *row["also"]} != {*keys}:
            return "other", "together"
    ctx = B.plugin()._session_ctx(a)
    if not record:
        ctx.update(goal=None, target=None, fps_limit={"source": "pending"}, power={"pending": True})
    now = gains.context({"build": m._buildid(a), "ctx0": ctx})
    if another_way(x, ctx):
        return "other", "context"
    if now != x["context"]:
        if now is not None and (ctx["where"].get("size") is not None or x["context"][experiment.FIELDS.index("size")] is None):
            return "other", "context"
        dunno.append("context")  # (its resolution among it: it may not be read for once)
    return ("unknown", dunno[0]) if dunno else ("same", None)


class Desk(Player):
    """One game, its player, and whoever would keep its test. How:
    "whole": as it is. A test is applied by Optimize, that writes all that's recommended. Its offer counts on that: with something else waiting there's none.
    "mixed": the negative control. It's offered as if nothing were waiting, and Optimize writes both.
    "reserve": it's offered with what's waiting set apart; to accept it, it's looked at again; from then on learning waits, and only its own keys are written. What was waiting isn't moved from where it is."""

    def __init__(self, how, **k):
        super().__init__(held=False, **k)
        self.how, self.x, self.o, self.given = how, None, None, None

    @property
    def held(self):
        return experiment.holds_learning(self.x)

    @held.setter
    def held(self, _):
        pass

    def entry(self) -> dict:
        return saved(m._tune_get(self.a, GOAL) or {})

    def waiting(self) -> dict:
        """What Optimize would change now"""
        there = self.values()
        return {f["key"]: f["value"] for f in m._load_profile(self.a)["presets"][GOAL]["files"] if not m._same_value(there[f["key"]], f["value"])}

    def optimize(self):
        r = B.run(m.Plugin().apply_graphics(self.a, GOAL))
        assert r["ok"], r

    def ask(self, asked=ASK, **k) -> dict | None:
        """→ the test there'd be, noted as offered"""
        with apart(self.how != "whole"):
            self.o = self.choose(asked=asked, **k)
        p, g = self.o["proposal"], self.game
        if not p or not p["test"]:
            return None
        e, now = p["test"], self.rows[-1]
        return experiment.offer("t", e, g["values"], [gains.print_of(now), g["prints"][gains.fingerprint(e["values"])][0]], g["whole"], g["files"], gains.context(now), self.rows, g["mark"])

    def accept(self, x: dict, place="the harbour") -> str | None:
        """→ why not. "changed": it isn't what'd be offered now, and it's gone; nobody accepted another. "unknown": it can't be told now; nothing's reserved, and the offer is still there to be accepted. It's asked of how it is right now, and not only of the last session, nor of whether something's waiting"""
        e = x["exp"]
        how, what = as_it_is(x, self.a)
        if how != "same":
            self.why = [what]
            return "changed" if how == "other" else "unknown"
        y = self.ask({"kind": "gfx", "key": e["key"], "dir": e["dir"]})
        self.why = ["none"] if y is None else [k for k in ("reference", "prints", "whole", "moves", "context") if x[k] != y[k]] + [k for k in ("keys", "from", "to", "values") if e[k] != y["exp"][k]]  # (not why it came: what was asked for doesn't say it)
        if self.why:
            return "changed"
        self.x, self.given = experiment.accept(y, self.t, place), None
        return None

    def session(self, n=1):
        for _ in range(n):
            self.t += 3600
            self.x = saved(experiment.session(self.x, saved(self.play()), self.t, here=True))
            self.still()

    def still(self, writing=False) -> bool:
        """Accepted and not written yet, it's as it was offered. What's known to be another ends it: learning is free, and nothing was written. What can't be told ends nothing: nothing's written, and it waits.
        Between sessions, played another way (another limit, on its charger) it only waits, as INTEGRATION has it. writing: right before it's written, that ends it too"""
        if self.x["state"] != "accepted":
            return False
        how, what = as_it_is(self.x, self.a)
        self.why = [what] if what else []
        if how == "other" and (writing or what != "context"):
            if what == "build":
                c = [*self.x["context"]]
                c[0] = c[gains.VERSION] = m._version_now(self.a)
                self.x = experiment.seen_context(self.x, c, self.t)
            elif what in ("the player's", "the game's"):
                self.x = experiment.edited(self.x, self.x["exp"]["keys"])
            else:
                self.x = experiment.stop(self.x)
        return how == "same"

    def file(self) -> Path:
        return B.file_of(self.a)

    def only(self, moves: dict):
        """Those keys and no others, all or none"""
        f = self.file()
        text = f.read_text()
        for k, v in moves.items():
            text = IO["ini"][1](text, k, v)
        f.write_text(text)
        eq({k: self.values()[k] for k in moves}, moves)

    def apply(self) -> bool:
        ready = experiment.may_apply(self.x, self.t)  # (asked for too soon it isn't written anyway: played another way for a moment is no reason to end it)
        if not self.still(writing=ready) or not ready:
            return False
        self.before = {**self.values()}
        moves = {k: self.x["exp"]["to"] for k in self.x["exp"]["keys"]}
        self.only(moves) if self.how == "reserve" else self.write(moves)
        self.x = experiment.applied(self.x, self.t)
        return True

    def run(self) -> dict:
        """From accepted to its end → what comes of it"""
        self.session(2)
        assert self.apply()
        for _ in range(3):
            if self.held:
                self.session()
        return experiment.outcome(self.x, self.values())

    def refused(self, do: str) -> str | None:
        """Why an answer isn't followed, by how it is right now: it may come long after the test was over.
        For good, whatever's answered next: "answered" already; "the player's", "the game's" by now, any of its keys; "changed": any of them isn't at the test's value any more. It's left as they have it, and not one key of them is written.
        For now, and the same answer may be given again: "open", it isn't over; "nothing", it was never written; "owner", "unread": it can't be told, or not all of its keys; "elsewhere": another priority, target, screen, resolution or charger has its own learned, and the value may be that one's by now."""
        if self.x["state"] != "ended" or not self.x["end"]["applied"]:
            return "open" if self.x["state"] != "ended" else "nothing"
        if self.given:
            return self.given
        keys = self.x["exp"]["keys"]
        who = whose(keys, self.a)
        if who == "owner":
            return who
        if who is None:
            there = told(self.values) or {}
            if any(there.get(k) is None for k in keys) or told(lambda: kept(m.TUNE_FILE, {})) is None:
                return "unread"  # (one that isn't there may be a file half written by the game: it's no change of anybody's)
            was = dict(zip(experiment.FIELDS, self.x["context"]))
            now = {k: v for k, v in place(B.plugin()._session_ctx(self.a)).items() if was[k] is not None}
            if any(v is not None and v != was[k] for k, v in now.items()):
                return "elsewhere"
            if None in now.values():
                return "unread"
            if "left" in experiment.outcome(self.x, there) and not (do == "back" and self.is_back(there)):
                who = "changed"
        if who:
            self.given = who
        return who

    def is_back(self, there: dict) -> bool:
        return all(k in there and m._same_value(there[k], v) for k, v in self.x["reference"].items())

    def learned(self, do: str, gt: dict) -> dict:
        """What's learned of this way of playing once it's answered. gt: what there is ({}: nothing any more, and there's nothing waiting to take back)"""
        e = self.x["exp"]
        sure, keys = self.x["end"]["result"], e["keys"]
        gt = saved(gt)
        same = bool(set(gt.get("new") or ()) & set(keys))
        undoes = gt.get("dir") in ("back", "undo")
        if do != "back" and (same or not undoes) or do == "back" and not undoes and sure and same and e["key"] in (gt.get("gfx") or {}) and all(m._same_value(gt["gfx"][k], e["to"]) for k in keys if k in gt["gfx"]):  # (learning only notes the group, and not its second place)
            # (the entry says it too: a row whose first key is the player's by now isn't there)
            also = [k for r in self.game["rows"] if r["key"] in (gt.get("new") or ()) for k in r["also"]] + ((gt.get("check") or {}).get("also") or []) + [k for x in gt.get("new") or () for k in (gt.get("mirrors") or {}).get(x) or []]
            pr = m._load_profile(self.a)["presets"][GOAL]
            tdp = pr.get("tdp_profile", pr.get("tdp_w"))  # (the second is what's waiting, once it's learned)
            take_back(gt, self.before, also, None if self.limit == tdp else self.limit)
        if do == "keep":  # as learning notes a step of its own
            gt["gfx"] = {**(gt.get("gfx") or {}), **{k: e["to"] for k in keys}}
            gt["raised"] = [k for k in gt.get("raised") or [] if k != e["key"]] + ([e["key"]] if e["dir"] == "up" else [])
            if e["dir"] == "up":
                gt["spent"] = "gfx"
                if len(keys) > 1:
                    gt["mirrors"] = {**(gt.get("mirrors") or {}), e["key"]: [k for k in keys if k != e["key"]]}
        ck = gt.get("check") or {}
        if do != "back" and {ck.get("key"), *(ck.get("also") or [])} & set(keys):  # begun, and waiting for nobody: it can't go on with another step of its own setting
            gt.pop("check")
        return gt

    def choice(self, do: str) -> str | None:
        """→ why nothing was done for it (refused; "unwritten": it couldn't be written, all's as it was, and it may be given again). What the player answers once it's over, in the entry of this way of playing and no other.
        back: only its own keys. What was waiting is as it was; but the very step that was tried, if it's known for sure what it gives, that has been answered.
        keep, or mine (the player's own from then on): what was waiting came of sessions played with something else, so it's taken back, for learning to work it out again."""
        if self.x["state"] == "ended":
            self.notes = saved(experiment.remember(self.notes, self.x))  # (what it gave is known, whoever's they are)
        if (why := self.refused(do)):
            return why
        e = self.x["exp"]
        keys, there = e["keys"], self.values()
        d = kept(m.TUNE_FILE, {})
        was = json.dumps(d)
        gt = self.learned(do, (d.get(str(self.a)) or {}).get(HERE) or {})
        if gt:
            d.setdefault(str(self.a), {})[HERE] = gt
        steps = []
        if do == "back" and not self.is_back(there):
            steps.append((self.file(), lambda: self.only(self.x["reference"])))
        elif do == "mine":
            f = m.OVERRIDES_DIR / f"{self.a}.json"
            o = kept(f, {})
            o[GOAL] = {**(o.get(GOAL) or {}), **{k: e["to"] for k in keys}}  # (all of them in one go)
            steps.append((f, lambda: m._change_own(f, lambda d: (d.clear(), d.update(o)))))
        if json.dumps(d) != was:
            steps.append((m.TUNE_FILE, lambda: m.TUNE_FILE.write_text(json.dumps(d))))
        if not all_or_none(steps):
            return "unwritten"
        self.given = "answered"
        return None


def take_back(gt: dict, there: dict, also: list, limit):
    """What was waiting isn't recommended any more: its own keys (also: the ones that go with it) are as it's played. there: what the file has, without the test's. limit: the one in force, if it isn't the profile's.
    What gives back a step that didn't hold or didn't help isn't for here, unless it's of the test's own setting."""
    new = gt.get("new")
    if not new:
        return
    if un := gt.get("unspent"):  # (it spent margin: it says what there was, as main.py's _withdraw_spend)
        for k in m.SPENDS:
            gt.pop(k, None)
        gt.update(un.get("was") or {})
    elif new == ["watts"]:
        gt.pop("watts", None)
        if limit is not None:
            gt["watts"] = limit
    else:
        gt["gfx"] = {**gt["gfx"], **{k: there[k] for k in (*new, *also) if k in gt["gfx"] and k in there}}
    for k in ("new", "unspent", "dir", "check"):
        gt.pop(k, None)
    gt["votes"] = []


def with_shadows_waiting(how, **k) -> Desk:
    p = Desk(how, **k)
    p.play(2)
    eq([p.waiting(), p.entry()["new"], p.entry()["check"]["key"]], [{S: "2"}, [S], S], "today's learning, by itself")
    return p


@test
def to_offer_isnt_to_apply():
    """With nobody saying how the file would be left (a simulation), choose offers the reflections with the shadows waiting: it's right about what to try. With the files' own prints and Optimize writing it all, nobody could apply it by itself, and it isn't offered. Set apart, it's offered, and what's waiting is as it was"""
    p = with_shadows_waiting("whole")
    was = p.entry()
    eq([p.ask(), p.o["passed"][0]["why"]], [None, "print_unknown"])
    g = {k: v for k, v in p.game.items() if k not in ("print", "prints")}
    rows = [{**r, **{c: {**r[c], "gfx": {**r[c]["gfx"], "print": gains.fingerprint(p.values())}} for c in ("ctx0", "ctx1")}} for r in p.rows]
    o = proposals.choose(rows, {**g, "context": [*g["context"]], "pending": [S]}, asked=ASK)
    eq(o["why"], "graphics_differ", "how it's played now goes by the same name")
    ctx = [*g["context"]]
    ctx[ctx.index(gains.print_of(p.rows[-1]))] = gains.fingerprint(p.values())
    o = proposals.choose(rows, {**g, "context": ctx, "pending": [S]}, asked=ASK)
    eq([says(o), o["proposal"]["uncompared"]], [("test", {R: "2"}, "cost"), False])
    p.how = "reserve"
    before = tree()
    x = p.ask()
    eq([x["state"], x["exp"]["keys"], p.entry(), p.held, tree() == before], ["offered", [R], was, False, True], "only looked at")


@test
def by_each_way():
    """Another setting's test, with the shadows waiting. Whole: it's never offered, however long it's played, and learning learns nothing either till the player answers. Mixed: two changes, no session counts, and learning waits for nothing. Reserve: it concludes of the reflections alone, and the shadows wait as they were"""
    p = with_shadows_waiting("whole")
    was = p.entry()
    for _ in range(5):
        p.play()
        eq([p.ask(), p.entry()], [None, was])
    p = with_shadows_waiting("mixed")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    p.session(4)
    eq([{k for k in (S, R) if p.values()[k] != p.before[k]}, p.x["state"], len(p.x["sides"][1]), {q["why"] for q in p.x["thrown"]}], [{S, R}, "applied", 0, {"other_graphics"}], "nothing's put down to one of them; and it'd be so for its 14 days")
    p = with_shadows_waiting("reserve")
    was = p.entry()
    eq(p.accept(p.ask()), None)
    r = p.run()
    eq([{k for k in p.before if p.values()[k] != p.before[k]}, r["conclusion"]["state"], r["conclusion"]["confidence"], p.x["thrown"]], [{R}, "better", "strong", []])
    eq([p.entry(), p.waiting()[S]], [was, "2"], "it hasn't been moved, nor written")


@test
def once_its_over():
    """Gone back, the shadows are still waiting, and their check goes on and says what they gave by themselves: nothing. Kept, they came of sessions with the reflections at another value: they're taken back, and learning asks for them again only if, as it is now, it still falls short"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("back")
    eq(p.waiting(), {S: "2"})
    p.optimize()
    p.play(2)
    e = p.entry()
    eq([bool(e.get("checked")), bool(e.get("cpu_limited"))], [False, True])
    for enough in (False, True):
        for do in ("keep", "mine"):
            p = with_shadows_waiting("reserve")
            if enough:
                p.share = lambda p=p: 0.76 if p.values()[R] == "3" else 1.0
            eq(p.accept(p.ask()), None)
            eq(p.run()["conclusion"]["state"], "better")
            p.choice(do)
            e = p.entry()
            eq([p.waiting(), [k for k in ("new", "check", "unspent") if k in e], p.values()[R]], [{}, [], "2"], (enough, do))
            p.play(2)
            e = p.entry()
            eq([p.waiting(), e["check"]["base"] if "check" in e else None], [{}, None] if enough else [{S: "2"}, 48], (enough, do))


@test
def the_very_same_setting():
    """The step that's waiting is the one to try: the test is its answer. Known for sure, it isn't waiting any more, gone back or the player's own. Stopped half way, or with only a hint, nobody answered it, and it's there still"""
    ask = {"kind": "gfx", "key": S, "dir": "down"}
    for do, place, stop, left in (("back", "the harbour", False, {}), ("mine", "the harbour", False, {}), ("back", None, False, {S: "2"}), ("back", "the harbour", True, {S: "2"})):
        p = with_shadows_waiting("reserve")
        eq(p.accept(p.ask(ask), place), None)
        if stop:
            p.session(2)
            assert p.apply()
            p.session()
            p.x = experiment.stop(p.x)
        else:
            p.run()
        eq(p.held, False)
        p.choice(do)
        e = p.entry()
        eq([p.waiting(), "new" in e, "check" in e, p.values()[S]], [left, bool(left), bool(left), "2" if do == "mine" else "3"], (do, place, stop))


@test
def learning_doesnt_know_what_was_answered():
    """What isn't solved here: two sessions later, today's learning, as it is, has the very same step waiting again. Who doesn't offer it is choose, by its log or its notes, each by itself. CONTROL: with neither, it does"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
    said = p.o["proposal"]
    p.run()
    p.choice("back")
    eq(p.waiting(), {})
    p.play(2)
    eq(p.waiting(), {S: "2"})
    log = saved(proposals.answer([], said, "ended")["log"])
    for p.log, notes in ((log, {}), ([], p.notes)):
        with apart():
            eq(says(p.choose(notes)), ("test", {R: "2"}, "cost"))


@test
def another_step_of_the_same_setting():
    """Very short of FPS, today's asks for two steps, and one is tried. Kept, it's the one there is: the two aren't waiting, nor is their check left to be answered by one. Gone back, the two are still there: nobody tried them"""
    for do in ("keep", "back"):
        p = Desk("reserve")
        p.share = lambda p=p: 0.68 + 0.04 * (3 - int(p.values()[S]))
        p.play(2)
        eq([p.waiting(), p.entry()["check"]["steps"]], [{S: "1"}, -2])
        eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
        eq(p.run()["offers"][0]["do"], "keep")
        p.choice(do)
        e = p.entry()
        eq([p.values()[S], p.waiting(), "check" in e, "new" in e], ["2", {}, False, False] if do == "keep" else ["3", {S: "1"}, True, True], do)


def with_room(key=R) -> Desk:
    """It holds its target with room to spare, and learning has a step up waiting: this one's"""
    p = Desk("reserve", values=("0", "0" if key == R else "1", "3"))
    p.share, p.gpu, p.watts = lambda: 1.0, 55, 9.0
    p.play(2)
    eq([p.waiting(), p.entry()["raised"], "unspent" in p.entry()], [{key: "1"}, [key], True])
    return p


def falls_short(p):
    p.share, p.gpu, p.watts = lambda: 0.80, 97, 10.0


@test
def with_a_step_up_waiting():
    """What a step up notes goes with it. Tried, worse, and gone back: it was never raised, so there's no raise to undo, that would leave it under where it was. Another one tried and kept: the one waiting is taken back, and what's undone if it falls short is the one that was kept, to where it was"""
    up = {"kind": "gfx", "dir": "up"}
    p = with_room(S)
    eq(p.accept(p.ask({**up, "key": S})), None)
    p.share = lambda: 1.0 if p.values()[S] == "0" else 0.8
    eq(p.run()["conclusion"]["state"], "worse")
    p.choice("back")
    e = p.entry()
    eq([p.values()[S], p.waiting(), e.get("raised") or [], e.get("spent"), "unspent" in e], ["0", {}, [], None, False])
    falls_short(p)
    p.play(2)
    eq([p.entry().get("no_raise") or [], p.entry()["dir"]], [[], "down"], "a step as any other, from its own sessions")
    p = with_room()
    eq(p.accept(p.ask({**up, "key": S})), None)
    eq(p.run()["offers"][0]["do"], "keep")
    p.choice("keep")
    e = p.entry()
    eq([p.values()[S], p.waiting(), e["raised"], e["spent"], "unspent" in e], ["1", {}, [S], "gfx", False])
    falls_short(p)
    p.play(2)
    eq([p.waiting(), p.entry()["dir"], p.entry()["raised"]], [{S: "0"}, "back", []])
    # gone back, the one waiting is whole
    p = with_room()
    was = p.entry()
    eq(p.accept(p.ask({**up, "key": S})), None)
    p.run()
    p.choice("back")
    eq(p.entry(), was)


@test
def one_that_was_raised_and_a_test_lowers():
    """Kept, it isn't a raise to undo any more, as when learning lowers it: nobody takes another step from it for that"""
    p = with_room()
    p.optimize()
    eq(p.entry()["raised"], [R])
    p.share, p.gpu, p.watts = lambda: 0.76 + 0.05 * (1 - int(p.values()[R])), 97, 10.0
    p.play(2)
    eq([p.waiting(), p.entry()["dir"]], [{R: "0"}, "back"])
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("keep")
    e = p.entry()
    eq([p.values()[R], e["raised"], p.waiting(), "new" in e], ["0", [], {}, False])


def limited(p, watts):
    p.limit = watts
    m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": watts})


@test
def with_watts_waiting():
    """The limit's too: a graphics test doesn't write it. Gone back it's there; kept, it's taken back, for what it was worked out from isn't how it's played now. The limit that's in force stays, learned before or the profile's own"""
    for do, before in (("back", None), ("keep", None), ("keep", 17)):
        p = Desk("reserve", limit=before or 15)
        now = p.limit
        p.share, p.gpu, p.watts = lambda p=p: 0.76 + 0.04 * (3 - int(p.values()[R])), 70, now - 0.1
        if before:
            p.play()
            d = json.loads(m.TUNE_FILE.read_text())
            d[str(p.a)][HERE]["watts"] = before
            m.TUNE_FILE.write_text(json.dumps(d))
        p.play(1 if before else 2)
        was = p.entry()
        eq([was["new"], was["watts"] > now, p.waiting()], [["watts"], True, {}])
        eq(p.accept(p.ask()), None)
        p.run()
        p.choice(do)
        eq([(m._get_last(p.a) or {})["steam"]["watts"], p.entry().get("watts"), p.entry().get("new")], [now, was["watts"], ["watts"]] if do == "back" else [now, before, None], (do, before))


@test
def an_undo_that_was_waiting():
    """The shadows' check said that they give nothing, and going back is waiting. The reflections are tried and kept: it's still there, for it's what was learned of the shadows by themselves"""
    p = with_shadows_waiting("reserve")
    p.optimize()
    p.play(2)
    e = p.entry()
    eq([e["dir"], e["new"], p.waiting()], ["undo", [S], {S: "3"}])
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("keep")
    e = p.entry()
    eq([e["dir"], e["new"], p.waiting(), p.values()[R], bool(e["cpu_limited"])], ["undo", [S], {S: "3"}, "2", True])


@test
def an_open_check_of_the_very_same_setting():
    """The shadows are one down, with one session of their check's two. One more is tried, at another limit (at its own, the two sessions a test asks for would end the check). Back at its limit: kept, the check goes: its second session would be of two steps. Gone back, it goes on with its own"""
    for do in ("keep", "back"):
        p = Desk("reserve")
        p.share = lambda p=p: 0.76 + 0.06 * (3 - int(p.values()[S]))
        p.play(2)
        p.optimize()
        p.play()
        was = p.entry()
        eq([len(was["check"]["after"]), "new" in was, p.values()[S]], [1, False, "2"])
        limited(p, 17)
        p.play(2)
        eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "down"})), None)
        p.run()
        p.choice(do)
        e = p.entry()
        eq([p.values()[S], e["gfx"][S], e.get("check")], ["1", "1", None] if do == "keep" else ["2", "2", was["check"]], do)
        limited(p, 15)
        p.play()
        e = p.entry()
        eq([bool(e.get("checked")), bool(e.get("cpu_limited")), p.waiting()], [do == "back", False, {}], do)


@test
def a_file_that_cant_be_told():
    """It couldn't be read for once: nothing's written, and it isn't over. The next time, it is"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    real, was = m.Plugin.__dict__["_whole"], p.values()  # (as it's kept there: got by its name it would come back as another kind)
    m.Plugin._whole = staticmethod(lambda a: None)
    try:
        eq([p.apply(), p.x["state"], p.values()], [False, "accepted", was])
    finally:
        m.Plugin._whole = real
    eq([p.apply(), p.values()[R]], [True, "2"])


@test
def some_raised_together():
    """Kept, with nothing waiting: it's noted as learning would, one that's raised and the one that goes with it"""
    p = grouped("reserve", ("0", "0", "3"))
    p.share, p.gpu, p.watts = lambda: 1.0, 55, 9.0
    p.play()
    p.x = {"state": "accepted"}  # (one more, that learning doesn't get to see)
    p.play()
    p.x = None
    eq([p.waiting(), "mirrors" in p.entry()], [{}, False])
    eq(p.accept(p.ask({"kind": "gfx", "key": S, "dir": "up"})), None)
    p.run()
    p.choice("keep")
    e = p.entry()
    eq([e["gfx"][S], e["gfx"][R], e["raised"], e["mirrors"], e["spent"], p.waiting()], ["1", "1", [S], {S: [R]}, "gfx", {}])


@test
def whats_learned_of_the_rest():
    """What's taken back is what was waiting and no more: what's learned of another, under the player's own, is as it was"""
    p = with_shadows_waiting("reserve")
    d = json.loads(m.TUNE_FILE.read_text())
    d[str(p.a)][HERE]["gfx"][T] = "2"
    m.TUNE_FILE.write_text(json.dumps(d))
    own(p.a, T, "3")
    p.play(2)
    eq([p.waiting(), p.values()[T]], [{S: "2"}, "3"])
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("keep")
    eq([p.entry()["gfx"], p.waiting()], [{S: "3", R: "2", T: "2"}, {}])


@test
def some_that_waited_and_one_is_the_players():
    """The two waited, and one's the player's by now. Another's kept: neither is left waiting, nor half of them for Optimize to write"""
    p = grouped("reserve")
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})
    own(p.a, S, "3")
    p.play(2)
    eq(p.accept(p.ask({"kind": "gfx", "key": T, "dir": "down"})), None)
    p.run()
    p.choice("keep")
    eq([p.waiting(), p.entry()["gfx"][R], p.values()[T]], [{}, "3", "2"])


@test
def one_that_wasnt_asked_for():
    """The one choose comes to by itself, for what's known of it, is as good to accept as one that's asked for"""
    p = Desk("reserve")
    p.play(2)
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("keep")
    p.play(2)
    x = p.ask(None)
    eq([x["exp"]["key"], x["exp"]["hypothesis"], p.waiting()], [R, "gave", {S: "2"}])
    eq(p.accept(x), None)


@test
def only_its_own_way_of_playing():
    """What's learned at another target, screen or charger isn't touched by what's answered here"""
    p = with_shadows_waiting("reserve")
    d = json.loads(m.TUNE_FILE.read_text())
    there = HERE.replace("60", "40")
    other = d[str(p.a)][there] = {**saved(d[str(p.a)][HERE]), "gfx": {S: "1"}}
    m.TUNE_FILE.write_text(json.dumps(d))
    eq(p.accept(p.ask()), None)
    p.run()
    p.choice("keep")
    eq(json.loads(m.TUNE_FILE.read_text())[str(p.a)][there], other)


def grouped(how, values=("3", "3", "3")) -> Desk:
    """S and R go together"""
    p = Desk(how, values=values)
    f = m.PROFILES_DIR / f"{p.a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        if e["key"] in (S, R):
            e["label"] = "Same"
    f.write_text(json.dumps(d))
    p.optimize()
    return p


@test
def some_that_go_together():
    """The two wait as one, and another one is tried: both are still there. If one of them is the player's by now, or the game's, it's never tried by halves; and a test of the two that was offered before that is gone when it's accepted"""
    down = {"kind": "gfx", "key": S, "dir": "down"}
    p = grouped("reserve")
    p.play(2)
    eq(p.waiting(), {S: "2", R: "2"})
    x = p.ask(down)
    eq(x["exp"]["keys"], [S, R])
    eq(p.accept(p.ask({"kind": "gfx", "key": T, "dir": "down"})), None)
    p.run()
    eq([{k for k in p.before if p.values()[k] != p.before[k]}, p.x["end"]["result"]["state"]], [{T}, "same"])
    p.choice("back")
    eq([p.waiting(), p.x["thrown"]], [{S: "2", R: "2"}, []])
    for takes in (own, by_the_game):
        p = grouped("reserve")
        p.play(2)
        x, was = p.ask(down), p.values()
        takes(p.a, R, "3") if takes is own else takes(p.a, R)
        eq([p.accept(x), p.x, p.values()], ["changed", None, was], takes.__name__)
        p.play(2)
        eq(p.ask(down), None)
        assert p.o["passed"][0]["why"] in ("group_split", "the_games"), p.o["passed"]


def limit(p, watts=17):
    p.limit = watts
    m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": watts})


def no_limit(p):
    m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL)})


CHANGES = {"its limit is gone": no_limit, "build": lambda p: updated(p.a), "limit": limit, "file": lambda p: p.only({T: "2"}), "theirs": lambda p: own(p.a, R, "3"), "the game's": lambda p: by_the_game(p.a, R), "another is the game's": lambda p: by_the_game(p.a, T)}
WHY = {"its limit is gone": "context", "another is the game's": "graphics", "build": "build", "limit": "context", "file": "graphics", "theirs": "the player's", "the game's": "the game's"}


def whats_there(p) -> list:
    return [p.entry(), p.values()]


@test
def with_no_session_in_between():
    """It changes, and nobody plays before accepting it, nor before writing it: what the last session said isn't how it is. Known to be another: nothing's written, learning is free at once, and what was waiting is as it was, whole"""
    for name, change in CHANGES.items():
        p = with_shadows_waiting("reserve")
        x = p.ask()
        change(p)
        was = whats_there(p)
        eq([p.accept(x), p.why, p.x, p.held, whats_there(p)], ["changed", [WHY[name]], None, False, was], name)
        for ready in (1, 2):
            p = with_shadows_waiting("reserve")
            eq(p.accept(p.ask()), None)
            p.session(ready)
            eq(experiment.may_apply(p.x, p.t), ready == 2)
            change(p)
            was = whats_there(p)
            if WHY[name] == "context" and ready == 1:
                eq([p.apply(), p.why, p.x["state"], whats_there(p)], [False, ["context"], "accepted", was], "too soon to be written: it only waits")
                continue
            eq([p.apply(), p.why, p.held, whats_there(p)], [False, [WHY[name]], False, was], (name, ready))
            eq([p.x["end"]["why"], p.x["end"]["applied"], p.x["end"]["result"], p.waiting()[S]], [{"build": "another_version", "theirs": "edited", "the game's": "edited"}.get(name, "stopped"), False, None, "2"], name)


@test
def half_of_some_that_go_together():
    """The same with two that go together, and either of them the player's or the game's by now; or that don't go together any more. None is written, nor one of them"""
    down = {"kind": "gfx", "key": S, "dir": "down"}

    def loose(p):
        f = m.PROFILES_DIR / f"{p.a}.json"
        d = json.loads(f.read_text())
        for e in d["presets"][GOAL]["files"]:
            e["label"] = e["key"]
        f.write_text(json.dumps(d))
    for name, change in (("the player's", lambda p: own(p.a, S, "3")), ("the player's", lambda p: own(p.a, R, "3")), ("the game's", lambda p: by_the_game(p.a, S)), ("the game's", lambda p: by_the_game(p.a, R)), ("together", loose)):
        p = grouped("reserve")
        p.play(2)
        x = p.ask(down)
        eq(x["exp"]["keys"], [S, R])
        eq(p.accept(x), None)
        p.session(2)
        q, x = p.x, saved(x)
        change(p)
        was = whats_there(p)
        eq([p.apply(), p.why, p.held, whats_there(p)], [False, [name], False, was], name)
        p.x = None
        eq([p.accept(x), p.why, p.held, whats_there(p)], ["changed", [name], False, was], name)
        eq(q["state"], "accepted")


@test
def each_part_by_itself():
    """What's known and what isn't, one by one, with no game"""
    p = with_shadows_waiting("reserve")
    x, now, whole = p.ask(), B.plugin()._session_ctx(p.a), m.Plugin._whole(p.a)
    pw = now["power"]
    for change, known in (({}, False), ({"power": {**pw, "limit": 17}}, True), ({"power": {**pw, "limit": None}}, True), ({"power": {**pw, "limit": None, "pending": True}}, False),
                          ({"power": {"source": "panel", "limit": None, "auto": None, "pending": False}}, True), ({"power": {**pw, "source": "helper"}}, True), ({"power": {"source": "none", "limit": None, "pending": False}}, True),
                          ({"fps_limit": {"value": None, "source": "none"}}, True), ({"fps_limit": {"value": 40, "source": "confirmed"}}, True), ({"fps_limit": {"value": None, "source": "pending"}}, False),
                          ({"plugged": True}, True), ({"plugged": None}, False), ({"target": 40}, True), ({"goal": "bateria"}, True), ({"where": {**now["where"], "screen": "tv"}}, True), ({"where": {**now["where"], "size": None}}, False),
                          ({"plugged": True, "power": {**pw, "limit": None, "pending": True}}, True)):
        eq(another_way(x, {**now, **change}), known, change)
    panel = {**x, "context": [*x["context"][:5], "panel", *x["context"][6:]]}
    eq([another_way(panel, {**now, "power": {"source": "panel", "limit": v, "auto": a, "pending": False}}) for v, a in ((None, None), (15, False), (17, False), (15, True))], [False, False, True, True], "its panel hasn't looked: it can't be told")
    k = next(iter(whole["marks"]))
    fewer = {q: v for q, v in whole["marks"].items() if q != k}
    for change, known in (({}, False), ({"marks": {**whole["marks"], k: "another"}, "print": "z"}, True), ({"marks": {**fewer}, "why": "unread", "print": None}, None), ({"marks": {**fewer, next(iter(fewer)): "another"}, "why": "unread", "print": None}, True),
                          ({"why": "split", "print": None}, True), ({"why": "twice", "print": None}, True), ({"game": ["one"]}, True), ({"game": ["one"], "why": "unread", "print": None}, True), ({"loose": None}, None), ({"loose": "another"}, True), ({"marks": {}, "why": "nothing", "print": None}, None)):
        eq(other_graphics(x["whole"], {**whole, **change}), known, change)
    eq(other_graphics(x["whole"], None), None)
    had = {**whole, "game": ["one"]}
    eq([other_graphics(had, {**had, "marks": {}, "game": g, "why": "unread", "print": None}) for g in ([], ["one"], ["one", "two"])], [None, None, True], "a file that isn't read says nothing of which are the game's")
    eq(other_graphics(had, whole), True, "read well, it isn't the game's any more")


@contextlib.contextmanager
def unread(p, what):
    """For once it can't be told: the build, whose its settings are (its file or the record damaged), its profile, the game's own file gone, the graphics or the limit"""
    if what == "file":
        f = B.file_of(p.a)
        there = f.read_text()
        f.unlink()
        try:
            yield
        finally:
            f.write_text(there)
        return
    f = {"profile": m.PROFILES_DIR / f"{p.a}.json", "build": m.STEAM / f"steamapps/appmanifest_{p.a}.acf", "owner": m.OVERRIDES_DIR / f"{p.a}.json", "record": m._last_file(p.a)}.get(what)
    if f:
        there = f.read_text() if f.exists() else None
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("{")
        try:
            yield
        finally:
            f.unlink() if there is None else f.write_text(there)
        return
    on, name = (m.Plugin, "_whole") if what == "graphics" else (m, "_power_now")
    real = vars(on)[name]
    setattr(on, name, staticmethod(lambda *_: None) if what == "graphics" else lambda *_: {"source": "steam", "pending": True})
    try:
        yield
    finally:
        setattr(on, name, real)


@test
def what_cant_be_told_for_once():
    """It isn't known to be another: nothing's written nor reserved anew, and nothing's thrown away. Told again, the same offer is accepted, and the same test written. But what's known to be another ends it, though the rest can't be told"""
    for what in ("build", "owner", "record", "profile", "file", "graphics", "power"):
        p = with_shadows_waiting("reserve")
        x, was = p.ask(), whats_there(p)
        with unread(p, what):
            eq([p.accept(x), p.x, p.held], ["unknown", None, False], what)
        eq([p.accept(x), p.held], [None, True], what)
        p.session(2)
        with unread(p, what):
            eq([p.apply(), p.x["state"], p.held], [False, "accepted", True], what)
        eq(whats_there(p), was, what)
        eq([p.apply(), p.values()[R], p.waiting()], [True, "2", {S: "2", R: "3"}], what)
    # one was the game's already when it was offered
    p = with_shadows_waiting("reserve")
    by_the_game(p.a, T)
    p.play(2)
    x = p.ask()
    eq(len(x["whole"]["game"]), 1)
    for what in ("file", "record"):
        with unread(p, what):
            eq([p.accept(x), p.held], ["unknown", False], what)
    eq(p.accept(x), None)
    p.session(2)
    for what in ("file", "record"):
        with unread(p, what):
            eq([p.apply(), p.held], [False, True], what)
    eq([p.apply(), p.values()[R]], [True, "2"])
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    updated(p.a)
    with unread(p, "graphics"):
        eq([p.apply(), p.x["end"]["why"], p.held], [False, "another_version", False])
    # each by itself: what one says isn't hidden by another that can't be told
    for what, change, why in (("record", lambda p: setattr(m, "_screen_now", lambda: "tv"), "context"), ("owner", lambda p: by_the_game(p.a, R), "the game's"), ("record", lambda p: own(p.a, R, "3"), "the player's"), ("power", lambda p: setattr(m, "_screen_now", lambda: "tv"), "context")):
        real = m._screen_now
        try:
            p = with_shadows_waiting("reserve")
            eq(p.accept(p.ask()), None)
            p.session(2)
            change(p)
            with unread(p, what):
                eq([p.apply(), p.why, p.held], [False, [why], False], what)
        finally:
            m._screen_now = real
    # never told again: its 14 days, as any other
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    p.t += 14 * DAY
    with unread(p, "graphics"):
        eq([p.apply(), experiment.tick(p.x, p.t)["end"]["why"]], [False, "idle"])


@test
def going_back_over_somebody_elses():
    """It was written and it's over, and before going back one of its keys is the player's or the game's, or it can't be told, with another build besides or without: it's left as they have it, and so is what was waiting"""
    for name, change in (("the player's", lambda p: own(p.a, R, "2")), ("the game's", lambda p: by_the_game(p.a, R)), ("both", lambda p: (own(p.a, R, "2"), updated(p.a))), ("unknown", None)):
        p = with_shadows_waiting("reserve")
        eq(p.accept(p.ask()), None)
        p.run()
        if change:
            change(p)
        was = whats_there(p)
        for do in ("back", "keep"):
            with unread(p, "owner") if not change else contextlib.nullcontext():
                eq(p.choice(do), {"both": "the player's", "unknown": "owner"}.get(name, name))
                eq([bool(p.notes), change is None and p.choice("mine")], [True, "owner" if change is None else False], "what it gave is known; and nor is it made theirs over a file that can't be read")
            eq([whats_there(p), p.values()[R], p.waiting()[S]], [was, "2", "2"], (name, do))
    p.choice("back")
    eq([p.values()[R], p.waiting()], ["3", {S: "2"}], "told again, it goes back")


@test
def another_limit_between_sessions():
    """Played once at another limit, with the test accepted: it waits, as INTEGRATION has it, and back at its own it goes on"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    limit(p)
    p.session()
    eq([p.x["state"], p.held, len(p.x["sides"][0])], ["accepted", True, 0])
    limit(p, 15)
    p.session(2)
    eq([p.apply(), p.values()[R]], [True, "2"])


@test
def what_changes_before_its_accepted():
    """What's waiting doesn't change what's tried nor from where: with it there or come since, the offer is good. The file, the build, the limit or whose it is do change it: it's gone, nothing's accepted in its place, learning never waited and what was waiting is there"""
    p = Desk("reserve")
    p.held, p.x = False, {"state": "accepted"}  # (two sessions that learning doesn't get to see)
    p.play(2)
    p.x = None
    x = p.ask()
    eq(p.waiting(), {})
    p.play(2)
    eq([p.waiting(), p.accept(x)], [{S: "2"}, None], "still good")
    eq([len(p.x["before"]), p.x["before"][-1]["id"]], [3, p.rows[-1]["id"]], "and it goes by the last ones played, not by those it was offered with")
    for name, change in CHANGES.items():
        if name == "its limit is gone":
            continue  # (played with none of its own, what's in force is said in the session, and nobody's asked for a test there)
        waits = {S: "2", T: "3"} if name == "file" else {S: "2"}
        p = with_shadows_waiting("reserve")
        x = p.ask()
        change(p)
        p.play(2)
        eq([p.accept(x), p.held, p.waiting()], ["changed", False, waits], name)
        eq(p.why, [WHY[name]], name)


@test
def said_no_or_left():
    """Turned down: learning never waited, and what's waiting is there. Left before it's written, or after: only its own is undone, and learning is free at once"""
    p = with_shadows_waiting("reserve")
    was, there = p.entry(), p.values()
    p.ask()
    p.log = saved(proposals.answer(p.log, p.o["proposal"], "refused")["log"])
    eq([p.entry(), p.values(), p.held], [was, there, False])
    for applied in (False, True):
        p = with_shadows_waiting("reserve")
        was, there = p.entry(), p.values()
        eq(p.accept(p.ask()), None)
        eq(p.held, True)
        p.session(2)
        if applied:
            assert p.apply()
            p.session()
        p.x = experiment.stop(p.x)
        eq([p.held, p.entry()], [False, was])
        if applied:
            p.choice("back")
        eq([p.values(), p.waiting()], [there, {S: "2"}])


@test
def nobody_goes_on_with_it():
    """Accepted and never played, or applied and left: at 14 days it's over by itself, learning is free and what was waiting is there"""
    for applied in (False, True):
        p = with_shadows_waiting("reserve")
        was = p.entry()
        eq(p.accept(p.ask()), None)
        if applied:
            p.session(2)
            assert p.apply()
        p.x = experiment.tick(p.x, p.t + 14 * DAY)
        eq([p.x["end"]["why"], p.held, p.entry()], ["idle", False, was])


@test
def the_build_changes_half_way():
    """It ends there, with nothing concluded of two versions. What was waiting is still recommended; its check, begun in the other, is the plugin's to let go"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    updated(p.a)
    p.session()
    eq([p.x["end"]["why"], p.x["end"]["result"], p.x["end"]["hint"], p.held], ["another_version", None, None, False])
    p.choice("back")
    p.play()
    eq([p.waiting(), "check" in p.entry(), p.notes], [{S: "2"}, True, {}], "with it waiting, the file isn't as what's recommended, and no session is looked at")
    p.optimize()
    p.play()
    eq(p.entry().get("check"), None)


@test
def optimize_in_the_middle():
    """The player presses it with the test on: it writes the priority's, the shadows too. The test is over as theirs, with nothing concluded, and nothing's put down to either"""
    p = with_shadows_waiting("reserve")
    eq(p.accept(p.ask()), None)
    p.session(2)
    assert p.apply()
    p.session()
    p.optimize()
    eq([p.values()[S], p.values()[R]], ["2", "3"])
    p.ask()
    o = proposals.choose(p.rows, p.game, test=p.x)
    eq([o["edited"], o["exits"]], [[R], []])
    p.x = experiment.edited(p.x, o["edited"])
    eq([p.x["end"]["why"], p.x["end"]["result"], p.x["end"]["hint"], p.held], ["edited", None, None, False])


@test
def optimize_before_its_written():
    """Accepted, and the player presses it before the change is written: the file isn't what it was offered from. It's over there, with nothing written on top, and learning free; and not 14 days later"""
    for ready in (False, True):
        p = with_shadows_waiting("reserve")
        eq(p.accept(p.ask()), None)
        p.session(2 if ready else 1)
        p.optimize()
        if not ready:
            p.session()
        eq([p.apply(), p.x["end"]["why"], p.x["end"]["applied"], p.held, p.values()[S], p.values()[R]], [False, "stopped", False, False, "2", "3"], ready)


@test
def a_check_that_was_open():
    """The shadows are in place and being checked, with one session of the two, and the limit is another now: their check waits for the one it had, and meanwhile learning, as it is, learns nothing. Waiting for it before accepting a test would be waiting for ever. Not waiting: gone back, the check is as it was, and goes on at its limit; kept, it's let go"""
    for do in ("back", "keep"):
        p = with_shadows_waiting("reserve")
        p.optimize()
        p.play()
        eq(len(p.entry()["check"]["after"]), 1)
        p.limit = 17
        m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 17})
        was = p.entry()
        p.play(4)
        eq(p.entry(), was, "the plugin as it is, with no test: nothing's learned, and nothing's said")
        eq(p.accept(p.ask()), None)
        r = p.run()
        eq([r["conclusion"]["state"], p.entry()], ["better", was])
        p.choice(do)
        p.limit = 15
        m._set_last(p.a, steam={"fps": m._game_fps(p.a, GOAL), "watts": 15})
        p.play()
        e = p.entry()
        eq(["check" in e, bool(e.get("cpu_limited")), bool(e.get("checked"))], [False, do == "back", False], do)


@test
def left_from_either_moment():
    """Before it's written or after, stopped, idle or with another build, and gone back: what a test wrote is only its own, and all that was waiting is as it was"""
    for applied, end in itertools.product((False, True), ("stop", "idle", "build")):
        p = with_shadows_waiting("reserve")
        was, there = p.entry(), p.values()
        eq(p.accept(p.ask()), None)
        if applied:
            p.session(2)
            assert p.apply()
            eq({k for k in there if p.values()[k] != there[k]}, {R})
        if end == "build":
            updated(p.a)
            p.session()
        p.x = experiment.stop(p.x) if end == "stop" else experiment.tick(p.x, p.t + 20 * DAY) if end == "idle" else p.x
        eq(p.held, False, (applied, end))
        if applied:
            p.choice("back")
        eq([p.values(), p.entry(), p.waiting()], [there, was, {S: "2"}], (applied, end))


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
