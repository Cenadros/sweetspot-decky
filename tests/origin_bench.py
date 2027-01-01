"""Not a test: block 06's origins (advisor/origin.py, docs/design/b06/ORIGIN.md) next to what today's learning really decides, on made-up games in a folder of the run's own. Each
session goes through the backend's own steps (test_session_ids.py, watch_bench.py); each time main.py changes an entry of tune.json, the origins of its values are noted here, never in the
file. What a session decided, and what with, is what main.py says of it when it's asked (docs/design/b06/DECISION.md). It's also worked out apart, from what it answers and what the entry had
and has: the two have to agree. Only this looks: nothing of it is in the plugin."""
import contextvars
import json

import watch_bench as W
from watch_bench import m

from advisor import identity, learn, origin

UNSURE = "nobody says it was decided"
ELSEWHERE = "decided with something nobody knows to be of here"
NOBODY = "decided by a session that wasn't seen whole"


def saved(x):
    return json.loads(json.dumps(x))


def entries(a) -> dict:
    """What tune.json holds of a game, as it's in the file."""
    try:
        d = json.loads(m.TUNE_FILE.read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in (d.get(str(a)) or {}).items() if isinstance(v, dict)}


def who(a, way: str) -> dict:
    """Whose a value is: a shortcut's id may be two games', so it's its program too. Nobody yet known to be it, and it's nobody's."""
    game = str(a)
    if a >= m.STEAM_SHORTCUT_MIN:
        name = m._standing(a)
        game = f"{a}\n{name}" if name else None
    return origin.who(game, way, m.device.detect()["id"], W.the_mark())


def told(said: dict, fresh=()) -> list:
    """What a session decided, as origin.decided() takes it and main.py says it. fresh: the settings the entry said nothing of before the step that's being undone: it's this session that gives
    them a value; the others go back to the one they had."""
    return [tuple(x) for x in said["decided"]] + ([("gfx", x["key"]) for x in said["moved"] if x["key"] in fresh] if said["kind"] == "undo" else [])


def worked_out(change, was: dict, now: dict, rec: dict, fresh=()) -> list:
    """The same with nobody saying it: from what main.py's step() answered and what it noted of its own decision. The settings that go along are the ones it names, and moved. fresh: the ones the entry said nothing of before the step that's being undone."""
    kind = change.get("kind") if isinstance(change, dict) else None
    if kind and change.get("undo"):  # _check_session: lowering didn't help
        return [("cpu_limited",), *(("gfx", k) for k in fresh)]
    if kind == "power":
        return [("watts",), *({"down": [("lowered", rec.get("limit")), ("spent",)], "back": [("floor",)]}.get(now.get("dir")) or [])]
    if kind == "gfx":
        key, check = change["key"], now.get("check") or {}
        if check.get("key") == key and check != was.get("check"):
            along = check.get("also") or []  # (this very step's)
        else:  # (they may be from an earlier one: only those that moved with it now)
            along = [k for k in (now.get("mirrors") or {}).get(key) or [] if origin._same(now["gfx"].get(k), now["gfx"][key]) and not origin._same((was.get("gfx") or {}).get(k), now["gfx"].get(k))]
        out = [("gfx", k) for k in (key, *along)]
        if change["steps"] > 0:
            return [*out, ("raised", key), ("spent",), *([("mirrors", key)] if along else [])]
        return [*out, ("no_raise", key)] if change.get("undo_raise") else out
    if change is None:  # these are answered with nothing, and nobody else sets them
        settled = now.get("settled") and (not was.get("settled") or now.get("settled_as") != was.get("settled_as"))
        return [*([("settled",), ("settled_as",)] if settled else []), *([("checked",)] if now.get("checked") and not was.get("checked") else [])]
    return []


def changed(was: dict, now: dict) -> list:
    """What an entry says now that it didn't."""
    out = [(f,) for f in origin.ONE if origin._holds(now.get(f)) and not origin._same(was.get(f), now[f])]
    out += [(f, k) for f in origin.EACH for k, v in (now.get(f) or {}).items() if not origin._same((was.get(f) or {}).get(k), v)]
    for f in origin.ROW:
        had = iter([identity._text_of(x) for x in was.get(f) or []])
        if now.get(f) and not all(identity._text_of(x) in had for x in now[f]):
            out.append((f, now[f][-1]))
    return out


def nameless(entry: dict, x: tuple) -> bool:
    """Whether one of those has no origin in it."""
    has = (entry.get("origin") or {}).get(x[0])
    return not has if x[0] in origin.ONE else not (has or {}).get(x[1]) if x[0] in origin.EACH else not (has and has[-1])


def seal(w: dict, sid: str | None, what: str, x) -> dict | None:
    """Of a vote, or of a session a step was checked with: they decide what's learned, and the entry doesn't say whose they are. As origin.py signs a value."""
    by = w["mark"] if w["device"] == identity.UNKNOWN else w["device"]
    return {"sid": sid, "of": identity.signed(by, what, [w["game"], w["way"], x, sid])} if sid and by and w["game"] else None


def ours(w: dict, notes: list | None, what: str, xs: list) -> list:
    """For each of them, its note if it's the one that was sealed; None if not."""
    notes = notes if notes and len(notes) == len(xs) else [None] * len(xs)
    return [n if n and n == seal(w, n["sid"], what, x) else None for n, x in zip(notes, xs)]


def grown(w: dict, sid: str | None, what: str, had: list, was: list, now: list, counted: bool) -> list:
    """Their notes once the session is over: the ones there were and, if it was counted (main.py says it), its own at the end. One that isn't how it would be, and none is anybody's."""
    if not counted:
        return had if now == was else [None] * len(now)
    kept = len(now) - 1
    return [*had[len(had) - kept:], seal(w, sid, what, now[-1])] if now and (now[:-1] == was[len(was) - kept:] if kept else True) else [None] * len(now)


NOW = contextvars.ContextVar("origin_bench_now", default=("other", {}, None, {}))  # what's going on: each game's own, though two close at once


def without(o, parts: set):
    """Origins, or something kept with them, without the ones of sessions that turned out to be a part of another (its launch went on)."""
    if isinstance(o, dict) and set(o) == {"sid", "of"}:
        return None if o["sid"] in parts else o
    return {k: without(v, parts) for k, v in o.items()} if isinstance(o, dict) else [without(x, parts) for x in o] if isinstance(o, list) else o


def raise_known(knows: dict, was: dict, key) -> bool:
    """Whether the raise of that setting is known to be of here, the last time it was: it may not be the last one of the row. Whose it was, and no more: why the later ones were passed over is transition.py's to ask, and it abstains where it isn't told."""
    at = [n for n, k in enumerate(was.get("raised") or []) if k == key]
    return bool(at) and bool((knows.get("raised") or [])[at[-1]:][:1] == [True])


class Origins:
    """Follows every change of tune.json, with what's noted going out as JSON and back each time."""

    def __init__(self):
        self.notes, self.on, self.failed, self.unsure, self.wrote, self.log, self.apart = {}, True, [], [], [], [], []

    def __enter__(self):
        self.update, self.learn, self.again = m._update_tune, m.Plugin._learn_from, m.Plugin.__dict__["_reconsider"]
        me = self

        async def learn(p, a, rec, gone=None, said=None, **k):
            said = {} if said is None else said
            token = NOW.set(("learn", rec, me.sid(a, rec), said))
            try:
                return await (me.learn(p, a, rec, gone, said, **k) if me.on else me.learn(p, a, rec, gone, **k))
            finally:
                NOW.reset(token)

        def again(a, rec, *k):
            token = NOW.set(("again", rec, me.sid(a, rec), {}))
            try:
                return me.again.__func__(a, rec, *k)
            finally:
                NOW.reset(token)

        def update(a, goal, fn, fps=None, ctx=None, **k):
            if not me.on:
                return me.update(a, goal, fn, fps, ctx, **k)
            seen, before = {}, entries(a)
            g = m.optimal.GOAL_OF_PRESET.get(goal, goal)
            way = m._tune_key(g, int(fps or m._game_fps(a, g)), ctx or m._tune_ctx(a, g))

            def look(gt):
                seen["was"] = saved(gt)
                seen["said"] = fn(gt)
                return seen["said"]
            out = me.update(a, goal, look, fps, ctx, **k)
            try:
                me.note(a, way, before, seen)
            except Exception as e:  # (told at the end, and the backend goes on as if nobody looked)
                me.failed.append(repr(e))
            return out
        m._update_tune, m.Plugin._learn_from, m.Plugin._reconsider = update, learn, staticmethod(again)
        return self

    def __exit__(self, *_):
        m._update_tune, m.Plugin._learn_from, m.Plugin._reconsider = self.update, self.learn, self.again
        assert not self.failed, self.failed
        assert not self.apart, ("what main.py says it decided isn't what it did", self.apart)

    @staticmethod
    def parts(a) -> set:
        """The names of the sessions in the history that prove nothing: not seen whole, or one of several parts of a launch. (One that's no longer in the history isn't known to be.)"""
        rows = m._sessions_all().get(str(a)) or []
        good = set(identity.proving(rows))
        return {r["id"]["sid"] for i, r in enumerate(rows) if isinstance(r.get("id"), dict) and r["id"].get("sid") and not (i in good and identity.whole(r))}

    def sid(self, a, rec: dict) -> str | None:
        """The session's own name, as its row has it, if it proves something and it's of this console. None: what it decided is nobody's."""
        plain = {k: v for k, v in saved(rec).items() if isinstance(v, (str, int, float))}
        row = next((r for r in reversed(m._sessions_all().get(str(a)) or []) if all(r.get(k) == v for k, v in plain.items())), None)
        sid = ((row or {}).get("id") or {}).get("sid")
        return sid if sid and sid not in self.parts(a) and identity.ours(row, W.the_mark()) else None

    def note(self, a, way: str, before: dict, seen: dict):
        """One change: before, the file's entries; seen, what main.py worked on (its own filters gone through, or an estimate) and what it answered."""
        files, after, step = W.tree(), entries(a), bool(NOW.get()[3])  # (it's only said as a session decides)
        if way in after and (step or after[way] != before.get(way)):  # (a session may leave it as it was, and be one more)
            self._note(a, way, before.get(way) or {}, after[way], seen["was"], seen["said"], step)
        now = W.tree()
        self.wrote += [k for k in {**files, **now} if files.get(k) != now.get(k)]

    def _note(self, a, way: str, before: dict, now: dict, was: dict, said, step: bool):
        w, (how, rec, sid, word) = who(a, way), NOW.get()
        name = (str(a), w["game"], way)
        had = without(self.notes.get(name) or {}, self.parts(a))
        checked = had.get("check") or {}
        was = origin.decided({**before, "origin": had.get("origin")}, was)  # what main.py leaves out of it before (_sound), or puts in it (_tune_inherit)
        learned, back, note, why = [], [], {}, None
        if step:
            old, sig = was.get("check") or {}, m.evidence.same_config(rec)
            votes = ours(w, had.get("votes"), "vote", was.get("votes") or [])
            looks = ours(w, checked.get("after"), "after", old.get("after") or [])
            note["votes"] = grown(w, sid, "vote", votes, was.get("votes") or [], now.get("votes") or [], word["voted"]) if now.get("votes") else []
            fresh = checked.get("fresh") or ()
            learned = told(word, fresh)
            self.beside(name, word, said, rec, sig, was, now, learned, worked_out(said, was, now, rec, fresh), self.stands(w, was, word, votes, looks), self.stood(w, was, now, sig, votes, looks, learned))
            if learned and not self.stands(w, was, word, votes, looks):
                sid, why = None, ELSEWHERE if sid else NOBODY  # (decided again, and by nobody: nor is it of the one before)
            back = [checked["was"]] if isinstance(said, dict) and said.get("undo") and checked.get("was") else []
        else:
            note["votes"] = had.get("votes") if now.get("votes") else None
            back = [had["unspent"]] if how == "again" and said and had.get("unspent") else []
        out = origin.decided(was, now, learned, w, sid if step else None, back)
        if step or how == "again" and said and not back:  # (what's put back is as it was, known or not)
            again = [x for x in learned if x not in changed(was, now) and origin._holds(now.get(x[0]))]
            self.unsure += [(name, x, why or (UNSURE if sid else NOBODY) if step else UNSURE) for x in [*changed(was, now), *again] if nameless(out, x)]
        note["origin"] = out.get("origin")
        if (un := now.get("unspent")):
            note["unspent"] = had.get("unspent") if un == was.get("unspent") else origin.kept(un.get("was") or {}, was)
        if (ck := now.get("check")):
            old = was.get("check") or {}
            if all(old.get(k) == ck.get(k) for k in ("key", "before", "base")):
                note["check"] = {**checked, **({"after": grown(w, sid, "after", looks, old.get("after") or [], ck.get("after") or [], bool(word["check"]))} if step else {})}
            else:
                keys = [ck["key"], *(ck.get("also") or [])]
                note["check"] = {"was": origin.kept({"gfx": {k: ck.get("before") for k in keys}}, was), "fresh": [k for k in keys if k not in (was.get("gfx") or {})]}
        self.notes[name] = saved({k: v for k, v in note.items() if v})
        self.log.append({"way": way, "sid": sid, "learned": saved(learned), "said": saved(said) if step else None, "was": saved(was), "now": saved(now), "how": "step" if step else how})

    def beside(self, name, word: dict, change, rec: dict, sig, was: dict, now: dict, says: list, seems: list, stands: bool, stood: bool):
        """What main.py says next to what's worked out apart: what it learned and what kind of thing it decided, the settings it moved, the votes and looks it went by, whether it voted, and
        whether what it went by is known. They're the same, but for the settings that go along with one that's lowered with no check of its own, if the entry doesn't name them: those, and no
        others, are only said; and they did move, all to the same value, from what it says they had."""
        anew = bool(was.get("build")) and now.get("build") != was["build"]  # (an update of the game: its votes and its check start over)
        fps = (rec.get("perf") or {}).get("fps") or rec.get("fps")  # (the ones it was judged by)
        had, left, check, looked = [] if anew else was.get("votes") or [], now.get("votes") or [], {} if anew else was.get("check") or {}, word["check"]
        kind = "undo" if isinstance(change, dict) and change.get("undo") else change.get("kind") if isinstance(change, dict) else {"settled": "settled", "checked": "checked"}.get((seems or [[None]])[0][0])
        ended = {"undo": "failed", "checked": "passed"}.get(kind)
        spent = bool(had) and not left and not ended  # it decided something with its votes
        again = (now.get("note") or {}).get("kind")  # (said the last time too, it's answered with nothing)
        if word["kind"] != kind and not (kind is None and spent and word["kind"] in ((again,) if again in ("cant_reach", "cause_pending") else ("cant_reach",))):
            self.apart.append((name, "kind", word["kind"], kind))
        alike = [i for i, v in enumerate(reversed([*had, {"as": sig}])) if sig and v.get("as") == sig][:learn.SETTLED_AFTER if kind == "settled" else 2 if spent else 0]
        if [v["ago"] for v in word["votes"]] != alike or any(had[-v["ago"]] != v["vote"] if v["ago"] else [v["vote"].get("fps"), v["vote"].get("as")] != [fps, sig] for v in word["votes"]):
            self.apart.append((name, "votes", word["votes"], alike))
        if not origin._same(word["watts"], now.get("watts") if word["kind"] == "power" else None):
            self.apart.append((name, "watts", word["watts"], now.get("watts")))
        voted = None if left == had and len(had) == 8 else spent or bool(left) and left != had
        if voted is not None and word["voted"] != voted:
            self.apart.append((name, "voted", word["voted"], had, left))
        fields, kept = ("key", "also", "before", "base"), now.get("check") or {}
        after = [*(check.get("after") or []), fps]
        if ended or kept and kept.get("after") == after and check:
            used = [i for i, f in enumerate(reversed(after)) if f is not None][:2][::-1] if ended else []
            look = {**{k: check.get(k) for k in fields}, "also": check.get("also") or [], "event": ended or "looked", "after": after, "used": used}
        else:
            look = {**{k: kept.get(k) for k in fields}, "also": kept.get("also") or [], "event": "started", "after": [], "used": []} if kept and kept != check else None
        if looked != look:
            self.apart.append((name, "check", looked, look))
        more, less = [x for x in says if x not in seems], [x for x in seems if x not in says]
        along = [("gfx", x["key"]) for x in word["moved"][1:]] if word["kind"] == "gfx" and not word["check"] and ("spent",) not in says else []
        keys = [x[1] for x in says if x[0] == "gfx"] if kind == "gfx" else [check["key"], *(check.get("also") or [])] if kind == "undo" else []
        if [x["key"] for x in word["moved"]] != keys:
            self.apart.append((name, "moved", word["moved"], keys))
        for x in word["moved"]:
            if not origin._same((now.get("gfx") or {}).get(x["key"]), x["to"]) or x["held"] != (x["key"] in (was.get("gfx") or {})) or not origin._same((was.get("gfx") or {}).get(x["key"]), x["was"]):
                self.apart.append((name, "moved", x))
        if less or any(x not in along for x in more) or says and stands != stood:
            self.apart.append((name, {"says": says, "seems": seems, "stands": stands, "stood": stood}))

    @staticmethod
    def stands(w: dict, was: dict, word: dict, votes: list, looks: list) -> bool:
        """Whether what it was decided with is known to be of here too, and not only the session that decided it: the votes or the looks main.py says it went by, the step that was being
        checked, and the value it was taken from, if the entry had it."""
        knows, check = origin.known(was, w), word["check"] or {}
        if check.get("event") in ("passed", "failed"):
            return all((knows.get("gfx") or {}).get(k) for k in (check["key"], *check["also"])) and all(looks[len(looks) - n] for n in check["used"] if n)
        if word["taken"] and not (knows.get("floor") if word["taken"][0] == "floor" else raise_known(knows, was, word["taken"][1]) if word["taken"][0] == "raised" else (knows.get(word["taken"][0]) or [False])[-1]):
            return False
        return all(votes[len(votes) - v["ago"]] for v in word["votes"] if v["ago"])

    @staticmethod
    def stood(w: dict, was: dict, now: dict, sig, votes: list, looks: list, learned: list) -> bool:
        """The same with nobody saying it.
        A check: the step it's about, and the sessions played with it. Anything else: the votes learn.decide() goes by, the last ones played just like this one. And what's gone back to, or
        is as far as it goes: a value taken from the entry is as known as the one it's taken from."""
        fields, knows = {x[0] for x in learned}, origin.known(was, w)
        if was.get("check") and not now.get("check") and fields & {"checked", "cpu_limited"}:
            keys = [was["check"]["key"], *(was["check"].get("also") or [])]
            return all((knows.get("gfx") or {}).get(k) for k in keys) and all(looks)
        if "floor" in fields and not (knows.get("lowered") or [False])[-1] or "no_raise" in fields and not raise_known(knows, was, (now.get("no_raise") or [None])[-1]):
            return False
        if "lowered" in fields and origin._holds(was.get("floor")) and origin._same(now.get("watts"), was["floor"]) and not knows["floor"]:
            return False
        mine = [n for n, v in zip(votes, was.get("votes") or []) if sig and v.get("as") == sig]
        n = (learn.SETTLED_AFTER if "settled" in fields else 2) - 1
        return len(mine) >= n and all(mine[-n:])

    def held(self, a) -> dict:
        """{way of playing: its entry, with its origins}, as they'd be kept together."""
        out, parts = {}, self.parts(a)
        for way, e in entries(a).items():
            o = without((self.notes.get((str(a), who(a, way)["game"], way)) or {}).get("origin"), parts)
            out[way] = {**e, **({"origin": o} if o else {})}
        return out

    def known(self, a) -> dict:
        return {way: origin.known(e, who(a, way)) for way, e in self.held(a).items()}

    def accredited(self, a) -> dict:
        return {way: origin.accredited(e, who(a, way)) for way, e in self.held(a).items()}
