"""Protecting the player's files (plan block 00B): which file is the game's own, and writing it all or nothing.

Plain script (no pytest needed):  python3 tests/test_filesafe.py
Everything in temporary directories; filesafe.IO is patched to simulate each failure.
"""
import errno
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "py_modules"), str(Path(__file__).resolve().parent)]
from advisor import discovery, filesafe  # noqa: E402
from temps_made import Made  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="sweetspot-filesafe-")).resolve()  # (the temporary folder may be behind a link itself)
TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


INI = "[Video]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nEffectsQuality=High\n"
RICH = INI + "AntiAliasingQuality=High\nFoliageQuality=High\n"
JSON = json.dumps({"ShadowQuality": "High", "TextureQuality": "High", "ReflectionQuality": "High",
                   "EffectsQuality": "High"})
XML = ("<Settings><ShadowQuality>2</ShadowQuality><TextureQuality>2</TextureQuality>"
       "<ReflectionQuality>2</ReflectionQuality><EffectsQuality>2</EffectsQuality></Settings>")
_n = 0


def game():
    """A fresh Proton prefix and install folder."""
    global _n
    _n += 1
    root = TMP / f"g{_n}"
    prefix, install = root / "pfx", root / "common/Game"
    (prefix / "drive_c/users/steamuser/AppData/Local").mkdir(parents=True)
    install.mkdir(parents=True)
    return prefix, install


def put(path: Path, text: str, age: float = 0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if age:
        t = time.time() - age
        os.utime(path, (t, t))
    return path


def pick(prefix, install, hints=None, closes=2):
    why = {}
    best, _ = discovery.choose(discovery.discover(prefix, install, hints), hints, closes, why)
    return (Path(best["path"]).relative_to(prefix.parent) if best else None), why.get("reason")


class _reversed_walk:
    """os.walk listing every folder backwards: the choice may never depend on the directory's order."""
    def __enter__(self):
        self.orig = discovery.os.walk

        def walk(top, *a, **k):
            for d, dirs, files in self.orig(top, *a, **k):
                dirs.reverse()
                yield d, dirs, list(reversed(files))
        discovery.os.walk = walk

    def __exit__(self, *a):
        discovery.os.walk = self.orig


def both_orders(prefix, install, hints=None):
    a = pick(prefix, install, hints)
    with _reversed_walk():
        b = pick(prefix, install, hints)
    eq(a, b, "same choice in either directory order")
    return a


# ------------------------------------------------------------------ which file is the game's

@test
def template_names():
    for name in ("DefaultSettings.ini", "settings_default.ini", "config.example.ini", "Settings.Template.json",
                 "GameSettings_backup.ini", "settings-old.cfg", "OriginalSettings.xml", "sample_config.ini",
                 "DefaultGameUserSettings.ini", "settings.dist.ini", "Copy of settings.ini"):
        assert discovery.looks_template(Path(name)), name
    for name in ("settings.ini", "GameUserSettings.ini", "UserSettings.json", "Golden.ini", "Copyright.txt",
                 "OriginSettings.ini", "Distance.cfg", "config.cfg", "graphics_settings.xml"):
        assert not discovery.looks_template(Path(name)), name


@test
def template_folders_only_when_named_so():
    """A folder counts only when its whole name is a copy's: game, studio and profile folders often hold those
    words (real layouts: Documents/<Studio>/<Game>, Documents/My Games/<Game>, LocalLow/<Company>/<Game>)."""
    user = Path("/pfx/drive_c/users/steamuser")
    for rel in ("AppData/Local/Game/Templates/settings.ini", "AppData/Local/Game/Backup/2024/settings.ini",
                "AppData/Local/Game/Default Settings/settings.ini", "Documents/Game/backups/config.ini",
                "Documents/Game/Backup_2023/settings.ini", "Documents/Game/Backup (1)/settings.ini",
                "Documents/Game/Config.bak/settings.ini", "Documents/Game/settings_backup/settings.ini"):
        assert discovery.looks_template(user / rel, user / rel.split("/")[0]), rel
    for rel in ("Documents/Larian Studios/Divinity Original Sin 2 Definitive Edition/graphicSettings.lsx",
                "Documents/My Games/OldWorld/settings.ini", "Documents/My Games/Original War/config.ini",
                "AppData/LocalLow/Broken Rules/Old Man's Journey/settings.json",
                "AppData/LocalLow/Erik Asmussen/Factory Town/settings.json",
                "Documents/Game/Profiles/Default/settings.ini", "Documents/Game/users/default/config.ini",
                "Documents/Euro Truck Simulator 2/profiles/default/config.cfg",
                "AppData/Local/Old World/settings.ini"):
        assert not discovery.looks_template(user / rel, user / rel.split("/")[0]), rel
    install = Path("/common/Game")
    assert discovery.looks_template(install / "Defaults/settings.ini", install)
    assert not discovery.looks_template(install / "Config/settings.ini", install)


@test
def a_games_own_folder_name_never_hides_its_file():
    prefix, install = game()
    f = put(prefix / "drive_c/users/steamuser/Documents/Larian Studios/Divinity Original Sin 2/graphicSettings.ini", INI)
    for hints in (None, {"files": [f], "patterns": [str(f.parent)], "registry": []}):
        got, why = both_orders(prefix, install, hints)
        assert got is not None and got.name == "graphicSettings.ini", (got, why)


@test
def the_users_file_wins_over_a_richer_template_in_any_format():
    for ext, real, tpl_text in ((".ini", INI, RICH), (".json", JSON, JSON[:-1] + ', "FoliageQuality": "High"}'),
                                (".xml", XML, XML)):
        prefix, install = game()
        base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
        put(base / f"settings{ext}", real)
        for d in (f"DefaultSettings{ext}", f"Templates/settings{ext}", f"settings.example{ext}",
                  f"Backup/settings{ext}"):
            put(base / d, tpl_text)
        got, _ = both_orders(prefix, install)
        eq(str(got), f"pfx/drive_c/users/steamuser/AppData/Local/Game/settings{ext}", ext)


@test
def only_templates_nothing_is_taken():
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
    put(base / "DefaultSettings.ini", RICH)
    put(install / "Templates/settings.ini", RICH)
    eq(both_orders(prefix, install), (None, "template"))


@test
def a_template_the_index_points_to_isnt_taken_either():
    prefix, install = game()
    tpl = put(install / "default_settings.ini", RICH)
    hints = {"files": [tpl], "patterns": [str(install)], "registry": []}
    eq(both_orders(prefix, install, hints), (None, "template"))


@test
def two_copies_the_newest_is_the_one_in_use():
    """Unreal games often keep Windows/ and WindowsNoEditor/: the one the game wrote last."""
    prefix, install = game()
    cfg = prefix / "drive_c/users/steamuser/AppData/Local/Game/Saved/Config"
    ue = "[ScalabilityGroups]\nsg.ShadowQuality=3\nsg.TextureQuality=3\nsg.EffectsQuality=3\n"
    put(cfg / "Windows/GameUserSettings.ini", ue, age=3 * 86400)
    put(cfg / "WindowsNoEditor/GameUserSettings.ini", ue)
    got, _ = both_orders(prefix, install)
    assert str(got).endswith("WindowsNoEditor/GameUserSettings.ini"), got
    put(cfg / "Windows/GameUserSettings.ini", ue)  # now both written at the same time: nothing tells them apart
    put(cfg / "WindowsNoEditor/GameUserSettings.ini", ue)
    eq(both_orders(prefix, install), (None, "ambiguous"))


@test
def the_users_folder_over_the_install_folder():
    prefix, install = game()
    put(install / "settings.ini", INI)  # shipped with the game, even if newer
    put(prefix / "drive_c/users/steamuser/Documents/Game/settings.ini", INI, age=86400)
    got, _ = both_orders(prefix, install)
    eq(str(got), "pfx/drive_c/users/steamuser/Documents/Game/settings.ini")


@test
def different_settings_by_rank_or_none():
    """Two different files: the one with more graphics settings is chosen; with exactly the same rank and nothing
    else to tell them apart (same place, same time), neither: their names or order never decide."""
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
    put(base / "graphics.ini", INI + "AntiAliasingQuality=High\n")
    put(base / "display_settings.ini", "[Display]\nWidth=1280\nHeight=800\nFullscreen=1\nVSync=0\n")
    got, why = both_orders(prefix, install)
    eq((str(got).rsplit("/", 1)[-1], why), ("graphics.ini", None))
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
    t = time.time()
    for n in ("graphics.ini", "display_settings.ini"):
        os.utime(put(base / n, "[Display]\nWidth=1280\nHeight=800\nFullscreen=1\nVSync=0\n"
                 if n.startswith("display") else INI), (t, t))
    eq(both_orders(prefix, install), (None, "ambiguous"))


@test
def a_session_never_picks_between_equals():
    """Two profile folders whose settings both changed in the session, same keys, same time: abstain, whether at
    close (passive) or in Learn; with one changed later than the other by over a minute, that one."""
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
    a, b = put(base / "profileA/settings.ini", INI, age=3600), put(base / "profileB/settings.ini", INI, age=3600)
    before = discovery.snapshot(prefix, install)
    t = time.time()
    for f in (a, b):
        f.write_text(INI.replace("High", "Low"))
        os.utime(f, (t, t))
    for passive in (True, False):
        for order in (1, -1):
            res = discovery.learn(before, prefix, install, strict=passive)[::order]
            why = {}
            eq((discovery.pick_observed(res, why, passive), why.get("reason")), (None, "ambiguous"),
               f"passive {passive} order {order}")
    os.utime(a, (t - 600, t - 600))
    res = discovery.learn(before, prefix, install, strict=True)
    eq(Path(discovery.pick_observed(res)["path"]).parent.name, "profileB")


@test
def a_template_the_game_was_seen_changing_is_its_own():
    """Learning compares the folder before and after the player changes the graphics: a file that changed is in use,
    whatever its name. It keeps the evidence (observed) and still ranks below an ordinary name."""
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local/Game"
    f = put(base / "DefaultSettings.ini", INI, age=60)
    before = discovery.snapshot(prefix, install)
    put(f, INI.replace("High", "Low"))
    res = discovery.learn(before, prefix, install)
    eq((Path(res[0]["path"]).name, res[0]["template"], res[0]["observed"]), ("DefaultSettings.ini", True, True))


# ------------------------------------------------------------------ writing all or nothing

class Fail:
    """filesafe.IO patched: the n-th call of one operation raises. game: of the ones that write or replace the game's files, and not the journal."""
    def __init__(self, op, n=1, exc=None, after=False, game=False):
        self.op, self.n, self.exc, self.after, self.game = op, n, exc or OSError(errno.EIO, "simulated"), after, game

    def __enter__(self):
        self.orig = getattr(filesafe.IO, self.op)
        count = [0]

        def f(*a, **k):
            count[0] += not self.game or str(a[0]).endswith(filesafe.TMP_END)
            if count[0] == self.n and (not self.game or str(a[0]).endswith(filesafe.TMP_END)):
                if self.after:
                    self.orig(*a, **k)
                raise self.exc
            return self.orig(*a, **k)
        setattr(filesafe.IO, self.op, staticmethod(f))
        return self

    def __exit__(self, *a):
        setattr(filesafe.IO, self.op, staticmethod(self.orig))


class Stop(BaseException):
    pass


def files3():
    """Three files of one operation: two changed, one created; plus one removed."""
    d = TMP / f"w{len(list(TMP.glob('w*')))}"
    a, b = put(d / "a.ini", "a=1\n"), put(d / "sub/b.json", '{"b": 1}')
    gone = put(d / "gone.cfg", "x=1\n")
    new = d / "new/c.ini"
    targets = {a: b"a=2\n", b: b'{"b": 2}', new: b"c=1\n", gone: None}
    state = lambda: {p: (p.read_bytes() if p.exists() else None) for p in targets}  # noqa: E731
    return d, targets, state


def op(d, targets):
    bdir = d / "copies/1"
    filesafe.preflight(targets)
    filesafe.backup(bdir, list(targets), {"kind": "optimize"})
    filesafe.commit(targets, bdir, d / "journal.json")
    return bdir


def nameless(d) -> bool:
    """This disk makes files with no name."""
    fd = filesafe._nameless(d)
    if fd is not None:
        os.close(fd)
    return fd is not None


def leftovers(d):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.name.endswith(".sweetspot-tmp")
                  or p.name == "journal.json")


@test
def several_files_all_written():
    d, targets, state = files3()
    bdir = op(d, targets)
    eq(state(), {p: v for p, v in targets.items()}, "all written, one removed, one created")
    eq(leftovers(d), [], "no temporary file or journal")
    man = json.loads((bdir / "manifest.json").read_text())
    eq([e["existed"] for e in man["files"]], [True, True, False, True])
    r = filesafe.put_back(list(targets), bdir)
    eq((len(r["restored"]), r["failed"], r["missing"]), (4, [], []))
    eq(state()[d / "a.ini"], b"a=1\n", "the copy puts it back")
    assert not (d / "new/c.ini").exists() and (d / "gone.cfg").exists()


@test
def a_failure_on_any_file_rolls_back_the_others():
    """The three files are replaced one by one; the removal is an unlink."""
    for op_name, n, replaced in (("replace", 1, 0), ("replace", 2, 1), ("replace", 3, 2), ("unlink", 1, 3)):
        d, targets, state = files3()
        before = state()
        bdir = d / "copies/1"
        filesafe.backup(bdir, list(targets), {})
        seen = []
        orig = filesafe.put_back
        filesafe.put_back = lambda paths, b, _o=orig, **k: seen.append(len(paths)) or _o(paths, b, **k)
        try:
            with Fail(op_name, n=n, game=op_name == "replace"):
                filesafe.commit(targets, bdir, d / "journal.json")
            raise AssertionError("no failure")
        except filesafe.Failed as f:
            eq((f.code, f.rolled_back), ("write_failed", True), f"{op_name} {n}")
        finally:
            filesafe.put_back = orig
        eq(seen, [replaced] if replaced else [], f"{op_name} {n}: files put back")
        eq(state(), before, f"{op_name} {n}: every file as before")
        eq(leftovers(d), [], f"{op_name} {n}")


@test
def a_failed_rollback_keeps_the_copy_and_says_so():
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    orig = filesafe.IO.replace
    calls = [0]

    def replace(src, dst):
        calls[0] += not str(dst).endswith("journal.json")
        if calls[0] >= 2 and not str(dst).endswith("journal.json"):  # the 2nd file, then the rollback, fail
            raise OSError(errno.EIO, "disk gone")
        return orig(src, dst)
    filesafe.IO.replace = staticmethod(replace)
    try:
        filesafe.commit(targets, bdir, d / "journal.json")
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq((f.code, f.rolled_back), ("partial", False))
    finally:
        filesafe.IO.replace = staticmethod(orig)
    assert (bdir / "manifest.json").exists(), "the copy stays for Restore"
    assert (d / "journal.json").exists(), "and the journal, to try again"
    r = filesafe.recover(d / "journal.json")
    eq(r["rolled_back"], True, "recovered once the disk works")
    eq(state()[d / "a.ini"], b"a=1\n")


@test
def interrupted_anywhere_is_recovered():
    for op_name, n in (("write_bytes", 1), ("write_bytes", 2), ("replace", 1), ("replace", 2), ("replace", 3)):
        d, targets, state = files3()
        before = state()
        bdir = d / "copies/1"
        filesafe.backup(bdir, list(targets), {})
        with Made(filesafe) as made:
            try:
                with Fail(op_name, n=n, exc=Stop(), after=True, game=True):
                    filesafe.commit(targets, bdir, d / "journal.json")
            except Stop:
                pass
        assert (d / "journal.json").exists(), (op_name, n)
        # the one just written, where it has a name from the start: when it changed wasn't noted yet, so it can't be told and it stays. Only that one
        unsure = made.unproved(d / "journal.json")
        eq(len(unsure), int(op_name == "write_bytes" and not nameless(d)), f"{op_name} {n}")
        r = filesafe.recover(d / "journal.json")
        eq(r["rolled_back"], True, f"{op_name} {n}")
        eq(state(), before, f"{op_name} {n}: as before the operation")
        eq(leftovers(d), [str(Path(t).relative_to(d)) for t in unsure], f"{op_name} {n}")
        eq(made.there(), unsure, "and it's the very same file")
        eq(filesafe.recover(d / "journal.json"), None, "nothing pending afterwards")


@test
def an_unreadable_journal_is_set_aside_not_guessed():
    d = TMP / "badjournal"
    put(d / "journal.json", "{not json")
    eq(filesafe.recover(d / "journal.json")["rolled_back"], False)
    assert not (d / "journal.json").exists() and len(list(d.glob("journal.failed-*.json"))) == 1, "never blocks again"
    put(d / "journal.json", "{again")
    filesafe.recover(d / "journal.json")
    eq(len(list(d.glob("journal.failed-*.json"))), 2, "each failure kept")
    eq(filesafe.recover(d / "journal.json"), None)


@test
def recovery_leaves_alone_what_the_player_changed_since():
    """Interrupted after replacing two files; then the player changes one of them in the game. Recovery undoes the
    other one only."""
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=2, exc=Stop(), after=True, game=True):  # a.ini and b.json replaced
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    (d / "a.ini").write_bytes(b"a=player\n")
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"]), (True, False), "done, but the copy must stay: it holds the player's original")
    eq((d / "a.ini").read_bytes(), b"a=player\n", "the player's change stays")
    eq((d / "sub/b.json").read_bytes(), b'{"b": 1}', "ours is undone")


@test
def recovery_never_recreates_an_uninstalled_game():
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=2, exc=Stop(), after=True, game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    shutil.rmtree(d / "sub")  # uninstalled, or on a card not mounted yet
    r = filesafe.recover(d / "journal.json")
    assert not (d / "sub").exists(), "the folder isn't made again"
    eq((d / "a.ini").read_bytes(), b"a=1\n")
    eq((r["rolled_back"], r["clean"], r["waiting"]), (False, False, True))
    assert not (d / "journal.json").exists(), "waiting doesn't block the game"
    eq(len(list(d.glob("journal.waiting-*.json"))), 1)
    eq(filesafe.recover_waiting(d)[0]["waiting"], True, "still gone: still waiting")
    (d / "sub").mkdir()
    (d / "sub/b.json").write_bytes(b'{"b": 2}')  # the card is back, with what the operation wrote
    r = filesafe.recover_waiting(d)[0]
    eq((r["rolled_back"], r["clean"]), (True, True))
    eq((d / "sub/b.json").read_bytes(), b'{"b": 1}')
    eq(list(d.glob("journal.*")), [], "nothing left pending")


@test
def a_journal_waits_only_so_long():
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=2, exc=Stop(), after=True, game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    shutil.rmtree(d / "sub")
    filesafe.recover(d / "journal.json")
    w = next(d.glob("journal.waiting-*.json"))
    old = time.time() - (filesafe.WAIT_DAYS + 1) * 86400
    os.utime(w, (old, old))
    filesafe.recover_waiting(d)
    eq((len(list(d.glob("journal.waiting-*.json"))), len(list(d.glob("journal.failed-*.json")))), (0, 1))
    assert (bdir / "manifest.json").exists(), "the copy stays for Restore"


@test
def a_created_file_whose_folder_is_gone_is_as_the_copy_says():
    """new/c.ini didn't exist before: with new/ removed, it is as the copy says (absent), not waiting."""
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("unlink", n=1, exc=Stop(), after=True):  # all three replaced and gone.cfg removed
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    shutil.rmtree(d / "new")
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"], r["waiting"]), (True, True, False))


@test
def recovery_never_raises():
    """An unreachable folder (no x permission) during recovery: reported as failed, not raised."""
    if os.geteuid() == 0:
        return
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=2, exc=Stop(), after=True, game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    (d / "sub").chmod(0o600)
    try:
        r = filesafe.recover(d / "journal.json")
    finally:
        (d / "sub").chmod(0o755)
    eq((r["rolled_back"], r["clean"]), (False, False))
    assert (bdir / "manifest.json").exists()


@test
def commit_raises_only_its_verdict():
    """The journal can't be removed after a successful write: undone and reported, or reported as partial with the
    copy kept. A rollback that itself fails: partial."""
    d, targets, state = files3()
    before = state()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    orig = filesafe._quiet
    calls = [0]

    def quiet(fn, *a):  # the journal's first unlink (after success) fails
        if getattr(fn, "__self__", None) == d / "journal.json" and calls[0] == 0:
            calls[0] += 1
            return False
        return orig(fn, *a)
    filesafe._quiet = quiet
    try:
        filesafe.commit(targets, bdir, d / "journal.json")
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq((f.code, f.rolled_back), ("write_failed", True), "undone")
    finally:
        filesafe._quiet = orig
    eq(state(), before)
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    orig_replace = filesafe.IO.replace
    n = [0]

    def replace(src, dst):
        n[0] += str(src).endswith(filesafe.TMP_END)  # (the game's files, and what comes after)
        if n[0] == 2 and str(src).endswith(filesafe.TMP_END):
            n[0] += 1
            raise OSError(errno.EIO, "fails")
        if n[0] > 2:
            raise PermissionError(errno.EACCES, "rollback fails too")
        return orig_replace(src, dst)
    filesafe.IO.replace = staticmethod(replace)
    try:
        filesafe.commit(targets, bdir, d / "journal.json")
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq((f.code, f.rolled_back), ("partial", False))
    finally:
        filesafe.IO.replace = staticmethod(orig_replace)


@test
def a_journal_of_another_live_process_is_busy():
    d = TMP / "busy"
    me = filesafe._owner()
    for pid, want in ((os.getppid(), True), (os.getpid(), False), (2 ** 22 + 7, False)):
        put(d / "journal.json", json.dumps({"owner": {**me, "pid": pid}, "files": [], "copy": "x"}))
        eq(filesafe.busy(d / "journal.json"), want, f"pid {pid}")
    put(d / "journal.json", json.dumps({"owner": {"boot": "another-boot", "pid": os.getppid()}}))
    eq(filesafe.busy(d / "journal.json"), False, "a previous boot")


@test
def an_unreadable_file_is_a_failure_not_a_change():
    if os.geteuid() == 0:
        return  # root reads anything
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=1, exc=Stop(), after=True, game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
    except Stop:
        pass
    (d / "a.ini").chmod(0)
    try:
        r = filesafe.recover(d / "journal.json")
    finally:
        (d / "a.ini").chmod(0o644)
    eq((r["rolled_back"], r["clean"]), (False, False))
    assert (bdir / "manifest.json").exists()


@test
def a_source_that_vanishes_is_a_failed_write():
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        filesafe.commit({d / "a.ini": d / "nowhere.bak"}, bdir, d / "journal.json")
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq((f.code, f.rolled_back), ("write_failed", True))
    eq(leftovers(d), [])


@test
def records_go_back_with_the_files_and_only_once():
    """commit(meta=..., finish=False) keeps the journal: recover() puts back files and records; an undo stopped after
    its first file is finished by the next recover(); a third changes nothing. A record that can't go back: not
    rolled back."""
    d, targets, state = files3()
    before = state()
    rec = d / "applied.json"
    rec.write_bytes(b'{"preset": "calidad"}')
    gone = d / "last.json"  # absent before: removed when undone
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    filesafe.commit(targets, bdir, d / "journal.json", meta={str(rec): rec.read_bytes(), str(gone): None},
                    finish=False)
    assert (d / "journal.json").exists(), "kept until done()"
    filesafe.recorded(d / "journal.json", {str(rec): b'{"preset": "bateria"}', str(gone): b"{}"})  # before writing
    rec.write_bytes(b'{"preset": "bateria"}')
    gone.write_bytes(b"{}")
    with Fail("replace", n=1, exc=Stop(), after=True, game=True):  # the undo stops after its first file
        try:
            filesafe.recover(d / "journal.json")
        except Stop:
            pass
    assert (d / "journal.json").exists() and state() != before, "half undone, still pending"
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"], state(), rec.read_bytes(), gone.exists()),
       (True, True, before, b'{"preset": "calidad"}', False))
    eq(filesafe.recover(d / "journal.json"), None, "again: nothing")
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    filesafe.commit(targets, bdir, d / "journal.json", meta={str(d / "no/such/dir/x.json"): b"{}"}, finish=False)
    filesafe.recorded(d / "journal.json", {str(d / "no/such/dir/x.json"): b'{"a": 1}'})
    (d / "no").write_text("a file where a folder should be")
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"]), (False, False), "a record that can't go back")
    assert (bdir / "manifest.json").exists(), "the copy is listed for Restore"


def recorded_op(d, targets, bdir, rec, before, after):
    """An operation written and recorded (rec: before → after), stopped before done()."""
    rec.write_bytes(before)
    filesafe.backup(bdir, list(targets), {})
    filesafe.commit(targets, bdir, d / "journal.json", meta={str(rec): before}, finish=False)
    filesafe.recorded(d / "journal.json", {str(rec): after})
    rec.write_bytes(after)


@test
def only_what_the_operation_recorded_is_undone():
    """Written to the records since (a goal, an FPS limit): kept, and the operation's own changes undone (clean). A
    key the operation set and something changed again since: the later value stays (not clean). Again: nothing."""
    d, targets, state = files3()
    rec = d / "last.json"
    recorded_op(d, targets, d / "copies/1", rec, b'{"preset": "calidad", "goal": "g1"}',
                b'{"preset": "bateria", "goal": "g1", "total": 5}')
    rec.write_bytes(b'{"preset": "bateria", "goal": "g2", "total": 5, "fps_cap": 40}')
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"]), (True, True))
    eq(json.loads(rec.read_bytes()), {"preset": "calidad", "goal": "g2", "fps_cap": 40})
    eq(filesafe.recover(d / "journal.json"), None)
    d, targets, state = files3()
    rec = d / "last.json"
    recorded_op(d, targets, d / "copies/1", rec, b'{"preset": "calidad"}', b'{"preset": "bateria", "total": 5}')
    rec.write_bytes(b'{"preset": "bateria", "total": 7}')
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"], json.loads(rec.read_bytes())), (True, False, {"preset": "calidad", "total": 7}))
    d, targets, state = files3()
    rec = d / "last.json"
    recorded_op(d, targets, d / "copies/1", rec, b'{"preset": "calidad"}', b'{"preset": "bateria"}')
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"], rec.read_bytes()), (True, True, b'{"preset": "calidad"}'), "untouched since")


@test
def records_not_journaled_were_never_written():
    """Stopped before its records were journaled: the operation wrote none; whatever they hold now (the player's
    later choices) stays, and the files go back."""
    d, targets, state = files3()
    before = state()
    rec = d / "last.json"
    rec.write_bytes(b'{"goal": "bateria", "queued": "bateria"}')
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    filesafe.commit(targets, bdir, d / "journal.json", meta={str(rec): rec.read_bytes()}, finish=False)
    rec.write_bytes(b'{"goal": "equilibrado"}')  # the player cancelled the queue and chose another goal
    r = filesafe.recover(d / "journal.json")
    eq((r["rolled_back"], r["clean"], state(), rec.read_bytes()), (True, True, before, b'{"goal": "equilibrado"}'))


@test
def records_stay_while_a_file_cant_go_back():
    """A file that can't be put back (unreadable) or whose folder is gone: the records keep saying what is on disk.
    Tried again after later operations recorded: their changes are kept."""
    if os.geteuid() == 0:
        return
    d, targets, state = files3()
    rec = d / "last.json"
    recorded_op(d, targets, d / "copies/1", rec, b'{"preset": "calidad"}', b'{"preset": "bateria"}')
    (d / "sub").chmod(0o600)
    try:
        r = filesafe.recover(d / "journal.json")
    finally:
        (d / "sub").chmod(0o755)
    eq((r["rolled_back"], rec.read_bytes()), (False, b'{"preset": "bateria"}'))
    d, targets, state = files3()
    rec = d / "last.json"
    recorded_op(d, targets, d / "copies/1", rec, b'{"preset": "calidad"}', b'{"preset": "bateria"}')
    shutil.move(d / "sub", d / "sub.away")  # the card isn't mounted
    r = filesafe.recover(d / "journal.json")
    eq((r["waiting"], rec.read_bytes()), (True, b'{"preset": "bateria"}'))
    rec.write_bytes(b'{"preset": "equilibrado", "goal": "g"}')  # a later Optimize recorded
    shutil.move(d / "sub.away", d / "sub")
    r = filesafe.recover_waiting(d)[0]
    eq((r["rolled_back"], json.loads(rec.read_bytes())), (True, {"preset": "equilibrado", "goal": "g"}))


@test
def a_malformed_journal_is_set_aside():
    for bad in ([1, 2], {"x": 3}, "text"):
        d, targets, state = files3()
        bdir = d / "copies/1"
        filesafe.backup(bdir, list(targets), {})
        filesafe.commit(targets, bdir, d / "journal.json", finish=False)
        j = json.loads((d / "journal.json").read_text())
        (d / "journal.json").write_text(json.dumps({**j, "meta": bad}))
        r = filesafe.recover(d / "journal.json")
        eq((r["state"], (d / "journal.json").exists()), ("unreadable", False), repr(bad))


@test
def done_confirms_and_ends():
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    filesafe.commit(targets, bdir, d / "journal.json", finish=False)
    eq(filesafe.provisional(bdir), True)
    eq(filesafe.done(bdir, d / "journal.json"), True)
    eq((filesafe.provisional(bdir), (d / "journal.json").exists(), filesafe.recover(d / "journal.json")),
       (False, False, None))


@test
def a_copy_is_provisional_until_confirmed():
    """backup() leaves an unlisted copy; commit() confirms it on success, and on a partial failure (Restore's way
    back); a failure that changed nothing leaves it unconfirmed."""
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    eq(((bdir / "manifest.json").exists(), filesafe.provisional(bdir)), (False, True))
    filesafe.commit(targets, bdir, d / "journal.json")
    eq(((bdir / "manifest.json").exists(), filesafe.provisional(bdir)), (True, False))
    d, targets, state = files3()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("replace", n=1, game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
    except filesafe.Failed as f:
        eq(f.rolled_back, True)
    eq(filesafe.provisional(bdir), True, "nothing changed: not a Restore target")


@test
def an_unconfirmed_copy_goes_only_when_provably_unused():
    d = TMP / "orph"
    a, b = d / "1", d / "2"
    for x in (a, b):
        put(x / filesafe.PENDING, "{}")
    eq(sorted(x.name for x in filesafe.orphans(d, 0)), ["1", "2"])
    eq(filesafe.orphans(d), [], "a copy being taken now is never one")
    put(d / "journal.waiting-1.json", json.dumps({"copy": str(a)}))
    eq([x.name for x in filesafe.orphans(d, 0)], ["2"], "one a journal refers to stays")
    put(d / "journal.failed-2.json", "{broken")
    eq(filesafe.orphans(d, 0), [], "a journal that can't be read may refer to any")


@test
def a_template_folder_is_judged_from_the_search_root():
    prefix, install = game()
    base = prefix / "drive_c/users/steamuser/AppData/Local"
    eq(discovery.template_at(base / "Game/Backup/settings.ini", prefix, install), True)
    eq(discovery.template_at(base / "Game/settings.ini", prefix, install), False)
    eq(discovery.looks_template(base / "Game/Backup/settings.ini"), False, "(the name alone says nothing)")
    eq(discovery.template_at(base / "Backup Game/settings.ini", prefix, install), False, "a game's own folder")


@test
def passive_play_never_adopts_a_template():
    good = {"keys": ["a", "b", "c"], "template": False, "path": "settings.ini"}
    tpl = {"keys": ["a", "b", "c", "d"], "template": True, "path": "DefaultSettings.ini"}
    eq(discovery.passive_pick([tpl, good]), good)
    eq(discovery.passive_pick([tpl]), None)


@test
def preflight_stops_before_anything_happens():
    d, targets, state = files3()
    orig = filesafe.IO.disk_usage
    filesafe.IO.disk_usage = staticmethod(lambda p: shutil._ntuple_diskusage(1, 1, 10))
    try:
        filesafe.preflight(targets)
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq(f.code, "no_space")
    finally:
        filesafe.IO.disk_usage = staticmethod(orig)
    if os.geteuid() != 0:  # root ignores permissions
        (d / "sub").chmod(0o555)
        try:
            filesafe.preflight(targets)
            raise AssertionError("no failure")
        except filesafe.Failed as f:
            eq(f.code, "permission")
        finally:
            (d / "sub").chmod(0o755)


@test
def a_bad_copy_leaves_no_folder():
    d, targets, state = files3()
    for case in (Fail("copy2", n=2), Fail("write_bytes", n=1)):  # second file's copy; the manifest
        bdir = d / f"copies/{case.op}"
        try:
            with case:
                filesafe.backup(bdir, list(targets), {})
            raise AssertionError("no failure")
        except filesafe.Failed as f:
            eq(f.code, "backup_failed", case.op)
        assert not bdir.exists(), case.op
    # a copy that doesn't match the file is a failed copy
    bdir = d / "copies/mismatch"
    orig = filesafe.IO.copy2
    filesafe.IO.copy2 = staticmethod(lambda s, t: Path(t).write_bytes(b"garbage"))
    try:
        filesafe.backup(bdir, list(targets), {})
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq(f.code, "backup_failed")
    finally:
        filesafe.IO.copy2 = staticmethod(orig)
    assert not bdir.exists()


@test
def no_space_while_writing():
    d, targets, state = files3()
    before = state()
    bdir = d / "copies/1"
    filesafe.backup(bdir, list(targets), {})
    try:
        with Fail("write_bytes", n=2, exc=OSError(errno.ENOSPC, "No space left on device"), game=True):
            filesafe.commit(targets, bdir, d / "journal.json")
        raise AssertionError("no failure")
    except filesafe.Failed as f:
        eq((f.code, f.rolled_back), ("no_space", True))
    eq(state(), before)
    eq(leftovers(d), [])


if __name__ == "__main__":
    failed = 0
    try:
        for fn in TESTS:
            try:
                fn()
                print(f"ok    {fn.__name__}")
            except Exception:
                failed += 1
                print(f"FAIL  {fn.__name__}")
                traceback.print_exc()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    sys.exit(1 if failed else 0)
