"""One proposal at a time (plan blocks 06 and 07, docs/design/proposals/README.md): what block 06 (gains), block 07 (powersearch) and today's
learning (learn) would each say of the same sessions, and the one that would be shown. Pure and only simulated: nothing calls it. It writes
nothing, changes nothing it's given, and what it offers isn't noted as recommended till the player answers (answer).

It's worked out again from the sessions each time: there are no turns nor queues. All that's kept is a short log of what was answered."""
import json

from . import evidence, experiment, gains, identity, learn, optimal, performance, powersearch, watching

SHORT, ROOM = ("power", "gpu", "unknown"), "room"  # what two agreeing sessions say: it falls short, with its cause, or there's room to spare
HOW = ("refused", "applied", "ended")
MOST = 100  # answers kept
UP_FOR = watching.UP_FOR


def _norm(v):
    return optimal._norm(v)


def _values(moves: dict) -> dict:
    return {k: _norm(v) for k, v in moves.items()}


# ---------------------------------------------------------------- what's been said and played

def place(cfg: list | None) -> list | None:
    """Where an answer holds: the version, the objective and how it's played, from evidence.same_config. Not the charger nor the power
    limit: by themselves they don't make it another one. None: it isn't known."""
    if not isinstance(cfg, (list, tuple)) or len(cfg) <= evidence.SIZE + 1:
        return None
    return [gains._goal(v) if n == 1 else v for n, v in enumerate(cfg) if n not in (evidence.PLUG, evidence.WATTS, evidence.WATTS + 2, evidence.WATTS + 3)]


DEVICE = 6  # where place() says the console


def _unknown(e: dict) -> bool:
    return len(e["place"]) > DEVICE and e["place"][DEVICE] == identity.UNKNOWN


def _sign(e: dict, mark: str) -> str:
    return identity.signed(mark, "log", {k: v for k, v in e.items() if k != "of"})


def own(e: dict, mark: str | None) -> bool:
    """An answer given on this installation, as far as telling it goes: on a console nobody knows, only with its signature. One from before there was any,
    another's, or with the mark lost is kept, and says nothing."""
    return not _unknown(e) or identity.is_mark(mark) and e.get("of") == _sign(e, mark)


def _entry(e) -> dict | None:
    """An answer that makes sense. Anything else is dropped, by itself."""
    try:
        ok = e["how"] in HOW and e["kind"] in ("gfx", "power") and isinstance(e["key"], str) and e["dir"] in ("up", "down") and isinstance(e["place"], list) \
            and e["said"] in (*SHORT, ROOM, None) and isinstance(e["at"], list) and len(e["at"]) == 2 and isinstance(e["at"][0], list)
        out = json.loads(json.dumps({k: e[k] for k in ("how", "kind", "key", "from", "to", "dir", "place", "said", "at")})) if ok else None
        return {**out, "of": e["of"]} if out and _unknown(out) and isinstance(e.get("of"), str) else out
    except (KeyError, TypeError, ValueError):
        return None


def read(log, mark: str | None = None) -> list:
    """The answers noted, whoever's: each one that's damaged is left out alone, and none is there twice. The last MOST that can be gone by (own), and as many of
    the rest: neither takes the others' place. With no mark to tell them apart, on a console nobody knows none is let go."""
    out = []
    for e in log if isinstance(log, list) else []:
        e = _entry(e)
        if e and e not in out:
            out.append(e)
    mine, rest = [e for e in out if own(e, mark)][-MOST:], [e for e in out if not own(e, mark)]
    rest = rest[-MOST:] if identity.is_mark(mark) else rest
    return [e for e in out if e in mine or e in rest]


def _note(p: dict, how: str, mark: str | None) -> dict:
    e = {"how": how, "kind": p["kind"], "key": p["key"], "from": p["from"], "to": p["to"], "dir": p["dir"], "place": p["place"], "said": p["said"], "at": p["at"]}
    return {**e, "of": _sign(e, mark)} if _unknown(e) and identity.is_mark(mark) else e


def answer(log, p: dict, how: str, mark: str | None = None) -> dict:
    """What the player did with a proposal → {"log": the new one, "recommend": what becomes the priority's own from then on, or None}.
    how: "refused"; "applied", without comparing it; "tested", they start the test; "ended", the test is over without its change kept;
    "kept", a confirmed gain. Only applying it or keeping it changes what's recommended: neither offering it, nor starting its test.
    mark: this installation's: on a console nobody knows the answer is signed with it (own). Without it, it's noted all the same, and won't be gone by."""
    if how not in ("refused", "applied", "tested", "ended", "kept"):
        raise ValueError(how)
    new = {"refused": "refused", "applied": "applied", "kept": "applied", "ended": "ended"}.get(how)
    return {"log": read([*(log if isinstance(log, list) else []), _note(p, new, mark)], mark) if new else read(log, mark), "recommend": dict(p["moves"]) if how in ("applied", "kept") else None}


class _Seen:
    """The sessions, looked at once: the ones played as it is now, and which sets of graphics and limit were already played there."""

    def __init__(self, rows: list, now: list | None, mark: str | None = None):
        self.where, self.alike, by, here = place(now), [], {}, {}
        for n in identity.proving(rows):  # (of all of them: one that isn't this console's, or a copy, may be what puts another in doubt)
            if not identity.ours(rows[n], mark):
                continue
            cfg = evidence.same_config(rows[n])
            if cfg is None or self.where is None or place(cfg) != self.where:
                continue
            at, said = json.dumps([cfg[evidence.WATTS + 2], cfg[evidence.WATTS]]), performance.verdict(rows[n])["state"]
            by.setdefault(at, []).append(said)
            if cfg[evidence.PLUG] == now[evidence.PLUG]:
                here.setdefault(at, []).append(said)  # what held on the charger says nothing of the battery
            if cfg == list(now):
                self.alike.append(rows[n])
        self.been = set(by)
        self.held = {k for k, v in here.items() if len(v) >= 2 and v[-2:] == ["met", "met"]}


def _said(alike: list, max_w) -> tuple:
    """(what the last two say, why they say nothing, their kinds as learn.decide takes them, whether they're evidence for energy)."""
    kinds, power = [], []
    for r in alike:
        ok = bool(evidence.power_ok(r)[0])
        k = learn.classify(r if ok else {**r, "w": None}, r.get("target"), r.get("limit") if ok else None, max_w) if evidence.graphics_ok(r)[0] else None
        if k:
            kinds.append(k)
            power.append(ok)
    if len(kinds) < 2:
        return None, "not_enough", kinds, False
    pair, energy = kinds[-2:], all(power[-2:])
    if all(k in learn.REGRESSED for k in pair):
        base = {"gpu_far": "gpu"}
        a, b = (base.get(k, k) for k in pair)
        return a if a == b and a in SHORT else "unknown", None, kinds, energy
    if pair == ["spare", "spare"]:
        return ROOM, None, kinds, energy
    return None, "smoothness_unknown" if pair == ["reached", "reached"] else "holds" if all(k in ("ok", "spare") for k in pair) else "they_differ", kinds, energy


def _apart(now: list | None, game: dict) -> str | None:
    """Why the sessions said to be played like now weren't: the priority, who sets the power, its limit or the graphics in the file are others
    at the moment. Nothing is concluded from them then, whoever asks."""
    if now is None:
        return None  # (nobody said how it's played now: there's no session like it)
    power, source, limit = game.get("power") or {}, now[evidence.PLUG + 1], now[evidence.WATTS]
    loose = isinstance(source, str) and source.endswith(evidence.IN_FORCE)  # nobody's limit for this game: it's the one in force
    if gains._goal(now[1]) != gains._goal(game["goal"]):
        return "goal_differs"  # it's what decides where the room to spare goes
    if power.get("source") != (source.removesuffix(evidence.IN_FORCE) if loose else source) or bool(power.get("auto")) != (limit == "auto"):
        return "control_differs"
    if limit != "auto" and power.get("limit") != limit and not (loose and power.get("limit") is None):
        return "limit_differs"
    # game["print"]: the one a session would be given now. Only in made-up games is it the same as the one worked out from the values
    return None if (game.get("print") or gains.fingerprint(game["values"])) == now[evidence.WATTS + 2] else "graphics_differ"


# ---------------------------------------------------------------- the one proposal

class _Choice:
    def __init__(self, seen: _Seen, game: dict, log: list, notes: dict, asked: dict | None, now: list | None, apart: str | None):
        self.apart, self.asking = apart, False
        self.seen, self.game, self.notes, self.asked = seen, game, notes or {}, asked
        self.values, self.locked = game["values"], {*(game.get("fixed") or ()), *(game.get("hidden") or ())}
        self.theirs = set(game.get("by_the_game") or ())  # what the game writes by itself, and Optimize then doesn't
        self.limit = (game.get("power") or {}).get("limit")
        self.limits = game.get("limits") or {}
        self.log = [e for e in log if e["place"] == seen.where and own(e, game.get("mark"))]
        self.at = [list(dict.fromkeys([now[evidence.WATTS + 2], *self.prints_of(self.values)])) if now else [], now[evidence.WATTS] if now else self.limit]  # (as the sessions say it, whoever sets it)
        self.left = {json.dumps([x, e["at"][1]]) for e in self.log if e["how"] == "applied" for x in e["at"][0]} | seen.been
        self.said, self.none, self.kinds, self.energy = _said(seen.alike, self.limits.get("max_w"))
        self.ctx = gains.context(seen.alike[-1]) if seen.alike else None
        self.passed: list = []  # what was left out, and why: told, so nobody has to guess

    def make(self, source: str, kind: str, key: str, was, to, moves: dict, dir_: str, back=False, exp=None, again=False) -> dict:
        return {"source": source, "kind": kind, "key": key, "from": was, "to": to, "dir": dir_, "moves": moves, "back": back, "again": again, "said": self.said, "place": self.seen.where, "at": self.at,
                "test": exp, "uncompared": False}

    def barred(self, p: dict) -> str | None:
        """Why it isn't offered by itself. What gets back what held is only barred by having been turned down."""
        if self.asking:
            return None  # it's what they asked for: only that, and not what a search nor a way back would say meanwhile
        for e in self.log:
            same = (e["kind"], e["key"], _norm(e["from"]), e["dir"]) == (p["kind"], p["key"], _norm(p["from"]), p["dir"])
            if same and e["said"] in (p["said"], None) and (e["how"] == "refused" or _norm(e["to"]) == _norm(p["to"]) and not self.returns(p)):
                return e["how"]  # (turned down, that way is closed whatever its size; tried, only that very step)
        if self.returns(p):
            return None
        return "been_there" if self.then(p) & self.left else None

    def prints_of(self, values: dict) -> list:
        """The prints those values may go by, the one they'd be written with first: with real ones, what's been worked out of the files (prints.steps); in made-up games, of the values."""
        return watching.names(self.game, values)

    def unforetold(self, p: dict) -> bool:
        """Graphics nobody can say how they'd be left: no print for that very change, or the one there is already. Whoever proposes it, a way back
        and what the player asks for too."""
        if p["kind"] != "gfx":
            return False
        names = set(self.prints_of({**self.values, **p["moves"]}))
        return not names or bool(names & set(self.at[0]))

    def then(self, p: dict) -> set:
        """The graphics and limit there would be with it, by any of their names. Empty: nobody knows, and then nobody knows either whether it was already there."""
        if p["kind"] == "power":
            return {json.dumps([x, p["to"]]) for x in self.at[0]}
        return {json.dumps([x, self.at[1]]) for x in self.prints_of({**self.values, **p["moves"]})}

    def returns(self, p: dict) -> bool:
        return p["back"] or p["again"] or self.said in SHORT and bool(self.then(p) & self.seen.held)

    def held(self) -> str | None:
        """Why nothing at all is worked out for now, asked for or not."""
        return "limit_pending" if (self.game.get("power") or {}).get("pending") else self.apart  # (one asked for isn't there yet: it isn't known how it's played now)

    def takes(self, limit) -> bool:
        """The console takes that very limit now. Never the nearest one."""
        lo, hi = self.limits.get("min_w"), self.limits.get("max_w")
        return limit in (self.game.get("steps") or []) and (lo is None or limit >= lo) and (hi is None or limit <= hi)

    def ok(self, p: dict | None) -> bool:
        why = ("not_a_step" if p["kind"] == "power" and not self.takes(p["to"]) else "print_unknown" if self.unforetold(p) else self.barred(p)) if p else None
        if why:
            self.passed.append({"source": p["source"], "key": p["key"], "dir": p["dir"], "why": why})
        return bool(p) and not why

    def whole(self, r: dict) -> set:
        return watching.linked(self.game["rows"], r)

    def steps(self, r: dict, locked, undo=False) -> tuple:
        """Which steps, of -2, -1 and 1, move all that goes with a row alike from what each has, and touch none of the ones locked (docs/design/b06/GROUPS.md). One that isn't in the file is no part of it.
        A row that doesn't name all that goes with it by the others would move it by halves: none.
        What the game writes takes none, nor what goes with it: Optimize wouldn't write it (docs/design/b06/APPLIED.md).
        undo: as the plugin goes back, whoever else sets them: the locked ones, and the game's, are left where they are, and it's the rest that has to be alike."""
        whole = self.whole(r)
        also = [k for k in r.get("also") or [] if k in self.values]
        if {k for k in whole if k in self.values} - {r["key"], *also}:
            return ()
        if undo:
            return watching.together({**r, "also": [k for k in also if k not in locked and k not in self.theirs], "unable": (), "barred": {}}, self.values)[0]
        if self.theirs & whole:
            return ()
        return watching.together({**r, "also": also}, self.values, locked)[0]

    def games(self, r: dict) -> bool:
        """It'd go by itself, but for the game writing it, or something it names that isn't in the file. Of more than one that is, it's told as a group."""
        also = set(r.get("also") or [])
        return not also & set(self.values) and bool({r["key"], *also} & self.theirs)

    def least(self) -> bool:
        """Nothing that was left out for being the game's could still go down, as far as it's known: by what the file has, and not by what Optimize would write. Not of what's the player's, or hidden by the menu."""
        aside, seen = {*(self.game.get("fixed") or ()), *(self.game.get("hidden") or ())}, set()
        for r in self.game["rows"]:
            whole = self.whole(r)
            seen |= whole
            for k in whole - aside if whole & self.theirs else ():
                rows = sorted((q for q in self.game["rows"] if k in (q["key"], *(q.get("also") or []))), key=lambda q: q["key"] != k)  # noqa: B023  (its own first)
                scale = next((x for q in rows if (x := (q.get("scales") or {}).get(k, q.get("scale")))), None)
                if (k in self.values or k in self.theirs) and not optimal.least(scale, self.values.get(k)):
                    return False
        return not any(optimal.category(k.rpartition("|")[2].rpartition("/")[2]) for k in self.theirs - seen - aside)  # (one with no row: nobody says what its values are)

    def split(self, r: dict, dir_: str, source: str):
        """Told, once: one isn't raised because the game writes it, or some that go together aren't moved, for it wouldn't move them all alike. Not of what wouldn't go that way anyhow."""
        t = watching.table([r], self.values, self.locked)
        if t and not t[0]["lowest" if dir_ == "down" else "highest"] and not (dir_ == "up" and (t[0]["cap"] or r["category"] in learn.NEVER_RAISE)):
            self.leave(source, r["key"], dir_, "mirror_hidden" if self.unseen(r["key"]) else "the_games" if self.games(r) else "group_split")

    def leave(self, source: str, key: str, dir_: str, why: str):
        x = {"source": source, "key": key, "dir": dir_, "why": why}
        if x not in self.passed:
            self.passed.append(x)

    def today(self, back: bool) -> dict | None:
        """learn.decide's graphics, with the values the file would really end up with; back: only what undoes something that no longer
        holds, watts too. One that can't be offered makes room for the next."""
        fixed, by = set(self.game.get("fixed") or ()), {r["key"]: r for r in reversed(self.game["rows"])}  # (of one that comes twice, the first: the one that would be written)
        # (one of them the menu hides is another thing: the plugin would write it, and that's said below)
        rows = [{**r, "moves": self.steps(by[r["key"]], fixed)} for r in watching.table(self.game["rows"], self.values, self.locked)]
        way = None if back else "down" if self.said == "gpu" else "up" if self.said == ROOM and self.game["goal"] in UP_FOR else None
        for r in rows:
            if way and (-1 if way == "down" else 1) not in r["moves"]:
                self.split(by[r["key"]], way, "today")
        ctx = {"limit": self.limit, "priority": self.game["goal"], "power": self.energy, **{k: self.limits.get(k) for k in ("min_w", "max_w", "step_w", "fps_lower", "floor", "last_raised", "last_lowered", "undo_first")}}
        if not back:
            ctx.update(last_raised=None, last_lowered=None)
        rest = watching._rest(self.game) if back else None  # raised as one, and the one that names them is the player's by now: the others go back, from what they were raised to, that somebody has to have told
        if rest:
            rows = [*(r for r in rows if r["key"] != rest["key"]), {"key": rest["key"], "category": rest["category"], "lowest": False, "highest": False, "cap": False, "moves": ()}]
        for _ in range(len(rows) + 3):
            d = learn.decide(self.kinds, {**ctx, "rows": rows})
            if not d or d["kind"] not in ("gfx", "power"):
                return None
            undo = bool(d.get("undo_raise") or d.get("undo_lower"))
            if undo != back:
                return None
            if d["kind"] == "power":
                p = self.make("today", "power", "watts", self.limit, d["watts"], {"watts": d["watts"]}, "up", True) if undo else None
                if not p or self.hands():
                    ctx["last_lowered"] = None
                    if not p:
                        return None
                    continue
            else:
                moves = {k: v for k, v in watching._moves(d, {**self.game, "fixed": self.locked | self.theirs, "writes": None}).items() if k in self.values}  # (one that isn't in the file isn't written, nor what the game writes)
                half = bool(rest) and d["key"] == rest["key"]
                games = undo and not half and d["key"] in self.theirs  # the first one can't be put back, for Optimize doesn't write it: the ones that go with it can
                key = next(iter(moves), None) if half or games else d["key"]
                p = self.make("today", "gfx", key, rest["from"] if half else self.values[key], moves[key], moves, "up" if d["steps"] > 0 else "down", undo) if key in moves else None
                if games and not p:
                    self.leave("today", d["key"], "down", "the_games")
                elif half and not self.unseen(d["key"], rest):
                    if not p or not all(watching.equal(self.values[k], rest["from"]) for k in moves):
                        self.leave("today", d["key"], "down", "group_split")  # it isn't what it was raised to: nobody knows what it'd go back to
                        p = None
                elif not half and p and undo and d["steps"] not in self.steps(by[d["key"]], fixed, undo=True):
                    self.leave("today", d["key"], p["dir"], "group_split")  # what was raised as one isn't one any more, or the game has the first one at another value: nobody knows what each would go back to
                    p = None
                if (p or half) and self.unseen(d["key"], rest if half else None):
                    # the plugin would write that mirror all the same, and here it isn't moved: how it'd be left isn't what'd be said
                    self.passed.append({"source": "today", "key": d["key"], "dir": p["dir"] if p else "down", "why": "mirror_hidden"})
                    p = None
            if self.ok(p):
                return p
            if d["kind"] == "power":
                ctx["last_lowered"] = None
            else:
                rows = [r for r in rows if r["key"] != d["key"]]
        return None

    def unseen(self, key: str, rest: dict | None = None) -> set:
        """What goes with a setting, that the game's menu hides and Optimize would write all the same: not what the player set, nor what the game writes."""
        also = {k for r in [*self.game["rows"], *([rest] if rest else [])] if r["key"] == key for k in r.get("also") or []}
        return also & set(self.game.get("hidden") or ()) - set(self.game.get("fixed") or ()) - self.theirs

    def test(self, dir_: str, only: str | None = None, but=()) -> dict | None:
        """block 06's: the best one that can be offered, and that could get somewhere. but: settings it leaves alone."""
        if self.hands() in ("auto_tdp", "auto_unknown", "limit_pending"):
            self.passed.append({"source": "test", "key": None, "dir": dir_, "why": self.hands()})  # the power isn't still, whatever it was in those sessions
            return None
        if self.ctx is None or dir_ == "up" and not evidence.certain(evidence.same_config(self.seen.alike[-1])):
            return None
        n = 1 if dir_ == "up" else -1
        rows = [r for r in self.game["rows"] if r["key"] not in but and (only is None or r["key"] == only)]
        for r in [r for r in rows if n not in self.steps(r, self.locked)]:
            self.split(r, dir_, "test")
            rows.remove(r)
        for _ in range(len(rows)):
            e = gains.propose(rows, self.values, {} if only else self.notes, self.ctx, dir=dir_, fixed=self.locked, limit=self.limit, mark=self.game.get("mark"))
            if not e:
                return None
            p = self.make("test", "gfx", e["key"], e["from"], e["to"], {k: e["to"] for k in e["keys"]}, dir_, exp=e)
            if self.ok(p):
                x = experiment.offer("proposal", e, self.values, [gains.print_of(self.seen.alike[-1]), next(iter(self.prints_of(e["values"])), None)], self.game.get("whole"), self.game.get("files") or {}, self.ctx, self.seen.alike, self.game.get("mark"))
                if x and len(x["sides"][0]) >= gains.NEED:
                    return p
                self.passed.append({"source": "test", "key": e["key"], "dir": dir_, "why": "reference_short" if x else "graphics_unknown"})
                return None  # it isn't this setting's: none of them could be compared
            rows = [r for r in rows if r["key"] != e["key"]]
        return None

    def hands(self) -> str | None:
        return powersearch._hold(self.game.get("power") or {}, self.game.get("steps") or [])

    def watts(self, dir_: str) -> dict | None:
        """block 07's: the limit it'd play next, or the one it knows to hold, if it's that way."""
        to = None
        if self.found["blocked"] is None and self.limit is not None:
            to = (self.found["next"] or {}).get("limit") or self.found["recommend"]
        if to is None or to == self.limit or (to > self.limit) != (dir_ == "up") or dir_ == "down" and to < (self.limits.get("floor") or 0):
            return None
        # one it asks to see again was played already, and a few times is all it asks for: only turning it down closes it
        again = (self.found["next"] or {}).get("why") in ("confirm", "contradiction")
        p = self.make("limit", "power", "watts", self.limit, to, {"watts": to}, dir_, dir_ == "up" and to == self.found["recommend"], again=again)
        return p if self.ok(p) else None

    def look(self, rows: list, now: list | None):
        # (with no context given it'd go by the last session's: here, not knowing is not knowing)
        self.found = powersearch.search(rows if now else [], self.game.get("steps") or [], self.game.get("power") or {}, now, self.game.get("mark"))

    def recover(self) -> dict | None:
        """What held before what was changed since."""
        if self.said not in SHORT or self.held():
            return None
        p = self.today(True)
        return p or (self.watts("up") if self.found["recommend"] is not None and self.found["recommend"] > (self.limit or 0) else None)

    def graphics(self, dir_: str) -> dict | None:
        """One card for both, when the file would end up the same. The same setting by another step isn't the same: only today's."""
        t = self.today(False)
        # today's step of a setting already seen not to be enough: a smaller one of the same isn't either
        e = self.test(dir_, but={q["key"] for q in self.passed if q["source"] == "today" and q["dir"] == dir_})
        t = t if t and t["dir"] == dir_ else None
        if not (t and e):
            return self.alone(t or e, t)
        if _values(t["moves"]) == _values(e["moves"]):
            return self.alone(e, t)
        return self.alone(t if {*t["moves"]} & {*e["moves"]} else e, t)

    def alone(self, p: dict | None, today: dict | None) -> dict | None:
        """uncompared: today's own button does exactly this, and nothing else is waiting to be written with it."""
        return p and {**p, "uncompared": bool(today) and _values(p["moves"]) == _values(today["moves"]) and not self.game.get("pending")}

    def pick(self) -> tuple:
        """(the proposal, why there's none)."""
        if self.held():
            return None, self.held()
        if self.asked is not None:
            a = self.asked if isinstance(self.asked, dict) else {}
            if a.get("kind") not in ("gfx", "power") or a.get("dir") not in ("up", "down") or a["kind"] == "gfx" and not isinstance(a.get("key"), str):
                return None, "cant_now"
            self.asking = True
            p = self.watts(a["dir"]) if a["kind"] == "power" else self.test(a["dir"], a["key"])
            self.asking = False
            return p, None if p else "cant_now"
        if self.said is None:
            return None, self.none
        if self.said in SHORT:
            p = self.recover()
            if not p and self.said == "power":
                p = self.watts("up")
            if not p and self.said in ("power", "gpu"):
                p = self.graphics("down")
            return p, None if p else "cause_unknown" if self.said == "unknown" else "nothing_left" if self.least() else "the_games"
        if not evidence.certain(evidence.same_config(self.seen.alike[-1])):
            return None, "resolution_unknown"  # no margin is spent on sessions that may not have been drawn alike
        p = self.graphics("up") if self.game["goal"] in UP_FOR else None
        p = p or self.watts("down")
        return p, None if p else "nothing_left"


def _known(game) -> bool:
    """What a proposal can't be worked out without."""
    return isinstance(game, dict) and isinstance(game.get("goal"), str) and isinstance(game.get("values"), dict) and isinstance(game.get("rows"), list) \
        and all(isinstance(r, dict) and isinstance(r.get("key"), str) and isinstance(r.get("category"), str) for r in game["rows"]) \
        and all(game.get(k) is None or isinstance(game[k], t) for k, t in (("power", dict), ("limits", dict), ("steps", list), ("files", dict), ("fixed", (list, tuple)), ("hidden", (list, tuple)), ("by_the_game", (list, tuple)), ("rest", dict)))


def _sound(notes, seen: _Seen, game: dict) -> dict:
    """What's known of each setting, if it can be gone by: damaged, it's as if nothing were."""
    ctx = gains.context(seen.alike[-1]) if seen.alike else None
    if not isinstance(notes, dict) or ctx is None:
        return {}
    try:
        for dir_ in ("up", "down"):
            gains.propose(game["rows"], game["values"], notes, ctx, dir=dir_, mark=game.get("mark"))
        return notes
    except (KeyError, TypeError, AttributeError, ValueError, IndexError):
        return {}


def _theirs(x: dict | None, game: dict) -> set:
    """The keys of a test the player changed or fixed since, whether its note knows or not: fixed, at the very same value too; or with
    another value than the test's, once its change is in the file, or than both before that."""
    if not x:
        return set()
    keys, values = x["exp"]["keys"], game["values"]
    out = set(keys) & set(game.get("fixed") or ())
    if experiment.holds_learning(x):
        mine = [x["exp"]["to"]]
        for k in keys:
            if k in values and not any(optimal.alike(values[k], v) for v in (mine if x["state"] == "applied" else [*mine, x["reference"][k]])):
                out.add(k)
    return out


def _target(alike: list) -> dict | None:
    """How the last session played like now held its target. Always told."""
    if not alike:
        return None
    v = performance.verdict(alike[-1])
    return {"state": v["state"], "fps": v.get("fps") if v.get("fps") is not None else alike[-1].get("fps"), "target": alike[-1].get("target")}


def _worse(x: dict) -> bool:
    """The last session with the change holds the target less than all the ones before, for sure, or its FPS or lows are under theirs by more than the noise.
    By its own figures only: what the ones before it with the change said isn't its. Of the reference, how smooth it was goes by those that say it, two at least."""
    ref, cand = x["sides"]
    if not ref or not cand:
        return False
    *level, last = [gains.HOLDS[performance.verdict(r)["state"]] for r in (*ref, cand[-1])]
    if last != gains.HOLDS["below"]:
        level = [x for x in level if x != gains.HOLDS["reached"]]
        level = level if len(level) >= gains.NEED else []
    if level and gains.less(min(level), last):
        return True
    for m in ("fps", "low"):
        a, b = gains.figures(ref, m), gains._figure(cand[-1], m)
        if a is not None and b is not None and gains._median(a) - b > gains.noise(m, a, [b]):
            return True
    return False


def _games(x: dict, game: dict) -> bool:
    """The game writes any of a test's settings by now: Optimize wouldn't put them back, nor half of a pair."""
    return bool(set(x["exp"]["keys"]) & set(game.get("by_the_game") or ()))


def _during(x: dict, values: dict, games: bool = False) -> list:
    """The ways out of a test going on. Stopping it is always there, whatever it's paused for; going back too, but for what the game writes by now."""
    out = [{"do": "stop"}]
    if x["state"] == "applied" and not games:
        out += [{"do": "stop_and_back", "values": o["values"]} for o in experiment.outcome(experiment.stop(x), values)["offers"] if o["do"] == "back"]
    return out


OUT = {"proposal": None, "why": "game_unknown", "said": None, "target": None, "notices": [], "exits": [], "undecided": [], "edited": [], "waiting": [], "passed": [], "writes": []}


def choose(rows: list, game: dict, log=None, notes: dict | None = None, test: dict | None = None, searching: bool = False, asked: dict | None = None) -> dict:
    """The one proposal there'd be now. rows: one game's sessions, oldest first. game: {"goal", "values": {key: value} in the file, "rows":
    gains.propose()'s, "fixed": what the player set, "hidden", "whole", "files", "mark" (experiment.offer's), "limits": learn.decide()'s min_w, max_w,
    step_w, fps_lower, and what's been learned (watching.LEARNED, with sign_learned's "of"), "power": powersearch.search()'s now, "steps": the limits the console takes,
    "context": how it'd be played now (evidence.same_config), or None, "pending": what else Optimize would write, "print": how
    a session would name the graphics in the file now (prints.now), if it isn't gains.fingerprint, and then "prints": {gains.fingerprint of
    the values there'd be: [the prints they may go by]} (prints.steps): one that isn't there isn't offered}. notes: gains.conclude()'s.
    test: block 06's, as noted. searching: the player took a limit of block 07's, and it isn't over. asked: {"kind", "key", "dir"} the player
    asks for by themselves: it's looked at with no regard to what was answered before, and to all the rest.
    → {"proposal": None | {"source": "test" | "limit" | "today", "kind": "gfx" | "power", "key", "from", "to", "dir", "moves": {key: value}, all
    that would change, "back": it gets back what held, "said", "test": gains.propose()'s if it's one, "uncompared": it can be applied
    without comparing, as a second option}, "why": why there's none, "said", "target": {"state", "fps", "target"} of the last session like
    these, "notices": [{"kind": "short" | "worse" | "recover"}], "exits": what's there to get out of what's going on, "undecided": the
    offers of a test that's over, "edited": the test's keys the player set since, for whoever keeps its note to tell it (experiment.edited), "waiting": who had something to say and waits, "passed": [what wasn't offered, and why], "writes": always none}."""
    x = experiment.resume(test, game.get("mark") if isinstance(game, dict) else None) if test else None
    if _known(game):
        try:
            return _choose([r for r in rows if isinstance(r, dict)] if isinstance(rows, (list, tuple)) else [], game, read(log, game.get("mark")), notes, x, searching, asked)
        except (KeyError, TypeError, AttributeError, ValueError, IndexError):
            pass  # something inside it isn't what it should be
    # nothing can be proposed without knowing how the game is; what's going on can be stopped all the same
    return {**json.loads(json.dumps(OUT)), "exits": [{"do": "stop"}] if experiment.holds_learning(x) or searching else []}


def _choose(rows: list, game: dict, log: list, notes, x: dict | None, searching: bool, asked) -> dict:
    out, open_ = json.loads(json.dumps(OUT)), experiment.holds_learning(x)
    now = game.get("context") if place(game.get("context")) else None
    game = watching.learned(game, place(now)[DEVICE] if now else None)
    apart = _apart(now, game)
    now = None if apart else now
    mine = _theirs(x, game)
    if mine:
        # it's over, and all of its keys are theirs
        out["edited"] = sorted(mine - set(x["edited"]))
        x = experiment.edited(x, mine)
        open_ = experiment.holds_learning(x)
    seen = _Seen(rows, now, game.get("mark"))
    c = _Choice(seen, game, log, _sound(notes, seen, game), asked, now, apart)
    c.look(rows, now)
    out.update(why=None, said=c.said, target=_target(seen.alike), passed=c.passed)
    if c.said in SHORT or (out["target"] or {}).get("state") in ("below", "unstable"):
        out["notices"].append({"kind": "short", "cause": c.said if c.said in SHORT else None})
    if x and x["state"] == "ended":
        out["undecided"] = [] if _games(x, game) else experiment.outcome(x, game["values"])["offers"]
        # (undone by the player: it isn't offered again right away, unless they ask. Undone on another console, that says nothing here)
        if out["undecided"] or x["edited"] and asked is None and experiment.own(x, game.get("mark")):
            c.locked |= set(x["exp"]["keys"])  # its own card is where that's decided: nothing else moves it meanwhile
    if not open_ and not searching:
        out["proposal"], out["why"] = c.pick()
        return out
    # one is going on: the rest wait, and what held can still be got back once it's stopped
    back = c.recover()
    if open_:
        out["why"], out["exits"] = "test_paused" if x["paused"] else "test_open", _during(x, game["values"], _games(x, game))
        if x["state"] == "applied" and _worse(x):
            out["notices"].append({"kind": "worse"})
        p, _ = c.pick() if asked is None else (None, None)
        out["waiting"] = [p["source"]] if p else []
    else:
        out["exits"] = [{"do": "stop"}]
        if back and back["kind"] == "power":
            p, back = back, None  # that's the search's own way back
        else:
            p = None if back else c.watts("up") if c.said == "power" else c.watts("down") if c.said == ROOM else None
        out["proposal"], out["why"] = p, None if p else c.held() or "search_open"
        other = None if c.said is None or p else c.pick()[0]
        out["waiting"] = [other["source"]] if other else []
    if back:
        out["notices"].append({"kind": "recover", "after": "stop", "proposal": back})
    return out
