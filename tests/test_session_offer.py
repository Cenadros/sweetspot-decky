"""A session says something of what it was played with. Another process may learn something else as it's going on, or as it's being closed: that offer isn't noted as in place by it, nor taken back, nor voted on.
Made-up games, closed by the backend's own steps.  Usage: python3 tests/test_session_offer.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from origin_bench import m  # noqa: E402
from test_origin_real import B, GOAL, SHORT, SPARE, eq, game, go  # noqa: E402
from test_two_backends import ALIVE, Backend  # noqa: E402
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
