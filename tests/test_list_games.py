"""What the list of games takes: installs.json, that has a row for each game, is worked out again only when it says something else, and all that's told and noted is the same. By counting, never by time.
Made-up games (test_diagnosis_preview.py's folder): no hardware, no Steam.  Usage: python3 tests/test_list_games.py"""
import asyncio
import json
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_diagnosis_preview as T  # noqa: E402

m, B, eq, for_now, Asked, played = T.m, T.B, T.eq, T.for_now, T.Asked, T.played
T.TESTS.clear()  # (only the ones here are run)
test = T.test


def listed(p=None) -> list:
    m._PROOFS_SEEN.clear()
    m.installs._parsed = (None, None, None)
    return asyncio.run((p or m.Plugin()).list_games())


def each_time():
    """installs.json as it was read before: worked out at every call"""
    return for_now(m, "_installs_read", lambda: m.json.loads(m.INSTALLS.read_text()))


@test
def its_worked_out_again_only_when_it_says_something_else():
    for n in (1, 3, 9):
        with played(n) as ids:
            for a in ids:
                m._last_file(a).write_text(json.dumps({"preset": B.GOAL, "goal_key": B.GOAL}))
            start = m.INSTALLS.read_bytes()
            with each_time():
                was = [listed(), json.loads(m.INSTALLS.read_text()), listed()]
            m.INSTALLS.write_bytes(start)
            wrote, real_text = [], m.INSTALLS.read_text  # (not the counted one)
            with for_now(m, "_write_atomic", lambda f, *x, **k: (wrote.append(Path(f).name), real(f, *x, **k))[1]) as real, Asked()() as took:
                first, one = listed(), took["worked"]
                notes = json.loads(real_text())
                eq(wrote, ["installs.json"] * n, "where each one is gets noted, as ever")
                again, two = listed(), took["worked"] - one
                eq(len(wrote), n, "and once")
            eq([first, notes, again], was, "the same is told and noted as working it out each time")
            eq([len(first), all(x["eval"] for x in first)], [n, True])
            assert one <= n + 2, f"{one} for {n} games and {n} notes"
            assert two <= 2, f"{two} with nothing noted: once in the loop and once in its thread, whatever the games"
            assert took["read"] >= 20 * n, "it's still read for each"


@test
def shortcuts_too():
    seen = []
    for n in (2, 6):
        with played(1):
            sh = [T.shortcut(500 + 10 * n + i) for i in range(n)]
            T.opens(**{f"a{a}": T.program(f"L{a}") for a in sh})
            with for_now(m, "_game_ids", lambda every, sh=sh: set(sh)):
                listed()
                with each_time():
                    was = listed()
                with Asked()() as took:
                    eq(listed(), was)
                    seen.append(took["worked"])
            eq([len(was), any(x.get("unsettled") for x in was)], [n, False])
            for a in sh:
                m._last_file(a).unlink()
            T.opens(**{f"a{a}": None for a in sh})
    eq([seen[0] == seen[1], seen[0] <= 3], [True, True], seen)


@test
def its_only_of_that_list_and_never_kept():
    async def go():
        p, at = m.Plugin(), []
        inside, go_on = threading.Event(), threading.Event()

        def look(a, *x, **k):
            at.append((m._INSTALLS_SAID.get(), m._ONLY_LOOKING.get()))
            inside.set()
            go_on.wait(10)
            return real(a, *x, **k)
        with for_now(m, "_game_eval", look) as real:
            one = asyncio.ensure_future(p.list_games())
            await asyncio.to_thread(inside.wait, 10)
            eq(m._INSTALLS_SAID.get(), None, "whoever else asks meanwhile works it out as ever")
            two = asyncio.ensure_future(p.list_games())
            while len(at) < 2:
                await asyncio.sleep(0.001)
            eq([at[0][0] is at[1][0], at[0][1], at[1][1]], [False, False, False], "two lists at once share nothing, and what they look at is noted")
            two.cancel()
            go_on.set()
            eq([isinstance(x, asyncio.CancelledError) for x in await asyncio.gather(one, two, return_exceptions=True)], [False, True])
        eq(m._INSTALLS_SAID.get(), None)

        async def bad():
            raise OSError("made up")
        with for_now(p, "_list_games", bad):
            for f in (p.list_games, p.list_games):
                try:
                    await f()
                    raise AssertionError("it's told")
                except OSError:
                    eq(m._INSTALLS_SAID.get(), None, "nor after one that fails")
    with played(3):
        asyncio.run(go())
        with Asked()() as took:
            m._install_note(1), m._install_note(1)
            eq(took["worked"], 2, "and out of it everything's as ever")


@test
def what_others_note_meanwhile_is_seen_and_isnt_written_over():
    """As the second one's looked at somebody else changes them all, with the same size and the same time; and each one looked at notes something of its own"""
    with played(4) as ids:
        listed()
        rows = json.loads(m.INSTALLS.read_text())
        f, got, same = m.INSTALLS, [], []
        f.write_text(json.dumps({k: {**v, "told": 1} for k, v in rows.items()}))
        st = f.stat()

        def look(a, *x, **k):
            nonlocal st
            if len(got) == 1:
                f.write_text(f.read_text().replace('"told": 1', '"told": 2'))
                m.os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
                same.append([f.stat().st_mtime_ns == st.st_mtime_ns, f.stat().st_ino == st.st_ino])
            got.append([m._install_note(b).get("told") for b in ids])
            m._install_note(a, mine=len(got))
            got[-1].append(m._install_note(a)["mine"])
            if len(got) == 1:
                f.write_text(f.read_text())  # (in its place again, for the next change to be of the same file)
                st = f.stat()
            return real(a, *x, **k)

        with for_now(m, "_game_eval", look) as real:
            eq(len(listed()), len([a for a in ids if m._last_file(a).exists() or m._load_profile(a)]))
        n = len(got)
        eq([got, same], [[[1] * 4 + [1]] + [[2] * 4 + [k + 1] for k in range(1, n)], [[True, True]]])
        assert n >= 3, n
        now = json.loads(f.read_text())
        eq([sorted(v["mine"] for v in now.values() if "mine" in v), {v["told"] for v in now.values()}, all({**rows[k], **v} == v for k, v in now.items())], [list(range(1, n + 1)), {2}, True], "nothing of anybody's is lost")


@test
def what_couldnt_be_written_isnt_taken_for_noted():
    with played(2) as ids:
        tries, said = [], []

        def full(f, *x, **k):
            tries.append(Path(f).name)
            if len(tries) == 1:
                raise OSError(28, "made up")
            return real(f, *x, **k)

        def look(a, *x, **k):
            for _ in range(2):
                try:
                    said.append(m._install_note(ids[0], mine=7)["mine"])
                except OSError:
                    said.append(m._install_note(ids[0]).get("mine"))
            return was(a, *x, **k)
        listed()
        with for_now(m, "_write_atomic", full) as real, for_now(m, "_game_eval", look) as was:
            listed()
        eq([said[:2], tries, json.loads(m.INSTALLS.read_text())[str(ids[0])]["mine"]], [[None, 7], ["installs.json"] * 2, 7], "with no room the first time, it's tried again")


if __name__ == "__main__":
    T.main()
