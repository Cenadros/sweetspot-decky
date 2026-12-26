"""A session says something of what it was played with. Another process may learn something else as it's going on, or as it's being closed: that offer isn't noted as in place by it, nor taken back, nor voted on.
Made-up games, closed by the backend's own steps.  Usage: python3 tests/test_session_offer.py"""
import contextlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origin_bench import m  # noqa: E402
from test_origin_real import B, GOAL, SHORT, SPARE, eq, game, go  # noqa: E402
from test_two_backends import ALIVE, Backend, Gate  # noqa: E402
from watch_bench import S  # noqa: E402

TESTS = []
WHAT = ("watts", "gfx", "new", "unspent", "dir", "lowered", "votes", "settled", "note", "check")


def test(f):
    TESTS.append(f)
    return f


def entry(a) -> dict:
    es = list(json.loads(m.TUNE_FILE.read_text())[str(a)].values())
    eq(len(es), 1)
    return es[0]


def edit(a, *gone, **k):
    d = json.loads(m.TUNE_FILE.read_text())
    e = next(iter(d[str(a)].values()))
    e.update(k)
    for x in gone:
        e.pop(x, None)
    m.TUNE_FILE.write_text(json.dumps(d))


def in_place(new=False) -> int:
    """A game being played with 16 W it had on offer. new: nobody has noted yet that they're in place"""
    a = game()
    assert m._update_tune(a, GOAL, lambda g: g.update(watts=16, new=["watts"]) or True)
    go(a, "optimize")
    edit(a, *([] if new else ["new"]), votes=[], **({"new": ["watts"]} if new else {}))
    return a


def played_so(rec) -> list:
    return m.evidence.same_config(rec, plug=False, build=False)


# what another process leaves, by the session that's being closed
OFFERS = {
    "more watts": lambda rec: {"watts": 21, "new": ["watts"], "dir": "up", "votes": []},
    "fewer, from sessions like this one": lambda rec: {"watts": 13, "new": ["watts"], "dir": "down", "spent": "watts", "lowered": [16], "votes": [], "unspent": {"as": played_so(rec), "was": {"watts": 16}}},
    "graphics": lambda rec: {"gfx": {S: "2"}, "new": [S], "dir": "down", "votes": []},
    "one that's in place already": lambda rec: {"watts": 21, "votes": []},
}
# where the close is by then
AT = ("_learn_context", "_close_session", "_reconsider", "_learn_from", "its vote")


def closes(a, kind, at, does):
    """A session closed, and does(its record, if there's one by then) once, just before that step. → What there was right after it"""
    begun, done, recs = [], [], []
    static = at == "_reconsider"
    real = {n: m.Plugin.__dict__[n] for n in ("_close_session", *([at] if at.startswith("_") else []))}
    update = m._update_tune

    def once():
        if not begun:
            begun.append(1)  # (before: a process begun by it has this too, and would begin another, and that one another)
            does(recs[-1] if recs else None)
            done.append(entry(a))

    def recorded(p, *x, **k):
        if at == "_close_session":
            once()
        out = real["_close_session"](p, *x, **k)
        recs.append(out)
        return out

    def then(*x, **k):
        once()
        return (real[at].__func__ if static else real[at])(*x, **k)

    def voted(app, goal, fn, *x, **k):
        if fn.__name__ == "step" if at == "its vote" else sys._getframe(1).f_code.co_name == "_reconsider":
            once()
        return update(app, goal, fn, *x, **k)
    m.Plugin._close_session = recorded
    if at in ("its vote", "its doubts"):
        m._update_tune = voted
    elif at != "_close_session":
        setattr(m.Plugin, at, staticmethod(then) if static else then)
    try:
        go(a, kind)
    finally:
        m._update_tune = update
        for n, f in real.items():
            setattr(m.Plugin, n, f)
    return done[0] if done else None


def whats_said(e) -> dict:
    return {k: e.get(k) for k in WHAT}


@test
def another_offer_as_its_closed():
    """Whichever it is, wherever the close is by then, whether the session held or not, and whether what it was played with had been noted or not"""
    bad, n = [], 0
    like = {}  # (what a session as these is recorded as, for the steps before there's a record)
    for kind in (SPARE, SHORT):
        a = in_place()
        closes(a, kind, "_reconsider", lambda rec: like.update({kind: rec}))
    for kind in (SPARE, SHORT):
        for new in (False, True):
            for at in AT:
                for name, offer in OFFERS.items():
                    a = in_place(new)
                    then = closes(a, kind, at, lambda rec: edit(a, **offer(rec or like[kind])))
                    if then is None:
                        bad.append((kind, new, at, name, "it wasn't reached"))
                    elif whats_said(entry(a)) != whats_said(then):
                        bad.append((kind[0], new, at, name, {k: (then.get(k), entry(a).get(k)) for k in WHAT if then.get(k) != entry(a).get(k)}))
                    n += 1
    assert not bad, (len(bad), n, str(bad[:3])[:700])


@test
def another_offer_as_it_waits_to_take_one_back():
    """There was one on offer as it was opened, and it's another by the time _reconsider has its turn: that one isn't what the session says doesn't hold"""
    for name, offer in OFFERS.items():
        a = in_place(True)
        then = closes(a, SHORT, "its doubts", lambda rec: edit(a, **offer(rec)))
        assert then, (name, "it wasn't reached")
        eq(whats_said(entry(a)), whats_said(then), name)


@test
def as_its_being_played():
    """The offer comes before the close: the session began with what there was before"""
    for kind in (SPARE, SHORT):
        for name in OFFERS:
            a, p = in_place(), B.plugin()
            like, then = [], []
            closes(in_place(), kind, "_reconsider", like.append)

            def during(ses):
                edit(a, **OFFERS[name](like[0]))
                then.append(entry(a))
            go(a, (*kind[:2], kind[2]), p=p, during=during)
            eq(whats_said(entry(a)), whats_said(then[0]), (kind, name))


@test
def two_processes_close():
    """Another process learns from two sessions of its own as this one is closing its: a real offer, that goes on being on offer. Closed after that, one that began with it does count"""
    for at in ("_learn_context", "_reconsider", "_learn_from", "its vote"):
        a = in_place()
        then = closes(a, SPARE, at, lambda rec: Backend(lambda says: go(a, SPARE, SPARE)).end())
        assert then["new"] and then["unspent"] and then["watts"] < 16, then
        eq(whats_said(entry(a)), whats_said(then), at)
        go(a, SHORT)  # (played as the ones it came from, with it there: there was no such room)
        eq([entry(a).get("new"), entry(a)["watts"]], [None, 16], at)


@test
def with_what_it_was_played_with():
    """The control: nothing else changes, and it's learned from as ever. Noted as in place before, as it's played or by the session itself, and one that doesn't hold takes back what was on offer already"""
    for noted in ("before", "meanwhile", "by it"):
        a = in_place(noted != "before")
        go(a, SPARE, **({"during": lambda ses: edit(a, "new")} if noted == "meanwhile" else {}))
        eq([entry(a).get("new"), entry(a)["watts"], [v["kind"] for v in entry(a)["votes"]]], [None, 16, ["spare"]], noted)
        go(a, SPARE)
        eq([entry(a).get("new"), entry(a)["watts"] < 16], [["watts"], True], noted)
        go(a, SHORT)
        eq([entry(a).get("new"), entry(a)["watts"]], [None, 16], (noted, "taken back"))


@test
def what_there_was_cant_be_read():
    """As it's opened, tune.json can't be read: nobody knows what it was played with, and it's no lesson. The next one is"""
    a, b, real, like = in_place(True), in_place(), m._tune_kept, []
    closes(in_place(), SHORT, "_reconsider", like.append)
    edit(b, **OFFERS["fewer, from sessions like this one"](like[0]))  # (one that a session like these takes back, when it's known that it was there)
    had = m.TUNE_FILE.read_bytes()
    read = Path.read_text

    def fails(p, *x, **k):
        if p == m.TUNE_FILE:
            raise OSError(5, "Input/output error")
        return read(p, *x, **k)

    def kept(app):
        Path.read_text = fails
        try:
            return real(app)
        finally:
            Path.read_text = read
    m._tune_kept = kept
    try:
        go(a, SPARE)
        go(a, SHORT)
        go(b, SHORT)
    finally:
        m._tune_kept = real
    eq(m.TUNE_FILE.read_bytes(), had)
    go(b, SHORT)
    eq([entry(b).get("new"), entry(b)["watts"]], [None, 16], "known, it's taken back")
    go(a, SPARE)
    eq([entry(a).get("new"), len(entry(a)["votes"])], [None, 1])


@test
def what_there_was_is_damaged():
    """As it's opened, tune.json makes no sense: nothing is recommended by it, and the session is learned from. That's what sets it aside, and learning goes on"""
    for text in ("{ not json", "[]"):
        a = in_place()
        m.TUNE_FILE.write_text(text)
        aside = {x.name for x in m.TUNE_FILE.parent.glob("tune.json.damaged-*")}
        go(a, SPARE)
        eq([v["kind"] for v in entry(a)["votes"]], ["spare"], text)
        new = [x for x in m.TUNE_FILE.parent.glob("tune.json.damaged-*") if x.name not in aside]
        eq([x.read_text() for x in new], [text])


def noted_open(a) -> dict | None:
    return json.loads(m.OPEN_SESSIONS.read_text()).get(str(a))


def note(a, **k):
    """What's noted of its open session, changed: None takes it out"""
    d = json.loads(m.OPEN_SESSIONS.read_text())
    d[str(a)] = {x: v for x, v in {**d[str(a)], **k}.items() if v is not None}
    m.OPEN_SESSIONS.write_text(json.dumps(d))


def reloaded(a, kind, before=lambda: None, after=lambda: None, times=1, doubt="resumed", opens=None, fresh=True):
    """A session that's open as the plugin is loaded again. fresh: or not, and it's a backend that was already there that opens it. before: with it open, before that. after: as the new one has it, before the close. opens: what the new one opens it in. → What there was right before the close"""
    go(a, kind, p=B.plugin(), end=False)
    launch, then = B.LAUNCH[a], []
    before()
    n = len(B.rows(a))
    for _ in range(times - 1):
        go(a, kind, p=B.plugin(fresh=True), end=False, launch=launch)

    def during(_ses):
        after()
        then.append(entry(a) if m._tune_kept(a) else None)
    with opens or contextlib.nullcontext():
        go(a, kind, p=B.plugin(fresh=fresh), launch=launch, during=during)
    rows = B.rows(a)
    eq([len(rows), rows[-1]["id"]["doubt"]], [n + 1, doubt], "it's recorded all the same")
    return then[0]


def on_offer(kind=SHORT) -> int:
    """A game with 13 W on offer from sessions like these, that it's played without"""
    a, like = in_place(), []
    closes(in_place(), kind, "_reconsider", like.append)
    edit(a, **OFFERS["fewer, from sessions like this one"](like[0]))
    return a


@test
def a_reload_with_nothing_else():
    """The plugin's loaded again with the game open, once or twice, and what's recommended is what it was: the session says what it has to, as if it had been one"""
    for times in (1, 2):
        for new in (False, True):
            a = in_place(new)
            reloaded(a, SPARE, times=times)
            eq([entry(a).get("new"), entry(a)["watts"], [v["kind"] for v in entry(a)["votes"]]], [None, 16, ["spare"]], (times, new))
        a = in_place(True)  # noted by the panel meanwhile
        reloaded(a, SPARE, before=lambda: edit(a, "new"), times=times)
        eq([entry(a).get("new"), len(entry(a)["votes"])], [None, 1], times)
        a = on_offer()  # it was on offer as it was opened, and it doesn't hold
        reloaded(a, SHORT, times=times)
        eq([entry(a).get("new"), entry(a)["watts"]], [None, 16], (times, "taken back"))
    a = game()  # nothing learned of it yet
    reloaded(a, SPARE)
    eq([v["kind"] for v in entry(a)["votes"]], ["spare"])


@test
def a_reload_with_another_offer():
    """Another one before the plugin's loaded again, between two loads or after: it isn't what the session was opened with, and it's left as it is"""
    for kind in (SPARE, SHORT):
        like = []
        closes(in_place(), kind, "_reconsider", like.append)
        for name, offer in OFFERS.items():
            for new in (False, True):
                for when in ("before", "after"):
                    a = in_place(new)
                    then = reloaded(a, kind, times=1 + new, **{when: lambda: edit(a, **offer(like[0]))})
                    eq(whats_said(entry(a)), whats_said(then), (kind, name, new, when))
    for new in (False, True):  # the very same, noted as in place and offered again since
        a = in_place(new)
        edit(a, "new")
        go(a, SPARE, p=B.plugin(), end=False)
        edit(a, new=["watts"])
        go(a, SPARE, p=B.plugin(fresh=True), launch=B.LAUNCH[a])
        eq([entry(a)["new"], entry(a)["votes"]], [["watts"], []], "offered again")
    a = on_offer()  # one for another, both of sessions like this
    then = reloaded(a, SHORT, before=lambda: edit(a, watts=11))
    eq(whats_said(entry(a)), whats_said(then))


@contextlib.contextmanager
def fails_to_open(noted=True):
    """Opening a session fails once it's in memory, and noted if it can be. → How many times it did"""
    where, write, was = m.LEARN_DIR, m._write_atomic, []

    class Full(type(where)):
        def mkdir(self, *x, **k):
            was.append(1)
            raise OSError(28, "No space left on device")

    def full(path, text):
        if path == m.OPEN_SESSIONS:
            raise OSError(28, "No space left on device")
        return write(path, text)
    m.LEARN_DIR, m._write_atomic = Full(where), write if noted else full
    try:
        with contextlib.suppress(OSError):
            yield was
    finally:
        m.LEARN_DIR, m._write_atomic = where, write


@test
def what_a_failed_start_leaves():
    """It never got to its close, and the game's launched again: that one was opened with what there is by then, and says what it has to of it. If it can't be told whether it's another launch, it says nothing; and the next one does"""
    for other, noted in ((True, True), (True, False), (False, True), (False, False)):
        p, a = B.plugin(), in_place()
        with fails_to_open(noted) as was:
            go(a, SHORT, p=p, end=False)
        assert was, "it failed"
        like = []
        closes(in_place(), SHORT, "_reconsider", like.append)
        edit(a, **OFFERS["fewer, from sessions like this one"](like[0]))
        start = m.Plugin._on_start

        async def unknown(self, app):  # (its processes can't be read)
            self._starts = {}
            return await start(self, app)
        if not other:
            m.Plugin._on_start = unknown
        try:
            go(a, SHORT, p=p)
        finally:
            m.Plugin._on_start = start
        eq([entry(a).get("new"), entry(a)["watts"]], [None, 16] if other else [["watts"], 13], (other, noted))
        go(a, SHORT, p=p)
        eq([entry(a).get("new"), entry(a)["watts"]], [None, 16], (other, noted, "the next one"))


@test
def opened_again_with_no_reload():
    """It's the one noted, though this backend didn't find it open: another one that was there, or itself once more because the first time failed half way. It goes by the marks too"""
    like = []
    closes(in_place(), SHORT, "_reconsider", like.append)
    offer = OFFERS["fewer, from sessions like this one"](like[0])
    a = in_place()
    then = reloaded(a, SHORT, before=lambda: edit(a, **offer), fresh=False)
    eq(whats_said(entry(a)), whats_said(then))
    a = in_place()
    reloaded(a, SPARE, fresh=False)
    eq(len(entry(a)["votes"]), 1, "nothing changed")
    # the watcher's own second try; the first one may not have been able to note it either
    for changes, noted in ((True, True), (False, True), (True, False), (False, False)):
        a, p = in_place(), B.plugin()
        with fails_to_open(noted) as was:
            go(a, SHORT, p=p, end=False)
        assert was and bool(noted_open(a)) == noted, "it failed once it was noted, or tried to"
        if changes:
            edit(a, **offer)
        had = whats_said(entry(a))
        go(a, SHORT, p=p, launch=B.LAUNCH[a])
        eq([B.rows(a)[-1]["id"]["doubt"], whats_said(entry(a)) == had, len(entry(a)["votes"])], ["resumed" if noted else None, changes, int(not changes)], (changes, noted))


@test
def a_reload_that_isnt_identified():
    """It fails as it's looked for which one it is: nobody knows what it was opened with, whatever there is now. One seen open, that fails the same, has that in memory"""
    real = m._open_session

    def fails(*_a):
        raise ValueError("made up")
    for fresh in (True, False):
        for made, kind in ((lambda: in_place(True), SPARE), (on_offer, SHORT)):
            a = made()
            had = whats_said(entry(a))
            if fresh:
                go(a, kind, p=B.plugin(), end=False)
            m._open_session = fails
            try:
                go(a, kind, p=B.plugin(fresh=fresh), **({"launch": B.LAUNCH[a]} if fresh else {}))
            finally:
                m._open_session = real
            eq([whats_said(entry(a)) == had, B.rows(a)[-1]["id"]["doubt"]], [fresh, "unseen"], kind)


@contextlib.contextmanager
def of_its_own():
    """The other backend of this test plays another launch: what it notes of it isn't where this one's is"""
    was = m.OPEN_SESSIONS
    m.OPEN_SESSIONS = was.with_name("other") / was.name
    try:
        yield
    finally:
        m.OPEN_SESSIONS = was


@test
def a_reload_and_another_process():
    """The other one learns for real from two sessions of its own, with this one's open"""
    def learns_():
        def work(says):
            with of_its_own():
                go(a, SPARE, SPARE)
        Backend(work).end()
    for kind in (SPARE, SHORT):
        a = in_place()
        then = reloaded(a, kind, before=learns_)
        assert then["new"] and then["unspent"] and then["watts"] < 16, then
        eq(whats_said(entry(a)), whats_said(then), kind)
    go(a, SHORT)
    eq([entry(a).get("new"), entry(a)["watts"]], [None, 16], "one opened with it there does take it back")


@contextlib.contextmanager
def unread(path, error=OSError(5, "Input/output error")):
    """That file can't be read"""
    read = Path.read_text

    def fails(p, *x, **k):
        if p == path:
            raise error
        return read(p, *x, **k)
    Path.read_text = fails
    try:
        yield
    finally:
        Path.read_text = read


@test
def a_reload_with_nothing_to_go_by():
    """An older version's note, one that makes no sense, none, or another launch's: the session is recorded, and neither votes nor takes anything back, even if nothing changed. What there is now is never taken for what there was; and the next session teaches"""
    odd = [{"offer": x} for x in (None, "x", [], ["a" * 32], ["a" * 32, 3], ["A" * 32, "b" * 32], {"0": 1}, 7)]
    cases = [*((f"{k}", lambda a, k=k: note(a, **k), "resumed") for k in odd),
             ("another's marks", lambda a: note(a, offer=["a" * 32, "b" * 32]), "resumed"),
             ("another session's name", lambda a: note(a, sid="0" * 16), "resumed"),
             ("another launch", lambda a: note(a, launch="0" * 16), "unseen"),
             ("an unknown launch", lambda a: note(a, launch=None), "unseen"),
             ("no note", lambda a: m.OPEN_SESSIONS.unlink(), "unseen"),
             ("damaged", lambda a: m.OPEN_SESSIONS.write_text("{"), "unseen")]
    for name, does, doubt in cases:
        for kind, made in ((SPARE, lambda: in_place(True)), (SHORT, on_offer)):
            a = made()
            had = whats_said(entry(a))
            reloaded(a, kind, before=lambda: does(a), doubt=doubt)
            eq(whats_said(entry(a)), had, (name, kind))
        a = in_place()
        reloaded(a, SPARE, before=lambda: does(a), times=2, doubt="resumed")  # (by the second time there's one of the first's, that says it doesn't know)
        eq(entry(a)["votes"], [], (name, "twice"))
        go(a, SPARE)
        eq(len(entry(a)["votes"]), 1, (name, "the next one"))


@test
def a_reload_that_cant_read():
    """The note, or what's learned, can't be read just then. And what was learned couldn't be read as it was opened: there's nothing noted to go by later, though it can be read by then"""
    a = in_place()
    reloaded(a, SPARE, opens=unread(m.OPEN_SESSIONS), doubt="unseen")
    eq(entry(a)["votes"], [])
    for made, kind in ((lambda: in_place(True), SPARE), (on_offer, SHORT)):
        a, real = made(), m._tune_kept
        had = whats_said(entry(a))

        def kept(app):
            with unread(m.TUNE_FILE):
                return real(app)
        m._tune_kept = kept
        try:
            reloaded(a, kind)
            eq(whats_said(entry(a)), had, "nor at its close")
            go(a, kind, p=B.plugin(), end=False)
        finally:
            m._tune_kept = real
        assert "offer" not in noted_open(a)
        go(a, kind, p=B.plugin(fresh=True), launch=B.LAUNCH[a])
        eq(whats_said(entry(a)), had)


@test
def a_reload_it_couldnt_be_noted_for():
    """No room, or another one has the turn, as it's opened: the session goes on as ever if it isn't loaded again; and if it is, there's nothing to go by"""
    write = m._write_atomic

    def full(path, text):
        if path == m.OPEN_SESSIONS:
            raise OSError(28, "No space left on device")
        return write(path, text)

    @contextlib.contextmanager
    def no_room():
        m._write_atomic = full
        try:
            yield
        finally:
            m._write_atomic = write

    @contextlib.contextmanager
    def taken():
        was, m.OPEN_WAIT = m.OPEN_WAIT, 0.1
        try:
            with m.filesafe.turn(m.OPEN_SESSIONS.parent):
                yield
        finally:
            m.OPEN_WAIT = was
    for name, cant in (("no room", no_room), ("taken", taken)):
        a = in_place()
        with cant():
            go(a, SPARE)
        eq(len(entry(a)["votes"]), 1, name)
        a = in_place()
        with cant():
            go(a, SPARE, p=B.plugin(), end=False)
        go(a, SPARE, p=B.plugin(fresh=True), launch=B.LAUNCH[a])
        eq([entry(a)["votes"], B.rows(a)[-1]["id"]["doubt"]], [[], "unseen"], name)


@test
def an_estimate_isnt_told_by_marks():
    """What's recommended comes from another place: it may be another by more than what the marks say, so a session that was already open says nothing of it"""
    for again in (False, True):
        a = in_place()
        d = json.loads(m.TUNE_FILE.read_text())
        d[str(a)] = {k.replace("|bat", "|ac"): v for k, v in d[str(a)].items()}
        m.TUNE_FILE.write_text(json.dumps(d))
        assert m._tune_get(a, GOAL).get("inherited")
        limit = m._tune_get(a, GOAL).get("watts") or 16
        m._set_last(a, steam={**(m._get_last(a) or {}).get("steam", {}), "watts": limit})
        if again:
            go(a, SPARE, p=B.plugin(), end=False)
            go(a, SPARE, p=B.plugin(fresh=True), launch=B.LAUNCH[a])
        else:
            go(a, SPARE)
        eq(len([v for e in json.loads(m.TUNE_FILE.read_text())[str(a)].values() for v in e.get("votes") or []]), 0 if again else 1, again)


@test
def a_late_close_leaves_the_newer_note():
    """The old backend closes what a newer one has: its note, with what the session was opened with, goes on there, whole, even if it's written right as the old one was about to; and another game's too"""
    a = in_place()
    old, new = B.plugin(), B.plugin(fresh=True)
    go(a, SPARE, p=old, end=False)
    first = noted_open(a)
    go(a, SPARE, p=new, end=False, launch=B.LAUNCH[a])
    eq([noted_open(a)["part"], noted_open(a)["offer"], noted_open(a)["sid"]], [2, first["offer"], first["sid"]])
    B.run(old._on_exit(a))
    eq([noted_open(a)["part"], noted_open(a)["offer"]], [2, first["offer"]])
    B.run(new._on_exit(a))
    eq(noted_open(a), None)
    # both at once: whoever comes second waits, and nobody's is written over
    a, b, now, real = in_place(), in_place(), Gate(), m._note_open
    go(a, SPARE, p=old, end=False)
    other = Backend(lambda says: (now.wait(), go(b, SPARE, p=B.plugin(), end=False), says("noted", bool(noted_open(b)))))  # (begun before anybody has the turn: a fork would take it along)

    def meanwhile(d):
        now.open()
        time.sleep(1)  # (for it to have come to it, if nothing stopped it)
        return real(d)
    m._note_open = meanwhile
    try:
        B.run(old._on_exit(a))
    finally:
        m._note_open = real
    eq([other.end(), noted_open(a), sorted(noted_open(b))], [[["noted", True]], None, ["launch", "offer", "part", "sid"]])


@test
def whats_noted_of_it():
    """Two marks and nothing else: no watts, graphics, votes, notes nor dates; another session's of the very same are others; and none of it's left once it's closed, nor in the session's record"""
    a = on_offer()
    seen = []
    for _ in range(2):
        p = B.plugin()
        go(a, SHORT, p=p, end=False)
        n = noted_open(a)
        seen.append(n["offer"])
        eq([sorted(n), len(n["offer"]), {len(x) for x in n["offer"]}], [["launch", "offer", "part", "sid"], 2, {32}])
        edit(a, votes=[{"kind": "ok"}], at=1, note={"kind": "x"}, settled=True)
        eq(m._offer_print([n["sid"], p._sessions[a]["who"]], m._tune_kept(a)), n["offer"], "nor does it go by any of that")
        p._sessions.clear()
    assert not set(seen[0]) & set(seen[1]) and seen[0][0] != seen[0][1], seen
    a = in_place()
    reloaded(a, SPARE)
    eq([noted_open(a), [x for x in ("offer", "tune0") if x in json.dumps(B.rows(a)[-1])], sorted(B.rows(a)[-1]["id"])], [None, [], ["doubt", "launch", "part", "sid"]])


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__, flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:900], flush=True)
        finally:
            for x in list(ALIVE):
                x.kill(), x._gone()
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
