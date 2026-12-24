"""Not a test: block 06's origins (advisor/origin.py, docs/design/b06/ORIGIN.md) next to what today's learning really decides, on made-up games in a folder of the run's own. Each
session goes through the backend's own steps (test_session_ids.py, watch_bench.py); each time main.py changes an entry of tune.json, what it had, what it left and what it answered are
looked at, and the origins of its values are noted here, never in the file. Only this looks: nothing of it is in the plugin."""
import json

import watch_bench as W
from watch_bench import m

from advisor import identity, learn, origin

UNSURE = "nobody says it was decided"
ELSEWHERE = "decided with sessions nobody knows to be of here"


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


def told(change, was: dict, now: dict, rec: dict, fresh=()) -> tuple:
    """([what a session decided, as origin.decided() takes it], [what changed and nobody says why]). From what main.py's step() answered and what it noted of its own decision, not from
    what's different: that's what's checked against it. fresh: the settings the entry said nothing of before the step that's being undone."""
    out = []
    if isinstance(change, dict) and change.get("undo"):  # _check_session: lowering didn't help
        out += [("cpu_limited",), *(("gfx", k) for k in fresh)]
    elif isinstance(change, dict) and change.get("kind") == "power":
        out.append(("watts",))
        if now.get("dir") == "down":
            out += [("lowered", rec.get("limit")), ("spent",)]
        elif now.get("dir") == "back":
            out.append(("floor",))
    elif isinstance(change, dict) and change.get("kind") == "gfx":
        key, up = change["key"], change["steps"] > 0
        check = now.get("check") or {}
        also = check.get("also") if check.get("key") == key and check != was.get("check") else (now.get("mirrors") or {}).get(key)
        out += [("gfx", k) for k in (key, *(also or []))]
        if up:
            out += [("raised", key), ("spent",), *([("mirrors", key)] if also else [])]
        elif change.get("undo_raise"):
            out.append(("no_raise", key))
    elif change is None:  # these two are answered with nothing, and nobody else sets them
        out += [(k,) for k in ("settled", "settled_as", "checked") if now.get(k) and not was.get(k)]
        if any(x[0] == "settled" for x in out) and ("settled_as",) not in out:
            out.append(("settled_as",))
    given = isinstance(change, dict) and change.get("undo")
    loose = [("gfx", k) for k, v in (now.get("gfx") or {}).items() if (was.get("gfx") or {}).get(k) != v and ("gfx", k) not in out and not given]
    return out, loose


def seal(w: dict, sid: str | None, what: str, x) -> dict | None:
    """Of a vote, or of a session a step was checked with: they decide what's learned, and the entry doesn't say whose they are. As origin.py signs a value."""
    by = w["mark"] if w["device"] == identity.UNKNOWN else w["device"]
    return {"sid": sid, "of": identity.signed(by, what, [w["game"], w["way"], x, sid])} if sid and by and w["game"] else None


def ours(w: dict, notes: list | None, what: str, xs: list) -> list:
    """For each of them, its note if it's the one that was sealed; None if not."""
    notes = notes if notes and len(notes) == len(xs) else [None] * len(xs)
    return [n if n and n == seal(w, n["sid"], what, x) else None for n, x in zip(notes, xs)]


def grown(w: dict, sid: str | None, what: str, had: list, was: list, now: list) -> list:
    """Their notes once the session is counted: the ones there were, and its own at the end."""
    if now == was:
        return had
    return [*had, seal(w, sid, what, now[-1])][-len(now):] if now and now[:-1] == [*was, None][-len(now):-1] else [None] * len(now)


class Origins:
    """Follows every change of tune.json, with what's noted going out as JSON and back each time."""

    def __init__(self):
        self.notes, self.on, self.now, self.failed, self.unsure, self.wrote, self.log = {}, True, None, [], [], [], []

    def __enter__(self):
        self.update, self.learn, self.again = m._update_tune, m.Plugin._learn_from, m.Plugin.__dict__["_reconsider"]
        me = self

        async def learn(p, a, rec, gone=None):
            me.now = ("learn", rec, me.sid(a, rec))
            try:
                return await me.learn(p, a, rec, gone)
            finally:
                me.now = None

        def again(a, rec):
            me.now = ("again", rec, me.sid(a, rec))
            try:
                return me.again.__func__(a, rec)
            finally:
                me.now = None

        def update(a, goal, fn, fps=None, ctx=None):
            if not me.on:
                return me.update(a, goal, fn, fps, ctx)
            seen, before = {}, entries(a)

            def look(gt):
                seen["was"] = saved(gt)
                seen["said"] = fn(gt)
                return seen["said"]
            out = me.update(a, goal, look, fps, ctx)
            try:
                me.note(a, before, seen, getattr(fn, "__name__", "") == "step")
            except Exception as e:  # (the backend only logs it: it'd look as if there was nothing to note)
                me.failed.append(repr(e))
                raise
            return out
        m._update_tune, m.Plugin._learn_from, m.Plugin._reconsider = update, learn, staticmethod(again)
        return self

    def __exit__(self, *_):
        m._update_tune, m.Plugin._learn_from, m.Plugin._reconsider = self.update, self.learn, self.again
        assert not self.failed, self.failed

    def sid(self, a, rec: dict) -> str | None:
        """The session's own name, as its row has it, if it was seen whole and it's of this console. None: what it decided is nobody's."""
        row = next((r for r in reversed(m._sessions_all().get(str(a)) or []) if r.get("at") == rec.get("at")), None)
        return row["id"]["sid"] if row and row.get("id") and identity.whole(row) and identity.ours(row, W.the_mark()) else None

    def note(self, a, before: dict, seen: dict, step: bool):
        """One change: before, the file's entries; seen, what main.py worked on (its own filters gone through, or an estimate) and what it answered."""
        files, after = W.tree(), entries(a)
        for way in [k for k in after if after[k] != before.get(k)]:
            w, name = who(a, way), (str(a), who(a, way)["game"], way)
            had, how = self.notes.get(name) or {}, self.now or ("other", {}, None)
            was = origin.decided({**before.get(way, {}), "origin": had.get("origin")}, seen["was"])  # what main.py leaves out of it before (_sound), or puts in it (_tune_inherit)
            now, learned, back, note = after[way], [], [], {}
            if step:
                votes, old = ours(w, had.get("votes"), "vote", was.get("votes") or []), was.get("check") or {}
                looks = ours(w, (had.get("check") or {}).get("after"), "after", old.get("after") or [])
                note["votes"] = grown(w, how[2], "vote", votes, was.get("votes") or [], now.get("votes") or [])
                undone = isinstance(seen["said"], dict) and seen["said"].get("undo")
                learned, loose = told(seen["said"], was, now, how[1], (had.get("check") or {}).get("fresh") or ())
                self.unsure += [(name, x, UNSURE) for x in loose]
                if learned and not self.stands(w, was, now, how[1], votes, looks, learned):
                    self.unsure += [(name, x, ELSEWHERE) for x in learned]
                    learned = []
                back = [had["check"]["was"]] if undone and had.get("check") else []
            elif how[0] == "again" and seen["said"] and had.get("unspent"):
                back = [had["unspent"]]
            if not step:
                note["votes"] = had.get("votes") if now.get("votes") else None
            out = origin.decided(was, now, learned, w, how[2] if step else None, back)
            note["origin"] = out.get("origin")
            if (un := now.get("unspent")):
                note["unspent"] = had.get("unspent") if un == seen["was"].get("unspent") else origin.kept(un.get("was") or {}, was)
            if (ck := now.get("check")):
                keys = [ck["key"], *(ck.get("also") or [])]
                old = seen["was"].get("check") or {}
                same = {k: old.get(k) for k in ("key", "before", "base")} == {k: ck.get(k) for k in ("key", "before", "base")}
                note["check"] = {**(had.get("check") or {}), "after": grown(w, how[2], "after", looks, old.get("after") or [], ck.get("after") or []) if step else (had.get("check") or {}).get("after")} if same else {"was": origin.kept({"gfx": {k: ck.get("before") for k in keys}}, was), "fresh": [k for k in keys if k not in (was.get("gfx") or {})]}
            self.notes[name] = saved({k: v for k, v in note.items() if v})
            self.log.append({"way": way, "sid": how[2], "learned": saved(learned), "said": saved(seen["said"]) if step else None, "was": saved(was), "now": saved(now), "how": "step" if step else how[0]})
        now = W.tree()
        self.wrote += [k for k in {**files, **now} if files.get(k) != now.get(k)]

    @staticmethod
    def stands(w: dict, was: dict, now: dict, rec: dict, votes: list, looks: list, learned: list) -> bool:
        """Whether what it was decided with is known to be of here too, and not only the session that decided it. A check: the step it's about, and the sessions played with it.
        Anything else: the votes learn.decide() goes by, the last ones played just like this one."""
        if was.get("check") and not now.get("check") and ({x[0] for x in learned} & {"checked", "cpu_limited"}):
            keys = [was["check"]["key"], *(was["check"].get("also") or [])]
            return all((origin.known(was, w).get("gfx") or {}).get(k) for k in keys) and all(looks)
        sig = m.evidence.same_config(rec)
        mine = [n for n, v in zip(votes, was.get("votes") or []) if sig and v.get("as") == sig]
        n = (learn.SETTLED_AFTER if ("settled",) in learned else 2) - 1
        return len(mine) >= n and all(mine[-n:])

    def held(self, a) -> dict:
        """{way of playing: its entry, with its origins}, as they'd be kept together."""
        out = {}
        for way, e in entries(a).items():
            o = (self.notes.get((str(a), who(a, way)["game"], way)) or {}).get("origin")
            out[way] = {**e, **({"origin": o} if o else {})}
        return out

    def known(self, a) -> dict:
        return {way: origin.known(e, who(a, way)) for way, e in self.held(a).items()}

    def accredited(self, a) -> dict:
        return {way: origin.accredited(e, who(a, way)) for way, e in self.held(a).items()}
