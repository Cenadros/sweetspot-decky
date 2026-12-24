"""What Optimize writes, whole: one file reached by two paths, and Unreal's second place for its quality groups (docs/design/b02/WRITER.md).
Made-up games in a folder of this run's own, that's checked for room and removed at the end; the backend is the real one, from the profile to the
copy, the write and Restore. No network, no processes, no real library.  Usage: python3 tests/test_writer.py"""
import asyncio
import atexit
import itertools
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _blocked(*a, **k):
    raise OSError("blocked in tests")


subprocess.run = subprocess.Popen = subprocess.check_output = _blocked
socket.socket.connect = socket.create_connection = _blocked
if not hasattr(time, "CLOCK_BOOTTIME"):  # macOS, tests only
    time.CLOCK_BOOTTIME, _clock = -7, getattr(time, "clock_gettime", None)
    time.clock_gettime = lambda c: time.monotonic() if c == time.CLOCK_BOOTTIME else _clock(c)
OWN = Path(tempfile.mkdtemp(prefix="sweetspot-writer-")).resolve()  # (the temporary folder may be behind a link itself: the only ones here are the made-up ones)
atexit.register(shutil.rmtree, OWN, True)
if shutil.disk_usage(OWN).free < 100 << 20:
    raise SystemExit("Not enough room for the made-up games: 100 MB")
tempfile.tempdir = str(OWN)  # all that this run makes, test_device.py's consoles included, is in it
os.environ.update(HOME=str(OWN / "home"), DECKY_PLUGIN_SETTINGS_DIR=str(OWN / "settings"))
for _k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ.pop(_k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_device as t  # noqa: E402
from temps_made import Made  # noqa: E402

os.environ["SWEETSPOT_SYSROOT"] = str(t.ROOTS["rog_ally_x"])
m = t.import_main()
for _d in (m.HOME, m.STEAM, m.BACKUP_DIR, m.OVERRIDES_DIR, t.TMP):
    assert _d.resolve().is_relative_to(OWN.resolve()), _d
os.environ["HOME"] = str(m.HOME)
m._game_running = lambda a: False
m._situation = lambda: "bateria"
m._http_json = lambda *a, **k: None
m.CLOSED_QUIET_S = 0
m.ludusavi.DATA, m.ludusavi.FRESH = OWN / "no-index", OWN / "no-index"
m.PROFILES_DIR = OWN / "profiles"
m.PROFILES_DIR.mkdir(parents=True)

TESTS, _ID = [], itertools.count(1777000)
VIDEO = "[Video]\nShadowQuality=3\nReflectionQuality=3\nVSync=true\n"
S, R, V = "Video/ShadowQuality", "Video/ReflectionQuality", "Video/VSync"
GOAL = "equilibrado"


def test(fn):
    TESTS.append(fn)
    return fn


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def run(coro):
    return asyncio.run(coro)


def user(appid) -> Path:
    return m.STEAM / f"steamapps/compatdata/{appid}/pfx/drive_c/users/steamuser"


def game(files: dict, entries=None) -> int:
    """A made-up Steam game: {path under its user folder: text}, and a checked profile that writes entries, if given."""
    a = next(_ID)
    (m.STEAM / f"steamapps/common/Game{a}").mkdir(parents=True)
    (m.STEAM / f"steamapps/appmanifest_{a}.acf").write_text(f'"AppState"\n{{\n"appid" "{a}"\n"name" "Game{a}"\n"installdir" "Game{a}"\n"buildid" "1"\n}}\n')
    for rel, text in files.items():
        p = user(a) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    if entries:
        (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({
            "appid": a, "name": f"Game{a}", "adapter_verified": True, "capture": {"file": entries[0]["file"], "format": "ini", "keys": [e["key"] for e in entries], "method": "manual"},
            "presets": {GOAL: {"files": entries, "tdp_w": 15}}}))
    return a


def entry(key, value, rel="Docs/a.ini", **k):
    return {"file": "{user}/" + rel, "format": "ini", "key": key, "value": value, "label": k.pop("label", key), **k}


def done_with(appid):
    """One of many, already looked at: with thousands of games in the library each one takes longer."""
    for p in (m.STEAM / f"steamapps/appmanifest_{appid}.acf", m.PROFILES_DIR / f"{appid}.json"):
        p.unlink()
    for p in (m.STEAM / f"steamapps/compatdata/{appid}", m.STEAM / f"steamapps/common/Game{appid}", m.BACKUP_DIR / str(appid), OWN / f"moved-{appid}", OWN / f"theirs-{appid}"):
        assert p.parent.resolve().is_relative_to(OWN.resolve())
        p.unlink() if p.is_symlink() else shutil.rmtree(p, ignore_errors=True)


def link(appid, name, to):
    (user(appid) / name).symlink_to(user(appid) / to)


def tree(appid) -> dict:
    """All there is of a game and of what's noted of it: names, contents and links."""
    out = {}
    for root in (user(appid), m.BACKUP_DIR / str(appid)):
        for p in sorted(root.rglob("*")):
            out[str(p.relative_to(OWN))] = os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None
    return out


def optimize(appid) -> dict:
    return run(m.Plugin().apply_graphics(appid, GOAL))


def said(appid, rel, key):
    return m._get_ini((user(appid) / rel).read_text(), key)


# ---------------------------------------------------------------- one file by two paths

BOTH = [entry(S, "2", "Docs/a.ini"), entry(V, "false", "Documents/a.ini")]


def refused(a, what=""):
    """Not a byte is touched: no write, no copy, no journal, nor what's noted as applied; and it's said clearly."""
    before, noted = tree(a), (m._get_last(a), m._get_applied(a))
    r = optimize(a)
    eq([r["ok"], r["code"], r["rolled_back"], r["error"]], [False, "same_file", True, m.tr("err.write.same_file")], what)
    eq(tree(a), before, what)
    eq((m._get_last(a), m._get_applied(a)), noted, what)
    assert not m._journal(a).exists() and not m._stamps(a), what
    return r


@test
def a_linked_folder_is_refused_before_anything():
    for order in (BOTH, BOTH[::-1]):
        a = game({"Docs/a.ini": VIDEO}, order)
        link(a, "Documents", "Docs")
        refused(a)
        refused(a, "asked again")
        eq(m._op_get(a), {"graphics": "same_file"}, "kept as something that needs the player's attention")
    assert "mismo archivo" in m.i18n.ES["err.write.same_file"] and "same file" in m.i18n.EN["err.write.same_file"]


@test
def a_link_to_the_file_and_two_names_of_it():
    """Before, this one said it went well, lost one of the changes and broke the link."""
    for make in (lambda a: link(a, "Docs/b.ini", "Docs/a.ini"), lambda a: os.link(user(a) / "Docs/a.ini", user(a) / "Docs/b.ini"), lambda a: (link(a, "Mid", "Docs"), link(a, "Docs/b.ini", "Mid/a.ini"))):
        for order in (1, -1):
            a = game({"Docs/a.ini": VIDEO}, [entry(S, "2", "Docs/a.ini"), entry(V, "false", "Docs/b.ini")][::order])
            make(a)
            refused(a)


@test
def one_that_isnt_there_yet():
    es = [entry(S, "2", "Docs/new.ini", create=True), entry(V, "false", "Documents/new.ini", create=True)]
    a = game({"Docs/other.ini": VIDEO}, es)
    link(a, "Documents", "Docs")
    refused(a)


@test
def the_ordinary_ones_go_on():
    """Two files, one with a linked folder that leads elsewhere, one file by one linked path, and the same path written in two ways."""
    a = game({"Docs/a.ini": VIDEO, "Other/a.ini": VIDEO}, [entry(S, "2", "Docs/a.ini"), entry(V, "false", "Documents/a.ini")])
    link(a, "Documents", "Other")
    before = {k: v for k, v in tree(a).items() if "backups" not in k}
    r = optimize(a)
    eq([r["ok"], r["files"], said(a, "Docs/a.ini", S), said(a, "Docs/a.ini", V), said(a, "Other/a.ini", S), said(a, "Other/a.ini", V)], [True, 2, "2", "true", "3", "false"])
    assert (user(a) / "Documents").is_symlink()
    assert run(m.Plugin().restore_last(a))["ok"]
    eq({k: v for k, v in tree(a).items() if k in before}, before, "byte for byte, links included")
    a = game({"Docs/a.ini": VIDEO}, [entry(S, "2", "Documents/a.ini"), entry(V, "false", "Documents/a.ini")])
    link(a, "Documents", "Docs")
    r = optimize(a)
    eq([r["ok"], r["files"], said(a, "Docs/a.ini", S), said(a, "Docs/a.ini", V)], [True, 1, "2", "false"])
    assert run(m.Plugin().restore_last(a))["ok"] and (user(a) / "Docs/a.ini").read_text() == VIDEO
    a = game({"Docs/a.ini": VIDEO}, [entry(S, "2", "Docs/a.ini"), {**entry(V, "false"), "file": "{prefix}/drive_c/users/steamuser/Docs/a.ini"}])
    r = optimize(a)
    eq([r["ok"], r["files"], said(a, "Docs/a.ini", S), said(a, "Docs/a.ini", V)], [True, 1, "2", "false"], "it's one path, said in two ways")


@test
def linked_after_optimizing_restore_still_goes_back():
    """Its folder leads elsewhere now: nothing is touched and the copy stays, as ever; and once it's as it was, it goes back whole."""
    for order in (1, -1):
        a = game({"Docs/a.ini": VIDEO, "Documents/a.ini": VIDEO + "Other=1\n"}, BOTH[::order])
        first = {k: v for k, v in tree(a).items()}
        assert optimize(a)["ok"]
        kept = (user(a) / "Documents/a.ini").read_bytes()
        shutil.rmtree(user(a) / "Documents")
        link(a, "Documents", "Docs")
        before = tree(a)
        r = run(m.Plugin().restore_last(a))
        eq([r["ok"], r["code"], r["rolled_back"], tree(a)], [False, "outside", True, before])
        (user(a) / "Documents").unlink()
        (user(a) / "Documents").mkdir()
        (user(a) / "Documents/a.ini").write_bytes(kept)
        assert run(m.Plugin().restore_last(a))["ok"]
        eq({k: v for k, v in tree(a).items() if k in first}, first)


@test
def a_copy_that_names_one_file_twice():
    """Taken by an earlier version: whichever name comes first, every one of them ends as the copy has it, all or nothing, and a link goes on
    being one. If its parts don't agree, none is chosen."""
    def folder(a):
        link(a, "Documents", "Docs")
        return "Documents/a.ini"

    def file(a):
        link(a, "Docs/b.ini", "Docs/a.ini")
        return "Docs/b.ini"

    def name(a):
        os.link(user(a) / "Docs/a.ini", user(a) / "Docs/b.ini")
        return "Docs/b.ini"
    for make in (folder, file, name):
        for order in (1, -1):
            for agree in (True, False):
                a = game({"Docs/a.ini": VIDEO}, [entry(S, "2", "Docs/a.ini")])
                paths = [user(a) / "Docs/a.ini", user(a) / make(a)][::order]
                stamp = m._snapshot(a, {p: None for p in paths}, "optimize", GOAL)
                copy = m.BACKUP_DIR / str(a) / stamp
                m.filesafe.promote(copy)
                if not agree:
                    (copy / "1.bak").write_text(VIDEO + "Other=1\n")
                with open(user(a) / "Docs/a.ini", "w") as f:  # in place, as a game does: its other name is still its own
                    f.write(VIDEO.replace("=3", "=1"))
                before, what = tree(a), f"{make.__name__} {order} {agree}"
                r = run(m.Plugin().restore_backup(a, stamp))
                if agree:
                    eq([r["ok"], [p.read_text() for p in paths]], [True, [VIDEO, VIDEO]], f"{what} {r}")
                    eq([(user(a) / "Documents").is_symlink(), (user(a) / "Docs/b.ini").is_symlink()], [make is folder, make is file], what)
                else:
                    eq([r["ok"], r.get("code"), r.get("rolled_back"), tree(a)], [False, "same_file", True, before], what)
                assert not m._journal(a).exists() and stamp in m._stamps(a), what


@test
def which_paths_are_one_file():
    fs, d = m.filesafe, Path(tempfile.mkdtemp(dir=OWN))
    for x in ("A", "B"):
        (d / x).mkdir()
        (d / x / "f.ini").write_text("same")
    (d / "L").symlink_to(d / "A")
    (d / "A/g.ini").symlink_to(d / "A/f.ini")
    (d / "A/dead.ini").symlink_to(d / "B/none.ini")
    (d / "loop").symlink_to(d / "loop")
    a, b, la, ga = d / "A/f.ini", d / "B/f.ini", d / "L/f.ini", d / "A/g.ini"
    eq([fs.one_file(x) for x in ([a, b], [a], [], [a, a], [d / "loop", d / "loop/x"], [d / "no/f.ini", d / "nor/f.ini"])], [[]] * 6, "the same contents aren't the same file")
    eq([fs.one_file(x) for x in ([la, a], [a, b, la, ga], [d / "L/new.ini", d / "A/new.ini"], [d / "A/dead.ini", d / "B/none.ini"])], [[[la, a]], [[a, la, ga]], [[d / "L/new.ini", d / "A/new.ini"]], [[d / "A/dead.ini", d / "B/none.ini"]]])
    eq([list(fs.once(dict.fromkeys(x, b"1"))) for x in ([la, a], [ga, a], [ga, la, b], [a, b])], [[la], [ga], [ga, b], [a, b]], "either name: what's written is the file")
    eq(list(fs.once({la: b"1", a: b"2"})), [la, a])
    for bad in ({la: b"1", a: b"1"}, {la: b"1", a: b"2"}, {ga: b"1", a: b"2"}):
        try:
            fs.preflight(bad)
            raise AssertionError(str(bad))
        except fs.Failed as f:
            eq([f.code, f.rolled_back], ["same_file", True])
    fs.preflight({a: b"1", b: b"2"})


@test
def linked_while_it_was_writing():
    """The folder becomes a link between the first look and the write: nothing is left half done."""
    a = game({"Docs/a.ini": VIDEO, "Documents/a.ini": VIDEO}, BOTH)
    real = m._snapshot

    def then_linked(*x, **k):
        s = real(*x, **k)
        shutil.rmtree(user(a) / "Documents")
        link(a, "Documents", "Docs")
        return s
    m._snapshot = then_linked
    try:
        r = optimize(a)
    finally:
        m._snapshot = real
    eq([r["ok"], r["code"], r["rolled_back"], (user(a) / "Docs/a.ini").read_text(), m._journal(a).exists(), m._stamps(a)], [False, "same_file", True, VIDEO, False, []], str(r))


@test
def one_left_halfway_by_an_earlier_version_goes_back():
    """Its journal names one file by two paths: whichever comes first, it's put back as the copy has it."""
    fs = m.filesafe
    for order in (1, -1):
        d = Path(tempfile.mkdtemp(dir=OWN))
        (d / "Docs").mkdir()
        (d / "Docs/a.ini").write_text(VIDEO)
        (d / "Documents").symlink_to(d / "Docs")
        paths = [d / "Docs/a.ini", d / "Documents/a.ini"][::order]
        fs.backup(d / "copy", paths, {})
        written = {str(p): f"new {n}".encode() for n, p in enumerate(paths)}
        for last in paths:
            (d / "Docs/a.ini").write_bytes(written[str(last)])
            fs._write_journal(d / "journal.json", {"copy": str(d / "copy"), "own_copy": True, "files": [str(p) for p in paths], "owner": fs._owner(), "state": "replacing",
                                                   "written": {p: fs._digest(v) for p, v in written.items()}, "meta": {}})
            r = fs.recover(d / "journal.json")
            eq([(d / "Docs/a.ini").read_text(), r["rolled_back"], (d / "journal.json").exists()], [VIDEO, True, False], f"{order} {r}")


# ---------------------------------------------------------------- a path that is a link, and leads elsewhere since

WROTE = VIDEO.replace("ShadowQuality=3", "ShadowQuality=2")  # what Optimize leaves with one entry


def linked(extra=(), **more):
    """A game whose settings path is a link to its file, and another file with everything SweetSpot might take for its own."""
    a = game({"Docs/real.ini": VIDEO, "Docs/plain.ini": VIDEO, **more}, [entry(S, "2", "Docs/a.ini"), *extra])
    link(a, "Docs/a.ini", "Docs/real.ini")
    return a


def redirect(a, how, text):
    """The link is made to lead to somebody else's file, or nowhere. → that file, or None."""
    p = user(a) / "Docs/a.ini"
    p.unlink()
    to = {"other": user(a) / "Docs/other.ini", "outside": OWN / f"foreign-{a}.ini", "nowhere": user(a) / "Docs/gone.ini"}[how]
    if how != "nowhere":
        to.write_text(text)
    p.symlink_to(to)
    return to if how != "nowhere" else None


@test
def a_link_goes_on_being_one():
    """Before, Optimize put a file in the link's place, the game's own stayed as it was, and Restore refused to go back."""
    a = linked()
    first = tree(a)
    r = optimize(a)
    eq([r["ok"], (user(a) / "Docs/a.ini").is_symlink(), (user(a) / "Docs/real.ini").read_text()], [True, True, WROTE])
    assert run(m.Plugin().restore_last(a))["ok"]
    eq({k: v for k, v in tree(a).items() if k in first}, first)
    # a link to a link, and one that takes it out of the game's folders
    a = game({"Docs/real.ini": VIDEO}, [entry(S, "2", "Docs/a.ini")])
    link(a, "Docs/mid.ini", "Docs/real.ini")
    link(a, "Docs/a.ini", "Docs/mid.ini")
    assert optimize(a)["ok"] and (user(a) / "Docs/mid.ini").is_symlink() and (user(a) / "Docs/real.ini").read_text() == WROTE
    assert run(m.Plugin().restore_last(a))["ok"] and (user(a) / "Docs/real.ini").read_text() == VIDEO
    for how in ("outside", "nowhere"):
        a = linked()
        other, before = redirect(a, how, VIDEO), None
        before = tree(a), other and other.read_bytes()
        r = optimize(a)
        eq([r["ok"], r["code"] in ("outside", "file_missing"), (tree(a), other and other.read_bytes())], [False, True, before], f"{how} {r}")


@test
def redirected_since_the_copy_restore_touches_nothing():
    """Whatever the other file holds, what SweetSpot wrote and what the copy holds included: neither it, the link, nor the copy."""
    for how in ("other", "outside", "nowhere"):
        for text in (WROTE, VIDEO, "[Theirs]\nA=1\n"):
            for extra in ((), [entry(V, "false", "Docs/plain.ini")]):
                a = linked(extra)
                assert optimize(a)["ok"]
                other = redirect(a, how, text)
                before, stamps = tree(a), m._stamps(a)
                for go in (lambda: m.Plugin().restore_last(a), lambda: m.Plugin().restore_backup(a, stamps[0])):
                    r = run(go())
                    eq([r["ok"], tree(a), m._stamps(a), other and other.read_text()], [False, before, stamps, other and text], f"{how} {text!r} {r}")
                    assert "copia se conserva" in r["error"] or how == "nowhere", r
                # led back to where it was, it can
                (user(a) / "Docs/a.ini").unlink()
                link(a, "Docs/a.ini", "Docs/real.ini")
                assert run(m.Plugin().restore_last(a))["ok"]
                eq([(user(a) / f"Docs/{n}.ini").read_text() for n in ("real", "plain")], [VIDEO, VIDEO])


@test
def redirected_a_copy_that_names_it_twice():
    for how in ("other", "outside", "nowhere"):
        for order in (1, -1):
            for text in (WROTE, VIDEO):
                a = linked()
                stamp = m._snapshot(a, {user(a) / n: None for n in ("Docs/real.ini", "Docs/a.ini")[::order]}, "optimize", GOAL)
                m.filesafe.promote(m.BACKUP_DIR / str(a) / stamp)
                (user(a) / "Docs/real.ini").write_text(WROTE)
                other = redirect(a, how, text)
                before = tree(a)
                r = run(m.Plugin().restore_last(a))
                eq([r["ok"], tree(a), other and other.read_text(), stamp in m._stamps(a)], [False, before, other and text, True], f"{how} {order} {r}")


class Stop(BaseException):
    """The console goes off."""


def halfway(a, at: int):
    """An Optimize cut short: after the at-th file was replaced."""
    fs, seen, real = m.filesafe, [], m.filesafe.IO.replace

    def replace(x, y):
        real(x, y)
        if str(x).endswith(".sweetspot-tmp"):
            seen.append(y)
            if len(seen) == at:
                raise Stop
    fs.IO.replace = staticmethod(replace)
    try:
        optimize(a)
        raise AssertionError("it wasn't cut short")
    except Stop:
        pass
    finally:
        fs.IO.replace = staticmethod(real)
    assert m._journal(a).exists()


@test
def cut_short_it_goes_back_through_the_link():
    for at in (1, 2):
        for order in (1, -1):
            a = linked()
            es = [entry(S, "2", "Docs/a.ini"), entry(V, "false", "Docs/plain.ini")][::order]
            f = m.PROFILES_DIR / f"{a}.json"
            d = json.loads(f.read_text())
            d["presets"][GOAL]["files"] = es
            f.write_text(json.dumps(d))
            first = {k: v for k, v in tree(a).items()}
            halfway(a, at)
            m._recover(a)
            eq([{k: v for k, v in tree(a).items() if "backups" not in k and k in first}, m._journal(a).exists()], [first, False], f"{at} {order}")
            assert not list(user(a).rglob("*.sweetspot-tmp"))


@test
def cut_short_and_redirected_nothing_is_touched():
    """The journal's own recovery, by the plugin and by filesafe alone, with a journal of now and one from before links were noted."""
    for how in ("other", "outside", "nowhere"):
        for text in (WROTE, VIDEO, "[Theirs]\nA=1\n"):
            for earlier in (False, True):
                for alone in (False, True):
                    a = linked([entry(V, "false", "Docs/plain.ini")])
                    halfway(a, 2)
                    j = m._journal(a)
                    if earlier:
                        d = json.loads(j.read_text())
                        del d["real"]
                        j.write_text(json.dumps(d))
                    copy = Path(json.loads(j.read_text())["copy"])
                    other = redirect(a, how, text)
                    mine = {p: p.read_bytes() for p in copy.glob("*.bak")}
                    kept = os.readlink(user(a) / "Docs/a.ini"), other and other.read_bytes(), (user(a) / "Docs/real.ini").read_bytes(), mine
                    what = f"{how} {text!r} {earlier} {alone}"
                    r = m.filesafe.recover(j) if alone else m._recover(a)
                    eq((os.readlink(user(a) / "Docs/a.ini"), other and other.read_bytes(), (user(a) / "Docs/real.ini").read_bytes(), {p: p.read_bytes() for p in mine if p.exists()}), kept, f"{what} {r}")
                    if not alone:
                        eq([r["rolled_back"], (user(a) / "Docs/plain.ini").read_text().split()[-1], copy.name in m._stamps(a)], [False, "VSync=false", True], f"{what}: none of them, and the copy can be gone back to")
                    assert not (alone and r["clean"]), what


@test
def two_copies_of_one_file_that_dont_agree():
    """A journal from before, with one file twice and two contents for it: nobody knows which was right."""
    for order in (1, -1):
        for earlier in (False, True):
            a = game({"Docs/a.ini": VIDEO}, [entry(S, "2")])
            link(a, "Documents", "Docs")
            paths = [user(a) / "Docs/a.ini", user(a) / "Documents/a.ini"][::order]
            stamp = m._snapshot(a, {p: b"new" for p in paths}, "optimize", GOAL)
            copy = m.BACKUP_DIR / str(a) / stamp
            (copy / "1.bak").write_text(VIDEO + "Other=1\n")
            (user(a) / "Docs/a.ini").write_text("new")
            m.filesafe._write_journal(m._journal(a), {"copy": str(copy), "own_copy": True, "files": [str(p) for p in paths], "owner": m.filesafe._owner(), "state": "replacing",
                                                      "written": {str(p): m.filesafe._digest(b"new") for p in paths}, "meta": {}, **({} if earlier else {"real": {str(p): str(p) for p in paths}})})
            r = m._recover(a)
            eq([(user(a) / "Docs/a.ini").read_text(), r["rolled_back"], stamp in m._stamps(a), len(list(copy.glob("*.bak")))], ["new", False, True, 2], str(r))
    # one of its two paths leads nowhere now: neither is taken for the game's
    a = game({"Docs/a.ini": VIDEO}, [entry(S, "2")])
    link(a, "Documents", "Docs")
    paths = [user(a) / "Docs/a.ini", user(a) / "Documents/a.ini"]
    stamp = m._snapshot(a, {p: b"new" for p in paths}, "optimize", GOAL)
    (user(a) / "Docs/a.ini").write_text("new")
    m.filesafe._write_journal(m._journal(a), {"copy": str(m.BACKUP_DIR / str(a) / stamp), "own_copy": True, "files": [str(p) for p in paths], "owner": m.filesafe._owner(), "state": "replacing",
                                              "written": {str(p): m.filesafe._digest(b"new") for p in paths}, "meta": {}})
    (user(a) / "Documents").unlink()
    link(a, "Documents", "Gone")
    r = m._recover(a)
    eq([(user(a) / "Docs/a.ini").read_text(), os.readlink(user(a) / "Documents"), r["rolled_back"], stamp in m._stamps(a)], ["new", str(user(a) / "Gone"), False, True], str(r))


class Calls:
    """filesafe's calls to the disk, counted: the at-th runs something first, and the then-th fails, or it's where the console goes off."""
    NAMES = ("replace", "copy2", "unlink", "write_bytes")

    def __init__(self, at=0, do=None, then=0, how=None):
        self.n, self.at, self.do, self.then, self.how = 0, at, do, then, how
        self.kept = []  # the temporary file that couldn't be removed, if that's what failed

    def __enter__(self):
        self.old = {k: getattr(m.filesafe.IO, k) for k in self.NAMES}
        for k, f in self.old.items():
            def call(*x, _f=f, _k=k):
                self.n += 1
                if self.n == self.at:
                    self.do()
                if self.n == self.then:
                    self.kept = [str(x[0])] if _k == "unlink" and str(x[0]).endswith(TMP_END) else []
                    raise self.how
                return _f(*x)
            setattr(m.filesafe.IO, k, staticmethod(call))
        return self

    def __exit__(self, *_):
        for k, f in self.old.items():
            setattr(m.filesafe.IO, k, staticmethod(f))


def behind(kind) -> tuple:
    """A game whose settings are behind a link: the file's, its folder's, or its whole prefix's. → (id, the link, the real file, another's)."""
    es = [entry(S, "2", "Docs/a.ini"), entry(V, "false", "Plain/b.ini")]
    a = game({"Docs/a.ini": VIDEO, "Plain/b.ini": VIDEO, "Theirs/a.ini": VIDEO}, es)
    if kind == "file":
        (user(a) / "Docs/a.ini").rename(user(a) / "Docs/real.ini")
        link(a, "Docs/a.ini", "Docs/real.ini")
        return a, user(a) / "Docs/a.ini", user(a) / "Docs/real.ini", user(a) / "Theirs/a.ini"
    if kind == "folder":
        (user(a) / "Docs").rename(user(a) / "Real")
        link(a, "Docs", "Real")
        return a, user(a) / "Docs", user(a) / "Real/a.ini", user(a) / "Theirs/a.ini"
    if kind == "plain":  # no link at all, till its folder is put behind one
        return a, user(a) / "Docs", user(a) / "Docs/a.ini", user(a) / "Theirs/a.ini"
    c, here, theirs = m.STEAM / f"steamapps/compatdata/{a}", OWN / f"moved-{a}", OWN / f"theirs-{a}"
    c.rename(here)
    shutil.copytree(here, theirs)
    c.symlink_to(here)
    rel = "pfx/drive_c/users/steamuser/Docs/a.ini"
    return a, c, here / rel, theirs / rel


def temps_by(*files) -> list:
    """Every temporary file next to the settings, in the trees these are really in."""
    return sorted({str(p) for f in files for d in {f.parent, f.parent.parent / "Plain"} for p in d.resolve().glob(f".*{TMP_END}")})


def turn(at: Path, theirs: Path, kind: str):
    """The link leads to the other one now."""
    if kind == "plain":
        at.rename(at.with_name("Kept"))
        at.symlink_to(theirs.parent)
        return
    at.unlink()
    at.symlink_to({"file": theirs, "folder": theirs.parent, "prefix": theirs.parents[5]}[kind])


@test
def whatever_moment_a_link_is_turned_nothing_of_anothers_is_touched():
    """At each call to the disk, with the console going off or the disk failing at each one after it, and then recovered: the other's file and the link
    are as they were left, and either the game's own is as it was or there's a copy to go back to, and it isn't said to be undone."""
    runs = 0
    for kind in ("file", "folder", "prefix", "plain"):
        for text in (WROTE, VIDEO, "[Theirs]\nA=1\n"):
            with Calls() as c:
                a, *_ = behind(kind)
                assert optimize(a)["ok"]
            total = c.n
            for at in range(1, total + 1):
                for then in {0, at, (at + total) // 2, total} if text == WROTE else {0, total}:
                    for how in (Stop, OSError(5, "made up")) if then else (None,):
                        a, where, mine, theirs = behind(kind)
                        theirs.write_text(text)
                        with Made(m.filesafe) as made, Calls(at, lambda: turn(where, theirs, kind), then, how) as calls:
                            try:
                                r = optimize(a)
                            except Stop:
                                r = None
                        unsure = made.unproved(m._journal(a)) if r is None else [t for t in made.there() if t in calls.kept]  # (cut short before it could be told whose it is)
                        left = m._recover(a) if r is None else None
                        what = f"{kind} {text!r} {at}/{then}/{total} {how} {r} {left}"
                        eq([theirs.read_text(), where.is_symlink(), where.resolve() in (theirs, theirs.parent, theirs.parents[5])], [text, True, True], what)
                        mine = user(a) / "Kept/a.ini" if kind == "plain" else mine
                        if mine.read_text() != VIDEO:
                            copies = [m.BACKUP_DIR / str(a) / s for s in m._stamps(a)]
                            assert any(b.read_text() == VIDEO for d in copies for b in d.glob("*.bak")), f"no way back: {what}"
                            assert not (r and r.get("rolled_back")) and not (left and left["rolled_back"]), f"said to be undone: {what}"
                        stay = temps_by(mine, theirs)
                        if kind == "plain":  # its folder has another name since: the one made in it went along, and that very one is there
                            along = made.moved(where, mine.parent)
                            assert len(along) <= (r is None), f"{what}: {along}"
                            unsure = sorted({t for t in unsure if Path(t).parent != where} | set(along))
                        assert stay == unsure, f"{what}: {stay} {unsure}"
                        done_with(a)
                        runs += 1
    assert runs > 200, runs


@test
def with_nothing_turned_each_failure_is_undone_as_ever():
    for kind in ("file", "folder", "prefix", "plain"):
        with Calls() as c:
            assert optimize(behind(kind)[0])["ok"]
        for then in range(1, c.n + 1):
            for how in (Stop, OSError(5, "made up")):
                a, where, mine, theirs = behind(kind)
                other = user(a) / "Plain/b.ini"
                with Made(m.filesafe) as made, Calls(0, None, then, how):
                    try:
                        r = optimize(a)
                    except Stop:
                        r = None
                unsure = made.unproved(m._journal(a)) if r is None else []
                if r is None:
                    m._recover(a)
                what = f"{kind} {then}/{c.n} {how} {r}"
                if not (r and r["ok"]):
                    eq([mine.read_text(), other.read_text(), m._journal(a).exists(), m._stamps(a)], [VIDEO, VIDEO, False, []], what)
                assert where.is_symlink() == (kind != "plain") and theirs.read_text() == VIDEO, what
                stay = temps_by(mine, theirs)
                eq([stay, made.there()], [unsure, unsure], what)
                done_with(a)


@test
def a_prefix_or_a_folder_turned_since_the_copy():
    """With the game's own file still where it was, another's isn't it, though it holds the very same."""
    for kind in ("folder", "prefix"):
        for text in (WROTE, VIDEO):
            a, where, mine, theirs = behind(kind)
            assert optimize(a)["ok"]
            back = os.readlink(where)
            theirs.write_text(text)
            turn(where, theirs, kind)
            stamps = m._stamps(a)
            r = run(m.Plugin().restore_last(a))
            eq([r["ok"], theirs.read_text(), mine.read_text(), m._stamps(a)], [False, text, WROTE, stamps], f"{kind} {r}")
            where.unlink()
            where.symlink_to(back)
            assert run(m.Plugin().restore_last(a))["ok"]
            eq([mine.read_text(), theirs.read_text()], [VIDEO, text])


def gone_elsewhere(a, where, mine, theirs, how):
    """The prefix isn't where it was, and its link leads to another folder. how: "another" game's, with the very same in it; "copied" there, and the
    first one deleted; or the same folder, "renamed"."""
    shutil.rmtree(theirs.parents[5])
    if how == "renamed":
        mine.parents[5].rename(theirs.parents[5])
    else:
        shutil.copytree(mine.parents[5], theirs.parents[5], symlinks=True)
        shutil.rmtree(mine.parents[5])
    turn(where, theirs, "prefix")


def opened(a, play=lambda: None, late=False, secs=3600):
    """Steam opens the game where its folders are, and it's closed: the watcher's own open and close, with what happens in between. late: the plugin
    was loaded with it already open."""
    async def go():
        p = m.Plugin()
        p._watch_ticked = not late
        await p._on_start(a)
        ses = p._sessions[a]
        for k in ("m0", "boot0", "t0"):
            ses[k] -= secs
        play()
        await p._on_exit(a)
    run(go())


@test
def the_same_contents_dont_show_a_move():
    """With nothing left where it was: another's with the very same settings isn't told from a copy, so neither is written till something else shows it."""
    a, where, mine, theirs = behind("prefix")
    assert optimize(a)["ok"]
    gone_elsewhere(a, where, mine, theirs, "another")
    text, stamps, link_ = theirs.read_bytes(), m._stamps(a), os.readlink(where)
    for go in (lambda: m.Plugin().restore_last(a), lambda: m.Plugin().restore_backup(a, stamps[0])):
        r = run(go())
        eq([r["ok"], r["code"], r["rolled_back"], r["error"], theirs.read_bytes(), m._stamps(a), os.readlink(where)], [False, "outside", True, m.tr("err.restore.moved"), text, stamps, link_])
    eq([optimize(a)["ok"], theirs.read_bytes()], [False, text], "nor is it written anew")
    # Steam opens the game there: it's where it is now, and it's the file that SweetSpot knows, by the same way inside
    opened(a)
    assert run(m.Plugin().restore_last(a))["ok"]
    eq(theirs.read_text(), VIDEO)
    # opened there, and with another file, or a link inside that wasn't: it isn't that one
    for what in ("file", "link"):
        a, where, mine, theirs = behind("prefix")
        assert optimize(a)["ok"]
        gone_elsewhere(a, where, mine, theirs, "copied")
        if what == "file":
            theirs.write_text("[Theirs]\nA=1\n")
        else:
            theirs.rename(theirs.with_name("x.ini"))
            theirs.symlink_to(theirs.with_name("x.ini"))
        opened(a)
        before = theirs.read_bytes()
        r = run(m.Plugin().restore_last(a))
        eq([r["ok"], theirs.read_bytes(), len(m._stamps(a))], [False, before, 1], what)
        eq(r["error"], m.tr("err.restore.other"), "nor is it sent to open it again")
    # the same folder, renamed: known by itself, without being opened
    a, where, mine, theirs = behind("prefix")
    assert optimize(a)["ok"]
    gone_elsewhere(a, where, mine, theirs, "renamed")
    theirs.write_text(theirs.read_text() + "Played=1\n")
    assert run(m.Plugin().restore_last(a))["ok"] and theirs.read_text() == VIDEO
    # turned while it was being played: it wasn't opened there. Nor is it known, with the plugin loaded when it was already open; nor does a moment say it
    for text in (WROTE, "[Theirs]\nA=1\n"):
        for how in ("turned", "late", "short", "swapped"):
            a, where, mine, theirs = behind("prefix")
            assert optimize(a)["ok"]
            if how == "turned":
                opened(a, lambda: gone_elsewhere(a, where, mine, theirs, "another"))
            elif how == "swapped":  # the folder it leads to is another one, by the very same name
                gone_elsewhere(a, where, mine, theirs, "another")

                def swap():
                    theirs.parents[5].rename(OWN / f"kept-{a}")
                    shutil.copytree(OWN / f"kept-{a}", theirs.parents[5])
                opened(a, swap)
            else:
                gone_elsewhere(a, where, mine, theirs, "another")
                opened(a, late=how == "late", secs=3600 if how == "late" else 5)
            theirs.write_text(text)
            r = run(m.Plugin().restore_last(a))
            eq([r["ok"], r["error"], theirs.read_text(), len(m._stamps(a))], [False, m.tr("err.restore.moved"), text, 1], f"{how} {text!r}")
            eq([optimize(a)["ok"], theirs.read_text()], [False, text], f"{how}: nor anew")
    # opened there, with the first one still where it was: that's the one the copy is of
    a, where, mine, theirs = behind("prefix")
    assert optimize(a)["ok"]
    theirs.write_text(WROTE)
    turn(where, theirs, "prefix")
    opened(a)
    r = run(m.Plugin().restore_last(a))
    eq([r["ok"], r["error"], theirs.read_text(), mine.read_text(), len(m._stamps(a))], [False, m.tr("err.restore.other"), WROTE, WROTE, 1])
    # opened there, and another folder put afterwards by the very same name
    a, where, mine, theirs = behind("prefix")
    assert optimize(a)["ok"]
    gone_elsewhere(a, where, mine, theirs, "copied")
    opened(a)
    theirs.parents[5].rename(OWN / f"kept-{a}")
    shutil.copytree(OWN / f"kept-{a}", theirs.parents[5])
    for _ in range(2):  # (looking at it doesn't make it so)
        r = run(m.Plugin().restore_last(a))
        eq([r["ok"], r["error"], theirs.read_text(), len(m._stamps(a))], [False, m.tr("err.restore.moved"), WROTE, 1])
        run(m.Plugin().get_game(a))
    opened(a)
    assert run(m.Plugin().restore_last(a))["ok"] and theirs.read_text() == VIDEO
    # what an earlier version noted of a folder doesn't say it was opened there
    a, where, mine, theirs = behind("prefix")
    assert optimize(a)["ok"]
    gone_elsewhere(a, where, mine, theirs, "another")
    roots = m._install_note(a)["roots"]
    m._install_note(a, roots={**roots, "prefix": {"real": str(theirs.parents[4]), "marks": m.installs.marks(theirs.parents[4])}})
    eq([run(m.Plugin().restore_last(a))["ok"], theirs.read_text()], [False, WROTE])


@test
def inodes_given_again_dont_show_a_move():
    """The first folder deleted, and another one made afterwards that was given its inodes: as many as it takes, up to all of them. Made up, so it doesn't
    depend on the disk. Its contents' dates may be the first one's, for a copy brings them along: here they're left as they come. What the disk
    notes of its own isn't, and it's another's: it isn't written, neither to restore nor anew, nor by itself."""
    real = m.installs.marks

    def scene(text, dated, cut=False):
        a, where, mine, theirs = behind("prefix")
        (mine.parents[4] / "user.reg").write_text("made up")  # (two entries in what's looked at: "drive_c" and this one)
        m._root_is_its_own(a, "prefix", user(a).parents[2], False)
        halfway(a, 2) if cut else optimize(a)
        if not dated:  # as an earlier version noted it, in the copy and of the game's folders
            f = m.BACKUP_DIR / str(a) / m._stamps(a)[0] / "manifest.json"
            man = json.loads(f.read_text())
            for w in man["where"].values():
                w["marks"].pop("changed")
            f.write_text(json.dumps(man))
            roots = m._install_note(a)["roots"]
            roots["prefix"]["marks"].pop("changed")
            m._install_note(a, roots=roots)
        gone_elsewhere(a, where, mine, theirs, "copied")
        day = theirs.stat().st_mtime_ns
        theirs.write_text(text)
        os.utime(theirs, ns=(day, day))
        return a, theirs

    def reused(a, theirs, n, keeps=False):
        """marks() of the new folder, with the first one's inodes: the way down, and n of what it held. keeps: with a date too, as when it's renamed."""
        was = {str(Path(w["rel"]).parent): w["marks"] for w in m._manifest(a, m._stamps(a)[0])["where"].values()}
        was["."] = m._install_note(a)["roots"]["prefix"]["marks"]

        def made_up(root, folder=None):
            x = real(root, folder)
            if not x or not Path(root).is_relative_to(theirs.parents[5]):
                return x
            base = was[str(Path(folder or root).relative_to(root))]
            eq(len(base["held"]), 2)
            changed = {**x["changed"], "chain": [*x["changed"]["chain"][:-1], base["changed"]["chain"][-1]]} if keeps else x["changed"]
            return {**x, "dev": base["dev"], "chain": base["chain"], "held": {k: i if j < n else -1 for j, (k, i) in enumerate(sorted(base["held"].items()))}, "changed": changed}
        return made_up
    for text in (WROTE, "[Theirs]\nA=1\n"):
        for n in (1, 2):
            for dated in (True, False):
                a, theirs = scene(text, dated)
                what, stamps = f"{n} of 2, dated {dated}, {text!r}", m._stamps(a)
                m.installs.marks = reused(a, theirs, n)
                try:
                    r = run(m.Plugin().restore_last(a))
                    eq([r["ok"], r["error"], theirs.read_text(), m._stamps(a)], [False, m.tr("err.restore.moved"), text, stamps], what)
                    eq([optimize(a)["ok"], theirs.read_text(), m._stamps(a)], [False, text, stamps], what)
                    # Steam opens the game there: it's its folder now, and its file if SweetSpot knows it. Its inodes still say nothing
                    opened(a)
                    r = run(m.Plugin().restore_last(a))
                    eq([r["ok"], theirs.read_text()], [True, VIDEO] if text == WROTE else [False, text], what)
                finally:
                    m.installs.marks = real
    # another install of the same version, put back from a copy with every date of its contents as it was, and with somebody else's settings: what an
    # operation cut short finds in its place isn't undone there, nor is it what Restore is asked for
    for n in (1, 2):
        for text in (WROTE, "[Theirs]\nA=1\n"):
            a, theirs = scene(text, True, cut=True)
            f = m.BACKUP_DIR / str(a) / Path(json.loads(m._journal(a).read_text())["copy"]).name / "manifest.pending.json"
            was = {str(Path(w["rel"]).parent): w["marks"] for w in json.loads(f.read_text())["where"].values()}
            was["."] = m._install_note(a)["roots"]["prefix"]["marks"]
            other, before = theirs.parents[1] / "Plain/b.ini", None
            now = [x.stat().st_mtime_ns for x in (theirs.parents[4] / "user.reg", theirs, other)]
            m.installs.marks = lambda root, folder=None, was=was, n=n: {**real(root, folder), **{k: was[str(Path(folder or root).relative_to(root))][k] for k in ("dev", "chain")},
                                                                        "held": {k: i if j < n else -1 for j, (k, i) in enumerate(sorted(was["."]["held"].items()))}}
            try:
                before = theirs.read_bytes(), other.read_bytes()
                r = m._recover(a)
                eq([(theirs.read_bytes(), other.read_bytes()), r["rolled_back"], r["clean"], len(m._stamps(a))], [before, False, False, 1], f"{n} {text!r}")
                r = run(m.Plugin().restore_last(a))
                eq([r["ok"], r["error"], (theirs.read_bytes(), other.read_bytes()), len(m._stamps(a))], [False, m.tr("err.restore.moved"), before, 1], f"{n} {text!r}")
                eq([x.stat().st_mtime_ns for x in (theirs.parents[4] / "user.reg", theirs, other)], now, "nor their dates")
            finally:
                m.installs.marks = real
    # the very folder, renamed, by its inodes and the disk's own word: without being opened
    for n in (1, 2):
        a, theirs = scene("[Video]\nPlayed=1\n", True)
        m.installs.marks = reused(a, theirs, n, keeps=True)
        try:
            eq([run(m.Plugin().restore_last(a))["ok"], theirs.read_text() == VIDEO], [True] * 2, n)
        finally:
            m.installs.marks = real


@test
def looking_isnt_writing():
    """The game writes in its folder all the time: where it is isn't noted again for that. And a drive with an odd name stops nothing."""
    a, where, mine, theirs = behind("prefix")
    run(m.Plugin().get_game(a))
    real, n = m._write_atomic, []
    m._write_atomic = lambda p, s: (n.append(p) if p == m.INSTALLS else None, real(p, s))[1]
    try:
        for i in range(5):
            (mine.parents[4] / "user.reg").write_text(str(i))
            run(m.Plugin().get_game(a))
        assert len(n) <= 1, n
    finally:
        m._write_atomic = real
    old = dict(m.installs._MOUNTS)
    try:
        for rows, ok in (([f"1 0 8:1 / {OWN} rw - ext4 /dev/x rw"], True), ([f"1 0 8:1 / {OWN} rw - ext4 x rw", f"2 1 8:2 / {OWN}/a\\040b rw - exfat y rw"], False), ([f"1 0 8:1 / {OWN} rw - fuseblk x rw"], False), (["odd", "1 2 - "], False),
                         ([f"1 0 8:1 / {OWN} rw - exfat x rw", f"2 1 8:2 / {OWN} rw shared:1 - btrfs y rw"], True), ([f"1 0 8:1 / {OWN} rw - ext4 x rw", "3 1 8:3 / /mnt/\udcff rw - exfat z rw"], True)):
            m.installs._MOUNTS.update(at=time.monotonic(), rows=rows)
            eq(m.installs._keeps_changes(OWN / "a b" / "c"), ok, str(rows).encode("ascii", "replace"))
    finally:
        m.installs._MOUNTS.clear()
        m.installs._MOUNTS.update(old)


@test
def what_the_disk_notes_tells_a_rename_from_a_copy():
    """On the disk this runs on, with nothing made up: a copy brings along every date of the contents, and none of the disk's own."""
    d = Path(tempfile.mkdtemp(dir=OWN))
    (d / "a/in/deep").mkdir(parents=True)
    for x in ("a/exe", "a/in/deep/s.ini"):
        (d / x).write_text(x)
    was = m.installs.marks(d / "a", d / "a/in/deep")
    old = {p.relative_to(d / "a"): p.stat().st_mtime_ns for p in (d / "a").rglob("*")}
    time.sleep(0.05)
    shutil.copytree(d / "a", d / "copied")
    eq({p.relative_to(d / "copied"): p.stat().st_mtime_ns for p in (d / "copied").rglob("*")}, old, "a copy's contents have the same dates")
    now = m.installs.marks(d / "copied", d / "copied/in/deep")
    eq(m.installs.same_marks(was, {**now, "dev": was["dev"], "chain": was["chain"], "held": was["held"]}), False, "though it were given every inode")
    (d / "a").rename(d / "b")
    (d / "b/in/deep/s.ini").write_text("the game goes on")
    eq(m.installs.same_marks(was, m.installs.marks(d / "b", d / "b/in/deep")), True)
    # a disk that doesn't note it by itself says nothing
    real = m.installs._keeps_changes
    m.installs._keeps_changes = lambda p: False
    try:
        eq(m.installs.same_marks(was, m.installs.marks(d / "b", d / "b/in/deep")), False)
        assert "changed" not in m.installs.marks(d / "b")
    finally:
        m.installs._keeps_changes = real


@test
def a_copy_that_noted_nothing_of_where():
    """From before that was noted: behind a link made since, neither what the file holds, its inodes nor a session bring it back. As it was, it does."""
    for how in ("another", "renamed"):
        for seen in (False, True):
            a, where, mine, theirs = behind("prefix")
            assert optimize(a)["ok"]
            f = m.BACKUP_DIR / str(a) / m._stamps(a)[0] / "manifest.json"
            f.write_text(json.dumps({k: v for k, v in json.loads(f.read_text()).items() if k != "where"}))
            os.utime(where, (time.time() + 60,) * 2, follow_symlinks=False)
            gone_elsewhere(a, where, mine, theirs, how)
            os.utime(where, (time.time() + 60,) * 2, follow_symlinks=False)
            if seen:
                opened(a)
            text = theirs.read_bytes()
            r = run(m.Plugin().restore_last(a))
            eq([r["ok"], theirs.read_bytes(), len(m._stamps(a))], [False, text, 1], f"{how} {seen} {r}")
    a, where, mine, theirs = behind("plain")
    assert optimize(a)["ok"]
    f = m.BACKUP_DIR / str(a) / m._stamps(a)[0] / "manifest.json"
    f.write_text(json.dumps({k: v for k, v in json.loads(f.read_text()).items() if k != "where"}))
    assert run(m.Plugin().restore_last(a))["ok"] and mine.read_text() == VIDEO


@test
def one_it_created_behind_a_link_that_leads_nowhere():
    for order in (1, -1):
        a = game({"Real/x.ini": VIDEO, "Plain/b.ini": VIDEO}, [entry(S, "2", "Docs/new.ini", create=True), entry(V, "false", "Plain/b.ini")][::order])
        link(a, "Docs", "Real")
        halfway(a, 2)
        (user(a) / "Docs").unlink()
        link(a, "Docs", "Gone")
        copy = json.loads(m._journal(a).read_text())["copy"]
        r = m.filesafe.recover(m._journal(a))
        eq([(user(a) / "Real/new.ini").exists(), r["rolled_back"], r["clean"], Path(copy).exists()], [True, False, False, True], "what's still there isn't said to be undone")


@test
def a_journal_is_never_taken_to_a_new_place():
    """Nobody asked for it: however sure the move is, what was cut short isn't undone somewhere else. The copy is there for Restore, that's asked for."""
    for how in ("another", "copied", "renamed"):
        for seen in (False, True):
            for earlier in (False, True):
                a, where, mine, theirs = behind("prefix")
                halfway(a, 2)
                if earlier:
                    d = json.loads(m._journal(a).read_text())
                    del d["real"]
                    m._journal(a).write_text(json.dumps(d))
                gone_elsewhere(a, where, mine, theirs, how)
                if seen:
                    opened(a)
                other = theirs.parents[1] / "Plain/b.ini"
                before = theirs.read_bytes(), other.read_bytes()
                r = m._recover(a)
                what = f"{how} {seen} {earlier} {r}"
                eq([(theirs.read_bytes(), other.read_bytes()), r["rolled_back"], r["clean"], len(m._stamps(a)), m._journal(a).exists()], [before, False, False, 1, False], what)
                r = run(m.Plugin().restore_last(a))
                eq(r["ok"], how == "renamed" or seen, what)
                eq([theirs.read_text(), other.read_text()] == [VIDEO, VIDEO], r["ok"], what)
                if not r["ok"]:
                    eq([(theirs.read_bytes(), other.read_bytes()), len(m._stamps(a)), r["error"]], [before, 1, m.tr("err.restore.moved")], what)


@test
def redirected_while_it_was_writing():
    for how in ("other", "outside", "nowhere"):
        a = linked()
        real, kept = m._snapshot, {}

        def then(*x, **k):
            s = real(*x, **k)
            other = redirect(a, how, VIDEO)
            kept.update(link=os.readlink(user(a) / "Docs/a.ini"), other=other)
            return s
        m._snapshot = then
        try:
            r = optimize(a)
        finally:
            m._snapshot = real
        eq([r["ok"], r["code"], r["rolled_back"], os.readlink(user(a) / "Docs/a.ini") == kept["link"], (user(a) / "Docs/real.ini").read_text(), kept["other"] and kept["other"].read_text(), m._journal(a).exists(), m._stamps(a)],
           [False, "outside", True, True, VIDEO, kept["other"] and VIDEO, False, []], f"{how} {r}")


@test
def learning_the_presets_goes_through_the_link_too():
    def learn_from(a):
        m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
        p = user(a) / "Docs/a.ini"
        (m.LEARN_DIR / f"{a}.orig.json").write_text(json.dumps({"path": str(p), "where": m._whereabouts(a, p), "hex": p.read_bytes().hex(), "mtime": p.stat().st_mtime, "mode": 0o644}))
        m._learn_write(a, p, {"format": "ini"}, S, "2", False)
    a = linked()
    first = tree(a)
    learn_from(a)
    eq([(user(a) / "Docs/a.ini").is_symlink(), (user(a) / "Docs/real.ini").read_text()], [True, WROTE])
    assert m._learn_restore(a)
    eq(tree(a), first)
    for how in ("other", "outside", "nowhere"):
        for text in (WROTE, VIDEO):
            a = linked()
            learn_from(a)
            other = redirect(a, how, text)
            before = tree(a)
            eq([m._learn_restore(a), tree(a), other and other.read_text(), (m.LEARN_DIR / f"{a}.orig.json").exists()], [False, before, other and text, True], how)
            # nor is the next word written there, nor the original let go for another file's date
            for f in (lambda: m._learn_write(a, user(a) / "Docs/a.ini", {"format": "ini"}, S, "1", False), lambda: m._learn_stale_mark(a, user(a) / "Docs/a.ini")):
                if other:
                    os.utime(other, (time.time() + 9e4,) * 2)
                try:
                    f()
                    raise AssertionError(how)
                except OSError:
                    pass
                eq([tree(a), other and other.read_text(), (m.LEARN_DIR / f"{a}.orig.json").exists()], [before, other and text, True], how)


# ---------------------------------------------------------------- the temporary files

TMP_END = m.filesafe.TMP_END


class Theirs:
    """Somebody else's, by a name SweetSpot might use: a file, a link to another INI, a link to nothing, a folder or a pipe. It has to stay as it is."""
    KINDS = ("file", "link", "dead", "folder", "pipe")

    def __init__(self, at: Path, kind: str):
        self.at, self.kind, self.other = at, kind, at.with_name(f"other-{next(_ID)}.ini")
        if kind == "file":
            at.write_text("theirs")
        elif kind == "folder":
            at.mkdir()
            (at / "in.txt").write_text("theirs")
        elif kind == "pipe":
            os.mkfifo(at)
        else:
            if kind == "link":
                self.other.write_text("[Theirs]\nA=1\n")
            at.symlink_to(self.other)
        self.was = self.now()

    def now(self):
        try:
            st = os.lstat(self.at)
        except FileNotFoundError:
            return None
        inside = self.at.read_text() if self.kind == "file" else os.readlink(self.at) if self.at.is_symlink() else sorted(p.name for p in self.at.iterdir()) if self.at.is_dir() else None
        return st.st_dev, st.st_ino, st.st_mode, st.st_mtime_ns, inside, self.other.read_text() if self.other.exists() else None

    def stays(self, what=""):
        eq(self.now(), self.was, f"{self.kind} {what}")


def old_names(f: Path) -> list:
    """The ones every version used till now, next to a file."""
    return [f.with_name(f".{f.name}.sweetspot-tmp"), f.with_name(f"{f.name}.sweetspot-tmp"), f.with_name(f"{f.name}.tmp")]


def ours_left(*folders) -> list:
    return [str(p) for d in folders for p in d.iterdir() if p.name.endswith(TMP_END) and "-" in p.name.removesuffix(TMP_END).rpartition(".")[2]]


@test
def somebody_elses_temporary_file_is_never_touched():
    """There since before, by the name earlier versions used: Optimize, Restore, one cut short and its recovery, now and by an earlier journal."""
    for named in (False, True):  # with files made with no name, and where the disk doesn't make them
        real = m.filesafe._nameless
        m.filesafe._nameless = (lambda d: None) if named else real
        try:
            for kind in ("file", "folder", "plain", "prefix"):
                for theirs_kind in Theirs.KINDS:
                    a, where, mine, _ = behind(kind)
                    sentinels = [Theirs(p, theirs_kind) for p in old_names(mine)]
                    what = f"{named} {kind}"

                    def all_stay(step):
                        for s in sentinels:
                            s.stays(f"{what} {step}")
                        assert not mine.is_symlink(), what
                    assert optimize(a)["ok"] and mine.read_text() == WROTE, what
                    all_stay("optimize")
                    assert run(m.Plugin().restore_last(a))["ok"] and mine.read_text() == VIDEO, what
                    all_stay("restore")
                    halfway(a, 1)
                    if theirs_kind in ("file", "link"):  # a journal of an earlier version, that noted nothing of its temporary files
                        d = json.loads(m._journal(a).read_text())
                        noted = d.pop("temps")
                        m._journal(a).write_text(json.dumps(d))
                    m._recover(a)
                    eq([mine.read_text(), m._journal(a).exists()], [VIDEO, False], what)
                    all_stay("recovery")
                    if theirs_kind in ("file", "link"):
                        assert ours_left(mine.parent, mine.parents[1] / "Plain") if kind == "plain" else True, "what isn't noted isn't known to be SweetSpot's"
                        eq([t for t in noted if Path(t).exists()] != [], True, "it stays, though it looks like it")
                    else:
                        eq(ours_left(mine.parent), [], what)
                    done_with(a)
        finally:
            m.filesafe._nameless = real


@test
def a_name_already_taken_is_refused():
    """By chance or on purpose, there's something by the very name it was going to use: nothing's written, and it stays."""
    real, token = m.filesafe._nameless, m.filesafe.secrets.token_hex
    m.filesafe.secrets.token_hex = lambda n: "00c0ffee"
    try:
        for named in (False, True):
            m.filesafe._nameless = (lambda d: None) if named else real
            for kind in ("file", "folder", "plain"):
                for theirs_kind in Theirs.KINDS:
                    a, where, mine, _ = behind(kind)
                    s = Theirs(mine.with_name(f".{mine.name}.00c0ffee-0{TMP_END}"), theirs_kind)
                    before = tree(a) if theirs_kind != "pipe" else None
                    r = optimize(a)
                    eq([r["ok"], r["code"], r["rolled_back"], mine.read_text(), m._stamps(a), m._journal(a).exists()], [False, "write_failed", True, VIDEO, [], False], f"{named} {kind} {theirs_kind} {r}")
                    s.stays("optimize")
                    assert before is None or tree(a) == before
                    s.at.rename(s.at.with_name("aside")) if theirs_kind != "folder" else shutil.move(s.at, s.at.with_name("aside"))
                    assert optimize(a)["ok"]
                    s = Theirs(s.at, theirs_kind)
                    r = run(m.Plugin().restore_last(a))
                    eq([r["ok"], r["code"], r["rolled_back"], mine.read_text(), len(m._stamps(a))], [False, "write_failed", True, WROTE, 1], f"{named} {kind} {theirs_kind} {r}")
                    s.stays("restore")
                    done_with(a)
    finally:
        m.filesafe._nameless, m.filesafe.secrets.token_hex = real, token


@test
def one_put_in_its_place_is_not_its_own():
    """Made by SweetSpot, and changed for another by the same name before it's used, or after the console went off: known by what it is."""
    fs = m.filesafe
    for theirs_kind in Theirs.KINDS:
        for restoring in (False, True):
            a, where, mine, _ = behind("file")
            if restoring:
                assert optimize(a)["ok"]
            was, put, seen = mine.read_text(), fs.Temps.put, []

            def swapped(self, t, dest):
                if not seen:
                    t.unlink()
                    seen.append(Theirs(t, theirs_kind))
                return put(self, t, dest)
            fs.Temps.put = swapped
            try:
                r = run(m.Plugin().restore_last(a)) if restoring else optimize(a)
            finally:
                fs.Temps.put = put
            eq([r["ok"], r["code"], r["rolled_back"], mine.read_text(), mine.is_symlink()], [False, "write_failed", True, was, False], f"{theirs_kind} {r}")
            seen[0].stays("before it's used")
        # cut short: what's noted and is still that very file goes; another by its name stays, whether it can be undone or it's set aside
        for how in ("undone", "aside", "alone"):
            a, where, mine, theirs = behind("file")
            halfway(a, 1)
            left = [Path(t) for t in json.loads(m._journal(a).read_text())["temps"] if Path(t).exists()]
            eq(len(left), 1)
            left[0].unlink()
            s = Theirs(left[0], theirs_kind)
            if how == "aside":
                turn(where, theirs, "file")
            m.filesafe.recover(m._journal(a)) if how == "alone" else m._recover(a)
            s.stays(how)
            eq(mine.read_text(), WROTE if how == "aside" else VIDEO)
    for how in ("undone", "aside"):
        a, where, mine, theirs = behind("file")
        halfway(a, 1)
        left = [Path(t) for t in json.loads(m._journal(a).read_text())["temps"] if Path(t).exists()]
        if how == "aside":
            turn(where, theirs, "file")
        m._recover(a)
        eq([len(left), [p.exists() for p in left]], [1, [False]], how)


@test
def one_that_cant_be_finished_leaves_nothing():
    """The disk fails as it's written, named or given its permissions, with and without files made with no name: nothing of it is left, and what was, is."""
    fs, real = m.filesafe, m.filesafe._nameless
    fd = real(OWN)
    if fd is not None:
        os.close(fd)
    for named in (False, True) if fd is not None else (True,):  # (with a name from the start, there's no giving it one)
        for obj, name in ((fs.IO, "write_bytes"), (os, "fchmod"), (os, "link")):
            for restoring in (False, True):
                if name == "link" and named:
                    continue
                a, where, mine, _ = behind("file")
                if restoring:
                    assert optimize(a)["ok"]
                was, call, n = mine.read_text(), getattr(obj, name), []

                def fails(*x, **k):
                    if (len(x) == 3 or "fd" in k) if name == "write_bytes" else True:
                        n.append(1)
                        if len(n) == 1:
                            raise OSError(28, "made up")
                    return call(*x, **k)
                fs._nameless = (lambda d: None) if named else real
                setattr(obj, name, staticmethod(fails) if obj is fs.IO else fails)
                try:
                    r = run(m.Plugin().restore_last(a)) if restoring else optimize(a)
                finally:
                    setattr(obj, name, staticmethod(call) if obj is fs.IO else call)
                    fs._nameless = real
                what = f"{named} {name} {restoring} {r}"
                assert n, what
                eq([r["ok"], r.get("rolled_back"), mine.read_text(), m._journal(a).exists(), len(m._stamps(a))], [False, True, was, False, int(restoring)], what)
                eq([p.name for p in mine.parent.iterdir() if p.name.endswith(TMP_END)], [], what)
                done_with(a)


@test
def an_inode_given_again_isnt_the_same_file():
    """A disk gives the inode of what's deleted to the next file: another one by that name, with that inode, isn't SweetSpot's,
    though it holds the very same. Cut short before its change was noted, nobody knows, and it stays."""
    fs, d = m.filesafe, Path(tempfile.mkdtemp(dir=OWN))
    t = fs.Temps()
    f = t.make(d / "a.ini", b"mine")
    dev, ino, changed = t.own[str(f)]
    st = os.lstat(f)
    eq([dev, ino, changed], [st.st_dev, st.st_ino, st.st_ctime_ns])
    for ident, ok in (([dev, ino, changed], True), ([dev, ino, changed + 1], False), ([dev, ino, None], False), ([dev, ino + 1, changed], False), ([dev + 1, ino, changed], False), ([dev, ino], False), (None, False), ([], False)):
        eq(fs._is_own(f, ident), ok, str(ident))
    (d / "l").symlink_to(f)
    eq(fs._is_own(d / "l", [os.lstat(d / "l").st_dev, os.lstat(d / "l").st_ino, os.lstat(d / "l").st_ctime_ns]), False)
    own = dict(t.own)
    f.write_bytes(b"mine")  # written since, though it says the same: for a later recovery it isn't that one
    fs.sweep(own)
    assert f.exists()
    t.clean()  # while it's kept open it can't be another
    assert not f.exists() and not t.open


@test
def files_with_no_name_are_made_where_the_disk_can():
    """On every Python this runs with: the other way is only for the disks that can't."""
    fs, d = m.filesafe, Path(tempfile.mkdtemp(dir=OWN))
    fd = fs._nameless(d)
    if fd is None:  # (this disk doesn't, or this system)
        assert not (hasattr(os, "O_TMPFILE") and os.environ.get("CI")), "the CI has to go through both ways, and here it can't"
        return
    os.close(fd)
    made, real = [], fs.Temps._make
    fs.Temps._make = lambda self, *x, **k: (made.append(k["named"]), real(self, *x, **k))[1]
    try:
        fs.put_one(d / "a.ini", b"x")
    finally:
        fs.Temps._make = real
    eq([made, (d / "a.ini").read_bytes(), sorted(p.name for p in d.iterdir())], [[False], b"x", ["a.ini"]])


@test
def with_no_room_to_note_it_what_was_there_still_comes_back():
    """SweetSpot's own disk is full, and the game's isn't: nothing new is written, and what has to be put back is."""
    fs, journal = m.filesafe, m.filesafe._write_journal
    note = m._learn_note

    def full(*_a, **_k):
        raise OSError(28, "made up")
    # a second file that can't be written: the first one goes back
    a, where, mine, _ = behind("file")
    real, n = fs.IO.replace, []

    def second_fails(x, y):
        if str(x).endswith(TMP_END):
            n.append(1)
            if len(n) == 2:
                fs._write_journal = full
                raise OSError(5, "made up")
        return real(x, y)
    fs.IO.replace = staticmethod(second_fails)
    try:
        r = optimize(a)
    finally:
        fs.IO.replace, fs._write_journal = staticmethod(real), journal
    eq([r["ok"], r["code"], r["rolled_back"], mine.read_text(), m._stamps(a)], [False, "write_failed", True, VIDEO, []], str(r))
    # one cut short
    a, where, mine, _ = behind("file")
    halfway(a, 2)
    fs._write_journal = full
    try:
        r = m._recover(a)
    finally:
        fs._write_journal = journal
    eq([r["rolled_back"], r["clean"], mine.read_text(), ours_left(mine.parent)], [True, True, VIDEO, []], str(r))
    # and learning; the next word isn't written
    a, where, mine, _ = behind("file")
    m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
    p = user(a) / "Docs/a.ini"
    m._learn_backup(a, p)
    m._learn_write(a, p, {"format": "ini"}, S, "2", False)
    m._learn_note = full
    try:
        try:
            m._learn_write(a, p, {"format": "ini"}, S, "1", False)
            raise AssertionError("written")
        except OSError:
            eq(mine.read_text(), WROTE)
        assert m._learn_restore(a) and mine.read_text() == VIDEO
    finally:
        m._learn_note = note


@test
def the_same_as_it_goes_back():
    """The second file can't be written, and as the first one goes back somebody takes the temporary file's name, with what the operation wrote."""
    fs = m.filesafe
    a, where, mine, _ = behind("file")
    real, seen, n = fs.IO.replace, [], []

    def swap(x, y):
        if str(x).endswith(TMP_END):
            n.append(1)
            if len(n) == 2:
                raise OSError(5, "made up")
            if len(n) == 3:
                Path(x).unlink()
                seen.append(Theirs(Path(x), "file"))
                Path(x).write_text(WROTE)
                seen[0].was = seen[0].now()
        return real(x, y)
    fs.IO.replace = staticmethod(swap)
    try:
        r = optimize(a)
    finally:
        fs.IO.replace = staticmethod(real)
    eq([r["ok"], r["code"], r["rolled_back"], len(m._stamps(a)), m._journal(a).exists()], [False, "partial", False, 1, False], str(r))
    seen[0].at = mine
    seen[0].stays("where it ended")
    eq(m._recover(a), None)
    seen[0].stays("afterwards")


@test
def a_folder_renamed_as_the_file_is_made():
    """At each call that opens something, made with its name from the start: whatever comes of it, none of its own is left with the plugin still running,
    nor is a descriptor. And a folder that can be written and not listed will do."""
    fs, real, nameless = m.filesafe, os.open, m.filesafe._nameless
    held = lambda: len(os.listdir("/proc/self/fd")) if Path("/proc/self/fd").exists() else 0  # noqa: E731
    fs._nameless = lambda folder: None
    try:
        for at in (1, 2, 3):
            for fails in (False, True):
                d, n = Path(tempfile.mkdtemp(dir=OWN)), []
                (d / "in").mkdir()
                (d / "other").mkdir()

                def opens(*x, **k):
                    n.append(1)
                    if len(n) == at:
                        (d / "in").rename(d / "kept")
                        (d / "in").symlink_to(d / "other")
                        if fails:
                            raise OSError(5, "made up")
                    return real(*x, **k)
                before, t, os.open = held(), fs.Temps(), opens
                try:
                    t.make(d / "in/a.ini", b"x")
                except OSError:
                    pass
                finally:
                    os.open = real
                t.clean()
                eq([[p.name for p in d.rglob(f".*{TMP_END}")], t.open, t.folders, held()], [[], {}, {}, before], f"{at} {fails}")
        d = Path(tempfile.mkdtemp(dir=OWN))
        d.chmod(0o300)
        try:
            if hasattr(os, "O_PATH"):
                fs.put_one(d / "a.ini", b"x")
                eq((d / "a.ini").read_bytes(), b"x")
        finally:
            d.chmod(0o700)
    finally:
        fs._nameless = nameless


@test
def a_removal_that_was_refused_isnt_done():
    """Its folder leads elsewhere just before: nothing was touched, and that's what's said."""
    fs = m.filesafe
    d = Path(tempfile.mkdtemp(dir=OWN))
    (d / "in").mkdir()
    f = d / "in/a.ini"
    f.write_text("x")
    fs.backup(d / "copies/1", [f], {})
    real, n = fs._firm, []

    def firm(dest):
        n.append(1)
        (d / "in").rename(d / "kept")
        (d / "in").symlink_to(d)
        return real(dest)
    fs._firm = firm
    try:
        fs.commit({f: None}, d / "copies/1", d / "journal.json")
        raise AssertionError("it went on")
    except fs.Failed as e:
        eq([e.code, e.rolled_back, len(n)], ["write_failed", True, 1])
    finally:
        fs._firm = real
    eq([(d / "kept/a.ini").read_text(), (d / "journal.json").exists()], ["x", False])


@test
def a_disk_that_says_no_after_doing_it():
    """The replacement is done and it's told as failed: what it did is undone too, and only then is it said to be."""
    fs = m.filesafe
    for at in (1, 2):
        a, where, mine, _ = behind("file")
        real, n, other = fs.IO.replace, [], user(a) / "Plain/b.ini"

        def after(x, y):
            real(x, y)
            if str(x).endswith(TMP_END):
                n.append(1)
                if len(n) == at:
                    raise OSError(5, "made up")
        fs.IO.replace = staticmethod(after)
        try:
            r = optimize(a)
        finally:
            fs.IO.replace = staticmethod(real)
        eq([r["ok"], r["rolled_back"], mine.read_text(), other.read_text(), m._stamps(a)], [False, True, VIDEO, VIDEO, []], f"{at} {r}")
    # the same as one is removed: going back to a copy that says it wasn't there
    a = game({"Docs/a.ini": VIDEO, "Plain/b.ini": VIDEO}, [entry(S, "2", "Docs/a.ini")])
    one, gone = user(a) / "Docs/a.ini", user(a) / "Plain/b.ini"
    gone.unlink()
    stamp = m._snapshot(a, {one: None, gone: None}, "optimize", GOAL)
    fs.promote(m.BACKUP_DIR / str(a) / stamp)
    one.write_text(WROTE)
    gone.write_text("made since")
    real = fs.IO.unlink

    def then_no(x):
        real(x)
        if x == gone:
            raise OSError(5, "made up")
    fs.IO.unlink = staticmethod(then_no)
    try:
        r = run(m.Plugin().restore_backup(a, stamp))
    finally:
        fs.IO.unlink = staticmethod(real)
    eq([r["ok"], r["rolled_back"], one.read_text(), gone.exists() and gone.read_text()], [False, True, WROTE, "made since"], str(r))


@test
def a_disk_with_no_extended_attributes():
    def none(*_a, **_k):
        raise OSError(95, "made up")
    if not hasattr(os, "listxattr"):
        return
    a, where, mine, _ = behind("file")
    assert optimize(a)["ok"]
    real, os.listxattr = os.listxattr, none
    try:
        assert run(m.Plugin().restore_last(a))["ok"] and mine.read_text() == VIDEO
    finally:
        os.listxattr = real


@test
def changed_in_the_very_instant_it_isnt_called_right():
    """Between the last look and the replacement there's no telling. What somebody put there is left where it ended, it isn't said to be undone, and the
    copy stays."""
    fs = m.filesafe
    for kind in ("file", "link", "same"):
        a, where, mine, _ = behind("file")
        real, seen = fs.IO.replace, []

        def swap(x, y):
            if str(x).endswith(TMP_END) and not seen:
                held = Path(x).read_bytes()
                Path(x).unlink()
                seen.append(Theirs(Path(x), "file" if kind == "same" else kind))
                if kind == "same":  # theirs, holding exactly what was to be written
                    Path(x).write_bytes(held)
                    seen[0].was = seen[0].now()
            return real(x, y)
        fs.IO.replace = staticmethod(swap)
        try:
            r = optimize(a)
        finally:
            fs.IO.replace = staticmethod(real)
        eq([r["ok"], r["code"], r["rolled_back"], len(m._stamps(a))], [False, "partial", False, 1], str(r))
        seen[0].at = mine
        seen[0].stays("where it ended")
        eq([m._recover(a), m._journal(a).exists(), len(m._stamps(a))], [None, False, 1], "nor does a later recovery take it for its own")
        seen[0].stays("afterwards")

@test
def one_with_the_very_same_bytes_stays():
    """After a cut, somebody else's by the same name, holding exactly what SweetSpot had written, and with the inode it had: made up in what was noted, so it
    doesn't depend on the disk. With another change than the one noted, or with none noted, it isn't removed by any of the ways."""
    fs = m.filesafe
    for noted in ("another", "none"):
        for how in ("undone", "aside", "alone", "learning"):
            a, where, mine, theirs = behind("file")
            if how == "learning":
                m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
                m._learn_backup(a, user(a) / "Docs/a.ini")
                t, keeps, held = mine.with_name(f".{mine.name}.0123-0{TMP_END}"), m.LEARN_DIR / f"{a}.orig.json", WROTE.encode()
                d = json.loads(keeps.read_text())
            else:
                halfway(a, 1)
                keeps = m._journal(a)
                d = json.loads(keeps.read_text())
                t = next(Path(x) for x in d["temps"] if Path(x).exists())
                held = t.read_bytes()
                eq(fs._digest(held), next(v for k, v in d["written"].items() if k.endswith("b.ini")), "what it was to write, whole")
                t.unlink()
            t.write_bytes(held)
            st = os.lstat(t)
            d["temps"] = {**(d.get("temps") or {}), str(t): [st.st_dev, st.st_ino, st.st_ctime_ns - 1 if noted == "another" else None]}
            keeps.write_text(json.dumps(d))
            if how == "aside":
                turn(where, theirs, "file")
            m._learn_restore(a) if how == "learning" else fs.recover(keeps) if how == "alone" else m._recover(a)
            now = os.lstat(t)
            eq([(now.st_ino, now.st_ctime_ns, now.st_mtime_ns), t.read_bytes()], [(st.st_ino, st.st_ctime_ns, st.st_mtime_ns), held], f"{noted} {how}")
            eq(mine.read_text(), WROTE if how == "aside" else VIDEO, f"{noted} {how}: and the game's own goes back")


@test
def a_journal_that_says_anything_of_them_removes_nothing():
    for bad in (3, [], {"x": 3}, {"x": [1]}, {"x": ["a", "b", None]}, {"x": [True, 1, 1]}, {"x": [1, 2]}, {"x": [1, 2, "3"]}):
        a, where, mine, theirs = behind("plain")
        halfway(a, 1)
        s = Theirs(old_names(mine)[0], "file")
        d = json.loads(m._journal(a).read_text())
        d["temps"] = {str(s.at): v for v in bad.values()} if isinstance(bad, dict) else bad
        m._journal(a).write_text(json.dumps(d))
        r = m._recover(a)
        s.stays(str(bad))
        eq([r["rolled_back"], r["clean"], mine.read_text(), len(m._stamps(a))], [True, True, VIDEO, 0], f"{bad}: the game's files go back all the same")


@test
def learning_leaves_them_too():
    fs = m.filesafe

    def begin(a):
        m.LEARN_DIR.mkdir(parents=True, exist_ok=True)
        p = user(a) / "Docs/a.ini"
        m._learn_backup(a, p)
        return p, {"format": "ini"}
    for kind in ("file", "folder", "plain"):
        for theirs_kind in Theirs.KINDS:
            a, where, mine, _ = behind(kind)
            sentinels = [Theirs(p, theirs_kind) for p in old_names(mine)]
            p, spec = begin(a)
            m._learn_write(a, p, spec, S, "2", False)
            eq(mine.read_text(), WROTE)
            assert m._learn_restore(a) and mine.read_text() == VIDEO and not mine.is_symlink()
            for s in sentinels:
                s.stays(kind)
            eq(ours_left(mine.parent), [])
    # cut short as it was to take the file's place: it's noted with the original, and goes if it's still that one
    for swapped in (None, *Theirs.KINDS):
        a, where, mine, _ = behind("file")
        p, spec = begin(a)
        real, t = fs.IO.replace, []

        def stop(x, y):
            if str(x).endswith(TMP_END):
                t.append(Path(x))
                raise Stop
            real(x, y)
        fs.IO.replace, clean = staticmethod(stop), fs.Temps.clean
        fs.Temps.clean = lambda self: None  # (the console is off: nobody cleans)
        try:
            m._learn_write(a, p, spec, S, "2", False)
        except Stop:
            pass
        finally:
            fs.IO.replace, fs.Temps.clean = staticmethod(real), clean
        eq([len(t), t[0].exists(), mine.read_text()], [1, True, VIDEO])
        s = None
        if swapped:
            t[0].unlink()
            s = Theirs(t[0], swapped)
        assert m._learn_restore(a) and mine.read_text() == VIDEO
        s.stays("learning") if s else eq(t[0].exists(), False)


# ---------------------------------------------------------------- Unreal's second place

SEC = "/Script/Made.MadeSettings"
UE_FILE = "AppData/Local/Made/Saved/Config/Windows/GameUserSettings.ini"
GROUPS = m.engines.UE_GROUP_LABEL
SG, COPY = "ScalabilityGroups/sg.ShadowQuality", f"{SEC}/CustomScalabilityGroupSettings[{list(GROUPS).index('ShadowQuality') + 1}]"


def unreal(level=3) -> int:
    """A made-up Unreal game that says each quality group twice."""
    text = f"[{SEC}]\nbUseVSync=True\nResolutionSizeX=1920\nResolutionSizeY=1080\nOverallScalabilityOption=High\n" + "".join(f"CustomScalabilityGroupSettings[{i}]={level}\n" for i in range(12)) \
        + "[ScalabilityGroups]\nsg.ResolutionQuality=100\n" + "".join(f"sg.{g}={level}\n" for g in GROUPS)
    a = game({UE_FILE: text})
    assert run(m.Plugin().get_game(a))["can_apply_graphics"]
    return a


def learn(a, **gfx):
    keys = {"sg": SG, "copy": COPY}
    profile = m._load_profile(a)
    ctx = m._tune_ctx(a, GOAL, profile)
    m._update_tune(a, GOAL, lambda gt: gt.update(gfx={keys.get(k, k): v for k, v in gfx.items()}, new=[SG]), None, ctx)


def wrote(a) -> list:
    r = optimize(a)
    assert r["ok"], r
    out = [said(a, UE_FILE, SG), said(a, UE_FILE, COPY)]
    assert run(m.Plugin().restore_last(a))["ok"]
    eq([said(a, UE_FILE, SG), said(a, UE_FILE, COPY)], ["3", "3"], "and it comes back")
    return out


def fix(a, key, value):
    assert run(m.Plugin().set_override(a, GOAL, key, value))["ok"]


@test
def the_second_place_follows_and_what_the_player_set_there_stays():
    a = unreal()
    first = wrote(a)
    eq(first[0], first[1], "both say the same")
    learn(a, sg="0")
    eq(wrote(a), ["0", "0"], "learned: it follows")
    fix(a, COPY, "2")
    eq(wrote(a), ["0", "2"], "the player set the second place: it stays")
    # set before it was learned, at the very value it has, and in either order
    for first_fix in (True, False):
        a = unreal()
        if first_fix:
            fix(a, COPY, "3")
        learn(a, sg="0")
        if not first_fix:
            fix(a, COPY, "3")
        eq(wrote(a), ["0", "3"])
    # and with the group itself set by them: neither is moved by what was learned, though it named its second place
    for gfx in ({"sg": "0"}, {"sg": "0", "copy": "0"}, {"copy": "0"}):
        a = unreal()
        fix(a, SG, "2")
        was = wrote(a)
        learn(a, **gfx)
        eq(wrote(a), was, str(gfx))
        eq(was[0], "2")


def tuned(files, gfx, mine=()):
    """_apply_tune, the real one, over a priority's entries."""
    data = {"presets": {GOAL: {"files": [dict(f) for f in files]}}}
    old = m._tune_get, m._tune_ctx, m._load_overrides
    m._tune_get, m._tune_ctx, m._load_overrides = (lambda a, g, *_: {"gfx": gfx} if g == GOAL else {}), (lambda *_: None), (lambda a: {GOAL: {k: "x" for k in mine}})
    try:
        m._apply_tune(1, data)
    finally:
        m._tune_get, m._tune_ctx, m._load_overrides = old
    return [f["value"] for f in data["presets"][GOAL]["files"]]


@test
def only_a_label_that_says_which():
    sg, copy, other = entry(SG, "3", label="Sombras"), entry(COPY, "3", label="Sombras"), entry(f"{SEC}/CustomScalabilityGroupSettings[5]", "3", label="Sombras")
    group2 = entry("ScalabilityGroups/sg.FarShadowQuality", "3", label="Sombras")
    one = {SG: "1"}
    eq([tuned([sg, copy], one), tuned([copy, sg], one)], [["1", "1"], ["1", "1"]], "in any order")
    for lab in (None, "", "  "):
        bare = [{**sg, "label": lab}, {**copy, "label": lab}, {**other, "label": lab}]
        eq(tuned(bare, one), ["1", "3", "3"], f"label {lab!r}: it says nothing")
        gone = [{k: v for k, v in f.items() if k != "label"} for f in bare]
        eq(tuned(gone, one), ["1", "3", "3"])
    for files, want in (([sg, copy, other], ["1", "3", "3"]), ([sg, group2, copy], ["1", "3", "3"]), ([group2, copy, sg], ["3", "3", "1"]), ([sg, {**copy, "file": "{user}/Docs/b.ini"}], ["1", "3"]),
                        ([sg, entry(COPY, "3", label="Reflejos")], ["1", "3"])):
        eq(tuned(files, one), want, str([(f["file"], f["key"], f["label"]) for f in files]))
    # another setting with that label isn't its group
    scale, c0 = entry(f"{SEC}/ResolutionScaling", "0.67", label="Resolución interna"), entry(f"{SEC}/CustomScalabilityGroupSettings[0]", 67, label="Resolución interna")
    eq(tuned([scale, c0], {scale["key"]: "0.5"}), ["0.5", 67])
    # each file with its own
    b = [{**f, "file": "{user}/Docs/b.ini"} for f in (sg, copy)]
    eq(tuned([sg, copy, *b], one), ["1"] * 4)
    eq([tuned([sg, copy], one, [COPY]), tuned([sg, copy], one, [SG]), tuned([sg, copy], {**one, COPY: "1"}, [SG])], [["1", "3"], ["3", "3"], ["3", "3"]])


@test
def the_other_ways_that_value_goes_along():
    """What a priority starts from (_unreal_optimal) and what's drawn as candidates (_graphics_parts) go by the same rule."""
    sg, copy = entry(SG, 3, label="Sombras"), entry(COPY, 3, label="Sombras")
    old = m._read_values, m._scales, m.optimal.optimal
    m._read_values, m._scales = (lambda *_: {SG: 3, COPY: 3}), (lambda *_: {SG: {"source": "presets", "kind": "scale", "order": ["0", "1", "2", "3"]}})
    m.optimal.optimal = lambda *_: ("1", None)
    spec = {"file": sg["file"], "format": "ini", "keys": [SG, COPY]}
    try:
        for lab, want in (("Sombras", [1, 1]), (None, [1, 3]), ("", [1, 3])):
            for order in (1, -1):
                pr = {"files": [{**sg, "label": lab}, {**copy, "label": lab}][::order]}
                m._unreal_optimal(1, spec, {}, pr, GOAL)
                eq([f["value"] for f in pr["files"]][::order], want, f"{lab!r}")
                parts = m._graphics_parts(1, spec, {"presets": {GOAL: {"files": pr["files"]}}})
                eq(parts["mirrors"], {min(SG, COPY): [max(SG, COPY)]} if lab == "Sombras" else {}, f"{lab!r}")
        pr = {"files": [sg, copy, {**copy, "key": f"{SEC}/CustomScalabilityGroupSettings[5]"}]}
        m._unreal_optimal(1, spec, {}, pr, GOAL)
        eq([f["value"] for f in pr["files"]], [1, 3, 3])
        eq(m._graphics_parts(1, spec, {"presets": {GOAL: {"files": pr["files"]}}})["mirrors"], {})
    finally:
        m._read_values, m._scales, m.optimal.optimal = old


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
