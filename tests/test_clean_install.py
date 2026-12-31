"""Clean install (plan block 00): what SweetSpot does for a player with none of the developer's data.

Plain script (no pytest needed):  python3 tests/test_clean_install.py
Each device and variant runs in its own process (tests/clean_env.py): temporary directories, simulated Ally X and
Steam Deck LCD, no network, no Power Control, no Claude Code, no subprocess. Nothing on the real machine is written.

Two kinds of test:
- @test: behaviour that is required today. A failure is a regression.
- @known("block", "why"): a defect reproduced at bb44113. The test asserts the behaviour we want; while its
  assertion fails it is reported as KNOWN and doesn't fail the run. Once it passes the run fails (FIXED), so the fix
  is noticed and the test is moved to @test in the block that fixes it. Any other exception is an ERROR, never a
  known defect: a broken test can't hide behind one.
"""
import json
import re
import os
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "py_modules"))
from advisor import learn, performance  # noqa: E402

DEVICES = ("rog_ally_x", "steam_deck_lcd")
VARIANTS = ("bare", "dist", "history")
DEFAULT_W = {"rog_ally_x": 18, "steam_deck_lcd": 9}  # the device's Balanced default: a seed, not a measurement
EDITABLE = ("INI", "JSON", "Unreal", "Shortcut")
NOTHING = ("Empty", "Small", "Binary")


def _run(dv, env=None):
    r = subprocess.run([sys.executable, str(HERE / "clean_env.py"), *dv], capture_output=True, text=True,
                       timeout=300, cwd=HERE.parent, env={**os.environ, **(env or {})})
    if r.returncode:
        raise RuntimeError(f"clean_env {dv} failed:\n{r.stderr[-3000:]}")
    return dv, json.loads(r.stdout)


with ThreadPoolExecutor(max_workers=3) as pool:
    R = dict(pool.map(_run, [(d, v) for d in DEVICES for v in VARIANTS]))
    # The same run without CLOCK_BOOTTIME (macOS has none): the tests' own boot clock stands in for it
    NO_BOOT = pool.submit(_run, ("rog_ally_x", "dist"), {"SWEETSPOT_TEST_NO_BOOTTIME": "1"}).result()[1]

TESTS = []


def test(fn):
    TESTS.append((fn, None))
    return fn


def known(block, why):
    def wrap(fn):
        TESTS.append((fn, (block, why)))
        return fn
    return wrap


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def every():
    for (dev, var), res in R.items():
        for i, run in enumerate(res["runs"]):
            yield f"{dev}/{var}/run{i}", dev, var, run


# ------------------------------------------------------------------ isolation

@test
def isolated_and_offline():
    for (dev, var), res in R.items():
        eq(res["device"], dev, "simulated device")
        assert all(b.startswith("subprocess.run:busctl") for b in res["blocked"]), (dev, var, res["blocked"])
        if var == "bare":
            eq(res["index_entries"], 0, f"{dev}: bare runs without any Ludusavi index")


@test
def both_devices_same_result_but_watts():
    """The same files give the same graphics on both devices; only the power seed differs."""
    for var in VARIANTS:
        a, b = R[("rog_ally_x", var)]["runs"], R[("steam_deck_lcd", var)]["runs"]
        strip = lambda runs: [{n: {k: v for k, v in c.items() if k != "watts"} for n, c in r.items()} for r in runs]  # noqa: E731
        eq(strip(a), strip(b), var)


@test
def profiles_catalogue_and_index_change_nothing_for_unknown_games():
    """A game nobody has seen is handled the same with or without the bundled data. (The index is generated and
    not in Git: without it, as in CI, dist has no index either; index_entries says which one ran.)"""
    for dev in DEVICES:
        eq(R[(dev, "bare")]["runs"][0], R[(dev, "dist")]["runs"][0], dev)


@test
def runs_without_boottime_clock():
    """Tests only: where time.CLOCK_BOOTTIME is missing the suite simulates it, and the results don't change."""
    eq(NO_BOOT["boottime_simulated"], True, "simulated")
    same = R[("rog_ally_x", "dist")]
    eq(same["boottime_simulated"], hasattr(__import__("time"), "CLOCK_BOOTTIME") is False, "native clock here")
    def strip(r):
        r = json.loads(json.dumps({k: v for k, v in r.items() if k not in ("boottime_simulated", "partial")}))
        tr = ((r.get("evidence") or {}).get("comparison") or {}).get("trace") or {}
        for k in ("a", "b"):  # when each session was recorded: the clock moves between the two runs
            tr.pop(k, None)
        for name in ("no_profile", "shortcut"):  # sessions closed during the run carry the time they were saved
            for row in ((r.get("measure_view") or {}).get(name) or {}).get("rows") or []:
                row[1] = None
        tf = r.get("trial_flow") or {}
        if tf.get("views"):  # the trial's id and dates: new on every run
            tf["views"] = _views_norm(tf["views"])
        return r
    eq(strip(NO_BOOT), strip(same), "same results")


@test
def history_gives_the_same_result():
    for dev in DEVICES:
        a, b = R[(dev, "history")]["runs"]
        eq(a, b, f"{dev}: second run, with the first one's data")


# ------------------------------------------------------------------ graphics on fictional games

@test
def editable_files_apply_and_restore_byte_identical():
    for where, dev, var, run in every():
        for name in EDITABLE:
            c = run[name]
            assert c["detected"] and c["can_apply"] and c["keys"] >= 4, (where, name, c)
            assert c["apply_ok"] and c["file_changed"], (where, name, c)
            assert c["restore_ok"] and c["restored_identical"], (where, name, c)


@test
def non_graphics_keys_are_never_written():
    for where, dev, var, run in every():
        for name in ("INI", "JSON", "Shortcut"):
            assert "MusicVolume" not in run[name]["changed_keys"], (where, name)


@test
def unknown_numeric_scale_stays_manual():
    for where, dev, var, run in every():
        c = run["Numbers"]
        assert c["detected"] and c["manual"] and not c["can_apply"] and not c["file_changed"], (where, c)


@test
def nothing_editable_nothing_written():
    for where, dev, var, run in every():
        for name in NOTHING:
            c = run[name]
            assert not c["can_apply"] and not c["keys"] and not c.get("file_changed"), (where, name, c)


@test
def fps_limit_only_for_steam_games():
    for where, dev, var, run in every():
        eq(run["Shortcut"]["fps_cap_available"], False, where)
        assert all(run[n]["fps_cap_available"] for n in run if n != "Shortcut"), where


@test
def power_seed_is_the_device_default():
    for where, dev, var, run in every():
        for name in EDITABLE:
            eq(run[name]["watts"], DEFAULT_W[dev], f"{where} {name}")


@test
def native_game_found_without_prefix():
    """U4: with no Proton prefix, a folder whose programs are Linux ones is searched (tests/test_installs.py)."""
    for where, dev, var, run in every():
        c = run["Native"]
        assert c["native_direct_candidates"] >= 1, where  # the finder itself does see it
        assert c["detected"], (where, c)


@test
def decoy_files_are_never_written():
    """00B: a template with more graphics keys than the game's file, a copy in a Templates folder and another game's
    file: the game's own settings.ini is chosen and only it is written."""
    for where, dev, var, run in every():
        c = run["Decoy"]
        assert c["decoys_untouched"] and c["file_changed"], (where, c)
        eq(c["file"], "{user}/AppData/Local/Decoy/settings.ini", where)


@test
def a_template_detected_by_an_earlier_version_is_never_written():
    for (dev, var), res in R.items():
        eq(res["legacy_template"], {"ok": False, "code": "template", "error": True, "template_identical": True},
           f"{dev}/{var}")


@test
def an_earlier_versions_guess_on_a_copy_is_judged_again():
    """Updating: a guess saved before 00B on a backup or template folder, or on a copy in the install folder, is set
    aside; the game's own file is written and the copy never."""
    for (dev, var), res in R.items():
        u = res["upgrade"]
        for folder in ("Backup", "Templates", "Config.bak", "Backup_2023"):
            eq({k: u[folder][k] for k in ("ok", "copy_untouched", "real_written", "aside")},
               {"ok": True, "copy_untouched": True, "real_written": True, "aside": 1}, f"{dev}/{var} {folder}")
            eq(u[folder]["file"][-1], "settings.ini")
            assert u[folder]["file"][0].startswith("Upg"), (dev, var, folder, u[folder]["file"])
        eq(u["install_copy"], {"file": "{user}/AppData/Local/UpgInstall/settings.ini", "ok": True,
                               "install_untouched": True}, f"{dev}/{var}")


@test
def updating_keeps_copies_records_and_the_players_choices():
    for (dev, var), res in R.items():
        u = res["upgrade"]
        eq(u["applied_before"], {"applied": True, "copies_kept": True, "restore_ok": True, "backup_back": True},
           f"{dev}/{var}")
        eq((u["aprendizaje"], u["manual"]), (["Backup", "settings.ini"],) * 2, f"{dev}/{var}: Learn, manual kept")


@test
def copies_nothing_tells_apart_are_never_chosen_by_order():
    for (dev, var), res in R.items():
        eq(res["ambiguity"], {"close": {"spec": None, "code": None, "written": False, "apply": False},
                              "learn": {"spec": None, "code": "ambiguous", "written": False, "apply": False}},
           f"{dev}/{var}")


@test
def an_optimize_stopped_at_any_boundary_ends_consistent():
    """Stopped after its copy, its journal, its files, or its confirmed copy: recovery puts the file back and no new
    copy is listed; an unconfirmed copy is never Restore's target, goes only when provably unused."""
    for (dev, var), res in R.items():
        lc = res["lifecycle"]
        for where, listed, same, rec in (("after_copy", False, True, False), ("after_journal", False, True, True),
                                         ("after_files", False, False, True), ("after_confirmed", True, False, True)):
            got = {k: lc[where][k] for k in ("listed", "file_same", "recovered", "file_back", "new_listed")}
            eq(got, {"listed": listed, "file_same": same, "recovered": rec, "file_back": True, "new_listed": 0},
               f"{dev}/{var} {where}")
        eq({k: lc[k] for k in ("orphans_now", "kept_with_unreadable_journal", "orphans_after", "restore_differs",
                               "restore_ok")},
           {"orphans_now": 1, "kept_with_unreadable_journal": True, "orphans_after": 0, "restore_differs": True,
            "restore_ok": True}, f"{dev}/{var}")


@test
def a_step_after_the_write_failing_undoes_it_or_says_so():
    for (dev, var), res in R.items():
        aw = res["after_write"]
        for step in ("applied", "state"):
            eq(aw[step], {"code": "write_failed", "rolled_back": True, "file_same": True, "copies_same": True,
                          "records_same": True}, f"{dev}/{var} {step}")
        eq(aw["undo_fails"], {"code": "partial", "rolled_back": False, "file_back": True, "copy_listed": True,
                              "restore_ok": True}, f"{dev}/{var}: a record that can't go back is never rolled back")
        eq(aw["restore_record"], {"applied": True, "code": "write_failed", "file_same": True, "copies_same": True,
                                  "applied_kept": True, "then_ok": True}, f"{dev}/{var}")


@test
def an_operation_is_whole_until_recorded():
    """Write, record, confirm: stopped anywhere in between, or with the undo or the recovery itself stopped, the
    next recovery puts back files and records alike, and running it again changes nothing."""
    for (dev, var), res in R.items():
        tx = res["transaction"]
        eq(tx["stop_before_done"], {"written_and_recorded": True, "rolled_back": True, "back": True,
                                    "again_nothing": True, "still": True, "copies": 0}, f"{dev}/{var}")
        eq(tx["undo_stopped"], {"half": True, "rolled_back": True, "back": True, "again_nothing": True, "copies": 0},
           f"{dev}/{var}")
        eq(tx["recovery_stopped"], {"journal_kept": True, "rolled_back": True, "back": True, "again_nothing": True},
           f"{dev}/{var}")


@test
def recovery_keeps_the_players_later_choices():
    """Codex's case: stopped before its records, recovered after the player cancelled the queued Optimize and chose
    another goal and FPS limit: files back, every later choice kept, repeatable. Optimize and Restore."""
    for (dev, var), res in R.items():
        for kind in ("optimize", "restore"):
            eq(res["later_choices"][kind], {"pending": True, "put_off": True, "choices_kept": True, "file_back": True,
                                            "journal_left": False, "again_same": True}, f"{dev}/{var} {kind}")


@test
def recovery_never_claims_more_than_it_did():
    """A file the player changed since stays theirs (the copy stays, listed); a record that can't go back means not
    rolled back."""
    for (dev, var), res in R.items():
        tx = res["transaction"]
        eq(tx["player_changed"], {"clean": False, "rolled_back": True, "first_back": True, "players_kept": True,
                                  "records_back": True, "copy_kept": True, "copy_listed": True}, f"{dev}/{var}")
        eq(tx["record_fails"], {"rolled_back": False, "clean": False}, f"{dev}/{var}")


@test
def restore_puts_back_any_file_written():
    for where, dev, var, run in every():
        eq(run["Decoy"]["decoys_after_restore"], True, where)


# ------------------------------------------------------------------ optional services

@test
def research_off_without_claude():
    for where, dev, var, run in every():
        assert not any(c["research_available"] for c in run.values()), where
    for (dev, var), res in R.items():
        r = res["research"]
        eq(r["absent"]["available"], False, f"{dev}/{var}: no Claude Code")
        eq(r["absent_run"], "no_consent", f"{dev}/{var}: the backend refuses, not only the panel")


@test
def research_needs_consent_not_the_old_marker():
    """U3, owner's decision: the hidden ia_local file is migration data; only the player's consent turns it on."""
    for (dev, var), res in R.items():
        r, w = res["research"], f"{dev}/{var}"
        for tag in ("marker_no_claude", "marker_with_claude", "claude_no_consent", "after_stale_grant"):
            eq((r[tag]["available"], r[tag]["enabled"]), (False, False), f"{w}: {tag}")
        eq(r["marker_with_claude"]["legacy_marker"], True, f"{w}: the marker is noted for the notice")
        eq((r["marker_run"], r["no_consent_run"]), ("no_consent", "no_consent"), f"{w}: refused by the backend")
        eq(r["stale_grant"], "stale_consent", f"{w}: a consent for an older dialog doesn't count")
        # The panel's card: nothing about AI without consent; with it, whether Claude Code is there now
        eq(r["claude_no_consent"]["card"], {"enabled": False, "provider": None, "file": True}, f"{w}: off")
        eq(r["granted"]["card"], {"enabled": True, "provider": True, "file": True}, f"{w}: on")


@test
def research_with_consent_sends_nothing_until_asked():
    for (dev, var), res in R.items():
        r, w = res["research"], f"{dev}/{var}"
        eq((r["grant"], r["grant_sent_nothing"]), (True, True), f"{w}: turning it on sends nothing")
        eq(r["granted"]["available"], True, w)
        eq(r["preview"], {"ok": True, "sent": 5, "removed": 0, "asked": 0,
                          "keys": ["device", "engine", "format", "name", "settings"]}, f"{w}: the preview asks nothing")
        eq(r["without_preview"], "preview_required", f"{w}: the backend wants the request the player saw")
        eq((r["granted_run"], r["request_is_preview"], r["prompt_private"]), (True, True, False),
           f"{w}: what is sent is the preview, no paths in the prompt")
        eq(r["changed_after_preview"], {"code": "changed", "asked": 0}, f"{w}: a file changed since: nothing sent")
        eq(r["runs_counted"], 1, w)


@test
def research_panel_is_told_what_is_used():
    """#79: a game whose checked bundled profile wins spends nothing; kept proposals stay named, marked and deletable
    without consent or Claude Code; a cancelled second research leaves the proposal in force."""
    for (dev, var), res in R.items():
        r, w = res["research_panel"], f"{dev}/{var}"
        eq(r["checked_card"], {"available": False, "checked": True, "enabled": True, "done": None}, w)
        eq((r["checked_preview"], r["checked_start"]), ("not_used", "not_used"), f"{w}: refused by the backend")
        eq((r["checked_calls"], r["checked_profile_same"], r["checked_slot_free"]), (0, True, True),
           f"{w}: zero provider calls, the player's profile untouched")
        eq(r["checked_stored"], {"done": True, "used": False}, f"{w}: an unused proposal is shown as such")
        eq(r["checked_discard"], True, f"{w}: and can be discarded")
        eq(r["made"], True, w)
        eq(r["second_cancelled"], {"same": True, "done": True, "used": True}, f"{w}: the proposal in force stays")
        eq(r["kept_off"], {"enabled": False, "provider": False, "proposals": 1, "done": True, "used": True,
                           "available": False, "ai_rows": True}, f"{w}: kept after turning off, marked in the table")
        eq(r["delete_off"], {"ok": True, "games": 1, "left": 0, "file": False}, f"{w}: deletable without consent")
        eq(r["after_delete"], {"done": None, "ai_rows": False}, w)


@test
def research_result_is_a_proposal():
    for (dev, var), res in R.items():
        r, w = res["research"], f"{dev}/{var}"
        eq(r["granted_result"], {"ok": True, "presets": 3, "dropped": 3}, f"{w}: answers about unsent keys dropped")
        eq(r["proposal"], {"adapter_verified": False, "research": True,
                           "provenance": {"source": "ai_research", "provider": "claude_code", "checked": False}}, w)
        eq(r["proposal_applied_nothing"], True, f"{w}: nothing written until the player applies it")


@test
def research_one_slot_and_every_race():
    """Codex review of 77264cd: the slot is taken before the first await, and a stop before the provider starts means
    it never starts, whether it comes while the file is read or while the provider answers."""
    for (dev, var), res in R.items():
        r, w = res["research"], f"{dev}/{var}"
        eq(r["double_request"], {"code": None, "ok": True, "asked": 1, "slots": 0, "saved": True,
                                 "same_game": "running", "other_game": "busy"}, f"{w}: two requests, one research")
        eq(r["revoked_while_preparing"], {"code": "revoked", "ok": False, "asked": 0, "slots": 0, "saved": False,
                                          "enabled_after": False}, f"{w}: revoked while reading: never asked")
        eq(r["regranted_while_preparing"], {"code": "revoked", "ok": False, "asked": 0, "slots": 0, "saved": False},
           f"{w}: turned off and on again: the old request stays invalid")
        eq(r["cancelled_while_preparing"], {"code": "cancelled", "ok": False, "asked": 0, "slots": 0, "saved": False,
                                            "cancel": True}, w)
        eq(r["cancelled_while_running"], {"start": True, "event": "cancelled", "slots": 0, "saved": False,
                                          "cancel": True, "slots_after_cancel": 0}, w)
        eq(r["revoked_while_running"], {"start": True, "event": "revoked", "slots": 0, "saved": False,
                                        "enabled_after": False, "running_after": 0}, w)
        eq(r["regranted_while_running"], {"start": True, "event": "revoked", "slots": 0, "saved": False},
           f"{w}: consent revoked and given again meanwhile: the answer is dropped")
        eq(r["slow_provider"], {"busy_while_stopping": "busy", "slots_after": 0, "event": "cancelled"},
           f"{w}: the slot is kept until the provider's thread ends")
        eq(r["while_running"], {"delete": "research_running", "discard": "research_running"}, w)
        for name, why, nxt in (("cancelled_at_once", "cancelled", "changed"), ("revoked_at_once", "revoked", "no_consent")):
            eq(r[name], {"start": True, "slots": 0, "asked": 0, "next_game": nxt, "event": why},
               f"{w}: {name}: stopped before its task ran, the slot is freed and nothing was asked")


@test
def research_revoked_refuses():
    for (dev, var), res in R.items():
        r, w = res["research"], f"{dev}/{var}"
        eq((r["revoked"]["available"], r["revoked_run"]), (False, "no_consent"), w)


@test
def research_proposals_on_disk():
    for (dev, var), res in R.items():
        s, w = res["research"]["store"], f"{dev}/{var}"
        eq(s["same_second"], {"copies": 2, "own_kept": True}, f"{w}: two saves in one second, no copy overwritten")
        eq((s["failed_write"], s["no_temp_left"]), ("2", True), f"{w}: a failed save leaves the previous profile")
        eq(s["discard"], {"ok": True, "restored_own": True, "now": "first", "ai_copies_left": 0, "again": "not_ai"}, w)
        eq(s["delete"], {"ok": True, "games": 3, "restored": 1, "failed": [], "counted_before": 3,
                         "files": ["1.json", "3.json", "5.20261221-090000.bak"], "one_is_own": "one"},
           f"{w}: AI files gone, the player's own back, an unreadable copy left alone")
        eq(s["delete_unwritable"], {"ok": False, "failed": [6], "kept": True}, f"{w}: failures reported")
        eq(s["concurrent_calls"], {"discard": "cleanup_running", "delete": "cleanup_running",
                                   "research": "cleanup_running", "delete_ok": True, "restored": 1, "profile": "mine"},
           f"{w}: one cleanup at a time, and no research meanwhile")
        eq(s["concurrent_cleanups"], {"second_waited": True,
                                      "delete": {"removed": True, "restored": True, "error": None},
                                      "discard": {"removed": False, "restored": False, "error": "not_ai"},
                                      "profile": "mine"},
           f"{w}: the second cleanup waits and sees the player's profile back: it never deletes it")


@test
def install_info_tells_whether_the_index_is_there():
    for (dev, var), res in R.items():
        lu = res["install_info"]["ludusavi"]
        eq(lu["present"], res["index_entries"] > 0, f"{dev}/{var}")
        eq(lu["entries"], res["index_entries"], f"{dev}/{var}")
        if var == "bare":
            eq((lu["present"], lu["copy"]), (False, None), f"{dev}/{var}: starts without the index")


@test
def core_is_the_same_in_every_research_state():
    for (dev, var), res in R.items():
        r = res["research"]
        states = {tag: (v["can_apply_graphics"], v["graphics"]) for tag, v in r.items()
                  if isinstance(v, dict) and "can_apply_graphics" in v}
        eq(len(set(states.values())), 1, f"{dev}/{var}: {states}")


# ------------------------------------------------------------------ failures while writing

FAILURES = {"game_folder_read_only": "permission", "backup_dir_read_only": "backup_failed",
            "backup_fails": "backup_failed", "write_fails": "write_failed", "full_fails": "no_space",
            "replace_fails": "write_failed", "no_space_fails": "no_space", "restore_replace_fails": "write_failed"}


@test
def a_failed_write_leaves_everything_as_it_was():
    """00B: permissions, the copy, the write, the replacement and free space failing, on Optimize and on Restore:
    a structured result, the file and the list of copies unchanged, no temporary file, no pending journal."""
    for (dev, var), res in R.items():
        part = res["partial"]
        for case, code in FAILURES.items():
            r = part[case]
            eq((r["ok"], r["code"], r["error"], r["raised"]), (False, code, True, None), f"{dev}/{var} {case}")
            assert r["file_identical"] and r["copies_same"], (dev, var, case, r)
            assert not r["journal_left"] and not r["temps_left"], (dev, var, case, r)
        eq(part["restore_target"], True, "an Optimize to restore")
        eq(part["restore_after"], {"ok": True, "identical": True}, f"{dev}/{var}: the copy survived the failed restore")


@test
def a_journal_that_cant_be_recovered_never_blocks_the_game():
    """Unreadable journal: the first Optimize reports it (code interrupted) and sets it aside, the next works, and
    Restore goes back to the player's settings."""
    for (dev, var), res in R.items():
        eq(res["partial"]["unreadable_journal"], {"first": "interrupted", "second_ok": True, "journal_left": False,
                                                  "set_aside": True, "restore_ok": True, "identical": True},
           f"{dev}/{var}")


@test
def recovery_keeps_the_players_changes_and_the_copy():
    for (dev, var), res in R.items():
        eq(res["partial"]["played_after_interrupt"], {"rolled_back": True, "clean": False, "players_file_kept": True,
                                                      "copy_kept": True, "restored": True}, f"{dev}/{var}")


@test
def pending_writes_recovered_at_plugin_start():
    for (dev, var), res in R.items():
        eq(res["partial"]["startup"], {"other_process_left": True, "game_open_left": True, "recovered": True,
                                       "identical": True, "journal_left": False}, f"{dev}/{var}")
        eq(res["partial"]["raw_error"], {"code": "partial", "copy_kept": True}, f"{dev}/{var}: unreported error")


@test
def operations_on_one_game_run_one_at_a_time():
    for (dev, var), res in R.items():
        eq(res["partial"]["concurrent"], {"ok": [True, True], "journal_left": False, "new_copies": 2,
                                          "identical": True}, f"{dev}/{var}")


@test
def an_interrupted_write_is_recovered():
    """00B: stopped after replacing the game's file: the journal stays; recovery puts the file back and removes the
    operation's own copy, so Restore never targets it."""
    for (dev, var), res in R.items():
        r = res["partial"]["interrupted"]
        eq((r["raised"], r["journal_left"]), ("Interrupted", True), f"{dev}/{var}")
        assert r["recovered"] and r["after_recovery_identical"] and not r["journal_after_recovery"], (dev, var, r)
        eq(r["copies_after_recovery_same"], True, f"{dev}/{var}")


# ------------------------------------------------------------------ bundled adapters (dist and history)

@test
def editions_characterised():
    """Diablo IV: the Steam edition's adapter isn't verified (no write), the Battle.net shortcut's is. U4: a
    shortcut gets it by its program and settings file, whatever its id; one without the program doesn't. Forza with no settings file offers its rows but can't write yet."""
    for (dev, var), res in R.items():
        if var == "bare":
            continue
        e = res["editions"]
        eq((e["2344520"]["can_apply"], e["2344520"]["apply_ok"], e["2344520"]["rows"]), (False, False, 28), "steam")
        eq((e["2446852746"]["can_apply"], e["2446852746"]["apply_ok"]), (True, True), "battle.net")
        eq(e["3100000098"]["profile"], None, "a shortcut without the game's program")
        eq((e["3100000097"]["profile"], e["3100000097"]["apply_ok"]), ("Diablo IV (Battle.net)", True), "another id")
        eq((e["2483190"]["rows"], e["2483190"]["apply_ok"]), (22, False), "forza without file")


@test
def can_apply_means_the_file_exists():
    """U1: a game whose settings file isn't there never says it can apply graphics (Forza with no file)."""
    for (dev, var), res in R.items():
        if var != "bare":
            f = res["editions"]["2483190"]
            assert not f["can_apply"] or f["apply_ok"], (dev, var, f)


# ------------------------------------------------------------------ U1: capabilities and state (docs/CAPABILITIES.md)

@test
def a_new_game_is_neither_optimized_nor_offered_what_cant_run():
    """No profile, no history, no Panel de Control: a game whose settings file isn't written yet is "not optimized"
    with graphics pending; Optimize offers only parts that can run now."""
    for (dev, var), res in R.items():
        c = res["capabilities"]
        eq((c["empty"]["code"], c["empty"]["graphics"]), ("not_optimized", "pending"), f"{dev}/{var}")
        assert "graphics" not in c["empty"]["optimize"], (dev, var)
        eq(c["shortcut"]["fps_limit"], "unavailable", f"{dev}/{var}: no FPS limit for a shortcut")
        assert "fps_limit" not in c["shortcut"]["optimize"], (dev, var)


@test
def external_power_and_a_quick_change_of_game():
    """Panel de Control owning one game's power limit is shown as someone else's and never offered; the next game's
    observation doesn't leak into it, and back on the first one it still says so."""
    for (dev, var), res in R.items():
        q = res["capabilities"]["quick"]
        eq((q["a"]["power"], q["b"]["power"], q["a_again"]["power"]), ("external", "ready", "external"), f"{dev}/{var}")
        assert "power" not in q["a"]["optimize"] and "power" in q["b"]["optimize"], (dev, var)
        assert q["external_line"], (dev, var)
        assert res["capabilities"]["stale_dropped"], (dev, var, "an observation of a Panel that's gone is dropped")


@test
def an_incomplete_application_is_the_same_everywhere_until_applied():
    for (dev, var), res in R.items():
        eq(res["capabilities"]["incomplete"], {"panel": "incomplete", "list": "incomplete", "status": "incomplete",
                                               "after_ok": "not_optimized"}, f"{dev}/{var}")


def _same_everywhere(step: dict, code: str, tag: str):
    """Panel, library label, game list and (with the game open) the launch notice: one state."""
    seen = {k: step[k] for k in ("panel", "library", "list", "notice") if k in step}
    eq(seen, {k: code for k in seen}, tag)


@test
def a_change_waiting_is_never_applied_end_to_end():
    """Codex review of #72, 1: Optimize with the game closed, it opens, Steam confirms; Optimize with the game open,
    it closes. What waits for the launch, the close or Steam is never applied, matching or verified."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"], f"{dev}/{var}"
        assert q["gfx_closed"] and q["queued_ok"], tag
        _same_everywhere(q["closed"], "apply_pending", tag + " closed")
        eq((q["closed"]["waiting"], q["closed"]["applied"]), ([["open", ["fps_limit"]]], ["graphics"]), tag)
        eq((q["closed"]["fps"]["matches"], q["closed"]["fps"]["applied"]), (False, False), tag)
        _same_everywhere(q["opened"], "apply_pending", tag + " opened, not confirmed")
        eq(q["opened"]["waiting"], [["confirm", ["fps_limit"]]], tag)
        _same_everywhere(q["confirmed"], "applied", tag + " confirmed")
        eq(q["confirmed"]["applied"], ["graphics", "fps_limit"], tag)
        _same_everywhere(q["open_apply"], "apply_pending", tag + " applied with the game open")
        eq(q["open_apply"]["waiting"], [["close", ["graphics"]], ["confirm", ["fps_limit"]]], tag)
        eq(q["open_apply"]["applied"], [], tag + ": nothing written yet")
        _same_everywhere(q["closed_after"], "apply_pending", tag + " closed before Steam confirmed")
        eq((q["closed_after"]["waiting"], q["closed_after"]["applied"]), ([["open", ["fps_limit"]]], ["graphics"]), tag)
        _same_everywhere(q["all_written"], "applied", tag + " all written")


@test
def an_old_comparison_is_never_reused():
    """Codex review of #72, 2: the player moves Steam's FPS slider; the FPS target, then the goal, change."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"], f"{dev}/{var}"
        f = q["player_fps"]["fps"]
        assert f["current"] != f["recommended"] and f["matches"] is False and not f["applied"], (tag, f)
        _same_everywhere(q["player_fps"], "not_optimized", tag)
        eq(q["player_fps"]["optimize"], ["fps_limit"], tag)
        f = q["player_back"]["fps"]
        eq((f["matches"], f["applied"]), (True, False), tag + ": the player's value matches but isn't SweetSpot's")
        f = q["new_target"]["fps"]
        assert f["recommended"] != f["current"] and f["matches"] is False, (tag, f)
        _same_everywhere(q["new_goal"], "not_optimized", tag)
        assert "graphics" in q["new_goal"]["optimize"], tag
        eq({k: q["back"][k] for k in ("code", "waiting", "applied")},
           {k: q["open_apply"][k] for k in ("code", "waiting", "applied")}, tag + ": another game in between")


@test
def panel_power_values_only_for_their_setup():
    """Codex review of #72, 2 and 4: Panel de Control's limit as values stamped with the goal; silence is unknown."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"], f"{dev}/{var}"
        eq(q["panel_silent"], "unknown", tag + ": Panel de Control on, no answer")
        eq(q["panel_match"], {"recommended": 12, "current": 12, "matches": True, "applied": True}, tag)
        eq((q["panel_after_goal"]["current"], q["panel_after_goal"]["matches"]), (12, q["panel_after_goal"]["recommended"] == 12), tag + ": the same limit, against the new goal's watts")
        eq(q["panel_pending"], {"recommended": 12, "matches": False, "applied": False}, tag + ": 10 W saved, 12 W wanted")


@test
def the_same_context_gives_the_same_state_everywhere():
    """Codex review of #72, 3 and 6: a game measured only, and a failure while queueing graphics."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"], f"{dev}/{var}"
        _same_everywhere(q["measure_only"], "measure_only", tag)
        eq(q["queue_bad"], False, tag)
        _same_everywhere(q["queue_failed"], "incomplete", tag)
        eq(q["queue_cleared"], "applied", tag)


@test
def saved_is_not_written_and_old_data_never_breaks_the_state():
    """Second independent review of the #72 fixes: native limits saved with the game closed, a legacy FPS limit,
    unreadable session rows, what makes the panel look again, and "Check again"."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"]["review2"], f"{dev}/{var}"
        eq((q["helper_saved"].get("wait"), q["helper_saved"]["applied"]), ("open", False), tag + ": helper, saved")
        eq((q["helper_written"].get("matches"), q["helper_written"]["applied"]), (True, True), tag + ": helper, written")
        eq((q["som_saved"].get("wait"), q["som_saved"]["applied"]), ("open", False), tag + ": not in Steam yet")
        eq((q["fps_legacy_new"], q["fps_legacy_handed"]), ("open", None), tag)
        eq(q["bad_rows"], 0, tag)
        assert q["epoch_fps_only"] and q["epoch_power"], (tag, "only a power write makes the panel's view old")
        assert q["reused"] and q["fresh_looks_again"], tag


@test
def only_steams_answer_to_this_request_confirms_it():
    """Codex review of a0f36ee: accepted isn't applied; a refusal stays until Steam confirms a retry of the same value;
    an older answer, or another value, confirms nothing."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"]["review3"], f"{dev}/{var}"
        assert q["numbered"] and q["new_number"], tag
        eq(q["refused"], ["incomplete", "confirm"], tag + ": refused, still requested")
        eq(q["retry_waiting"], "incomplete", tag + ": a retry waiting doesn't clear the failure")
        eq(q["old_answer"], ["incomplete", "confirm", False], tag + ": the first request's late answer")
        eq(q["other_value"], "confirm", tag)
        eq(q["confirmed"], [True, True, True], tag)


@test
def a_late_or_repeated_answer_from_steam_changes_nothing():
    """Codex review of e085e08: request 50, request 40, Steam confirms 40, then the first request's answer (or its
    failure) arrives late: 40 stays and nothing is marked incomplete. A repeated answer changes nothing either, even
    after the player moved the slider; an unnumbered answer (older frontend) still works by value."""
    for (dev, var), res in R.items():
        q, tag = res["sequences"]["review4"], f"{dev}/{var}"
        for case in ("late_answer", "late_failure"):
            eq(q[case], {"unchanged": True, "fps": 40, "incomplete": False, "first_before_second": True}, f"{tag} {case}")
        assert q["duplicate_unchanged"], tag
        assert q["player_kept"], tag
        assert q["unnumbered_ok"], tag


@test
def measure_works_without_watts_and_without_a_profile():
    """Codex review of #73, 1 and 2: get_sessions with FPS-only sessions (alone, and mixed with measured ones in
    both orders) never multiplies a missing watt; sessions count at the priority and FPS target they were played at,
    whatever graphics preset was applied (no profile, nothing editable, a shortcut); a priority changed mid-game is
    attributed to neither."""
    for (dev, var), res in R.items():
        q, tag = res["u2_review"], f"{dev}/{var}"
        eq(q["no_watts"]["only_fps"], {"preset_w": None, "group_w": None, "group_n": 2, "group_fps": 40.0}, tag)
        for order in ("fps_then_watts", "watts_then_fps"):
            eq(q["no_watts"][order], {"preset_w": 12.0, "group_w": 12.0, "group_n": 2, "group_fps": 40.0},
               f"{tag} {order}: watts over the session that measured them only")
        for name in ("no_profile", "not_editable", "shortcut"):
            eq(q["measure"][name], {"goal": ["bateria", "bateria"], "n": 2, "w": 11.0, "fps": True}, f"{tag} {name}")
        eq(q["measure"]["changed_goal"], {"goal": None, "n": [0, 0]}, tag)


@test
def graphics_evidence_never_authorises_a_power_change():
    """Codex review of #73, 3: the recommendation persisted after two sessions that reached the target with the GPU
    at 60 %. Only energy evidence changes the watts; one APU/GPU reading, a limit moved mid-game, pending, unknown or
    under an external Auto-TDP change nothing about power, while graphics learning keeps its own votes."""
    for (dev, var), res in R.items():
        q, tag = res["u2_review"]["votes"], f"{dev}/{var}"
        v = q["valid"]
        assert v["power_ev"] and v["watts"] is not None and v["watts"] < 15 and v["new"] == ["watts"], (tag, v)
        for name in ("one_reading", "changed", "pending", "unknown", "auto_tdp"):
            x = q[name]
            eq((x["power_ev"], x["watts"], x["new"]), (False, None, None), f"{tag} {name}")
            assert x["graphics_ev"] and x["learned"], (tag, name, x)
        eq(q["one_reading"]["kinds"], [], tag + ": one GPU reading isn't a GPU reading: no vote")
        eq(q["changed"]["kinds"], [], tag + ": played at two power limits, its FPS say nothing of either (block 01)")
        for name in ("pending", "unknown", "auto_tdp"):
            eq(q[name]["kinds"], ["spare", "spare"], f"{tag} {name}: graphics votes kept")
        eq(q["misaligned"], {"watts": None, "kinds": ["spare", "spare"], "power": [False, True]},
           tag + ": the two sessions decide counts, each with its own evidence; the one that can't say isn't one")


@test
def changes_while_playing_are_kept_even_if_undone():
    """Codex review of #73 (3f56b3e): the player's FPS limit from Steam 40 → 30 → 40, and the charger plugged in and
    out (both ways), are noted as they happen. Such a session stays an observation (FPS limit) or keeps only what is
    still valid (plug: FPS, Measure and graphics, no energy comparison nor power votes). A repeated notice with no
    change, and a session plugged in all along, stay evidence in their own context."""
    for (dev, var), res in R.items():
        q, tag = res["context_changes"], f"{dev}/{var}"
        for name in ("stable", "fps_limit_repeated", "always_plugged", "priority_looked_at",
                     "battery_unknown_at_start"):
            x = q[name]
            eq((x["varied"], x["mixed"], x["power"], x["graphics"], x["measure_n"], x["pairs"]),
               ([], False, [True, None, "high"], True, 2, 1), f"{tag} {name}")
            assert x["watts"] is not None and x["watts"] < 15, (tag, name, x)
        for name, varied in (("fps_limit_back", ["fps_limit"]), ("player_while_pending", ["fps_limit"]),
                             ("profile_off_on", ["fps_limit", "watts"])):
            x = q[name]
            eq((x["varied"], x["mixed"], x["power"][:2], x["graphics"], x["measure_n"], x["pairs"], x["watts"]),
               (varied, True, [False, "mixed"], False, 0, 0, None), f"{tag} {name}: two FPS limits, observation only")
        x = q["player_watts_back"]
        eq((x["varied"], x["power"][:2], x["graphics"], x["measure_n"], x["watts"], x["kinds"]),
           (["steam_watts"], [False, "changed:power"], True, 2, None, []), tag + ": two power limits, no vote (block 01)")
        for name in ("plugged_in_then_out", "unplugged_then_back"):
            x = q[name]
            eq((x["varied"], x["mixed"], x["power"][:2], x["graphics"], x["fps"], x["measure_n"], x["pairs"],
                x["watts"], x["kinds"]),
               (["plugged"], False, [False, "changed:plugged"], True, True, 2, 0, None, []),
               f"{tag} {name}: Measure kept; no energy, and nobody's lesson (block 03: the charger's sides learn apart)")


@test
def panel_power_only_while_its_observation_holds():
    """Codex review of #73, 4: U1's validity contract for Panel de Control's limit and Auto-TDP."""
    for (dev, var), res in R.items():
        q, tag = res["u2_review"]["panel"], f"{dev}/{var}"
        eq(q["valid"], {"source": "panel", "limit": 12, "auto": False, "pending": False}, tag)
        eq(q["goal_changed"]["limit"], 12, tag + ": the limit seen is the game's, whatever the priority")
        eq(q["goal_back"], 12, tag + ": the same setup and epoch again")
        eq(q["power_written"]["limit"], None, tag + ": a power write makes it old")
        eq(q["auto_unknown"], "auto_unknown", tag)
        eq(q["close_order"], {"same": True, "limit": 12, "after": None},
           tag + ": the close takes the context first, then the observation goes old")


@test
def measure_reads_each_view_with_its_own_evidence():
    """Block U2.1: what the Measure tab reads through get_sessions and energy_evidence. A clean install has nothing;
    a game whose graphics are read counts sessions with FPS, with watts and comparable apart, reached apart from a
    valid measurement, the history-only session outside every average, and one comparison at two limits linked to
    its own two sessions; another target has none; older sessions count at their priority's automatic target and say
    why they can't be compared; a game without a profile and a shortcut without watts keep FPS; a session too short
    isn't kept. Every answer names the game, priority and target it belongs to."""
    for (dev, var), res in R.items():
        q, tag = res["measure_view"], f"{dev}/{var}"
        for name in ("clean", "readable", "other_target", "legacy", "no_profile", "shortcut"):
            assert q[name]["linked"] and q[name]["unique"], (tag, name)
            ech = q[name]["echo"]
            eq(ech[:3], ech[3:], f"{tag} {name}: both answers for the same view")
        eq((q["clean"]["group"]["n"], q["clean"]["rows"], q["clean"]["observed"]), (0, [], []), tag)
        r = q["readable"]
        eq(r["group"], {"n": 3, "n_w": 3, "n_cmp": 2, "reached": 0, "reach_pct": 98, "n_hist": 1, "fps": 59.3,
                        "w": 14.6}, tag)
        eq((r["states"], r["perf"][:3]), ({"unknown": 0, "below": 0, "unstable": 0, "reached": 3, "met": 0},
                                          ["reached"] * 3), tag + ": from before block 01: at the target, smoothness unknown")
        eq(r["observed"], [["2026-12-21 17:05", "2026-12-21 19:40", [15, 13], [15.1, 13.9], [52, 51], -1.2, -8,
                            "high"]], tag)
        eq([x[6] for x in r["rows"]], [None, None, "changed:plugged", "mixed"], tag)
        eq([x[5] for x in r["rows"]], [True, True, True, False], tag + ": valid measurement")
        eq([x[3] for x in r["rows"]], [None] * 4, tag + ": never said to have been reached")
        eq((q["other_target"]["group"]["n"], q["other_target"]["observed"]), (0, []), tag)
        lg = q["legacy"]
        eq((lg["group"]["n"], lg["group"]["reached"], [x[3] for x in lg["rows"]], [x[4] for x in lg["rows"]]),
           (3, 0, [None, False, None], [True, True, True]), tag + ": older sessions: a miss is a miss")
        eq([(x[5], x[6]) for x in lg["rows"]], [(True, "changed:unknown")] * 3,
           tag + ": an older session counts for FPS and says its context (and reading counts) weren't saved")
        eq(q["no_profile"]["observed"], [], tag)
        sc = q["shortcut"]
        eq((sc["group"]["n"], sc["group"]["n_w"], sc["group"]["w"], sc["observed"]), (2, 0, None, []), tag)
        assert not q["short_kept"], tag
        eq([x[0] for x in q["switch"]], [1999982, 3100000099], tag)


@test
def the_update_notice_never_mixes_targets_or_contexts():
    """Codex review of #75, 1, through get_sessions: a game without a profile played at Quality 60 (60 FPS, 15 W)
    before an update and at Battery 40 (40 FPS, no watts) after it gives no regression in any view: the target was
    reached, and the sessions belong to different priorities. At the same target the drop is reported, without W
    when one side has none; with the same power limit, with W; at different limits, nothing."""
    for (dev, var), res in R.items():
        q, tag = res["measure_view"]["regress"], f"{dev}/{var}"
        c = q["codex"]
        eq((c["bateria|40"], c["calidad|60"], c["none"]),
           ({"regress": None, "reached": 1}, {"regress": None, "reached": 1}, {"regress": None, "reached": None}), tag)
        r = q["same_target_no_watts"]["bateria|40"]["regress"]
        eq({k: r[k] for k in ("goal", "target", "preset", "fps_before", "fps_after", "w_before", "w_after")},
           {"goal": "bateria", "target": 40, "preset": "bateria", "fps_before": 40.0, "fps_after": 33.0,
            "w_before": None, "w_after": None}, tag + ": one side without watts: no W")
        eq(q["same_target_no_watts"]["calidad|60"]["regress"], None, tag + ": never shown in another view")
        r = q["compatible"]["bateria|40"]["regress"]
        eq((r["fps_before"], r["fps_after"], r["w_before"], r["w_after"]), (40.0, 33.0, 12.0, 12.5), tag)
        eq(q["compatible"]["none"]["regress"]["goal"], "bateria", tag + ": the old call says which view it is for")
        eq(q["other_limits"]["bateria|40"]["regress"], None, tag + ": other power limits: it abstains")
        z = res["measure_view"]["regress_ctx"]
        for name in ("control", "control_no_watts"):
            r = z[name]["view"]
            eq((r and (r["goal"], r["target"], r["fps_before"], r["fps_after"], r["build"])),
               ("calidad", 60, 60.0, 30.0, "2"), f"{tag} {name}: the same conditions warn (watts not needed)")
            eq(z[name]["none"], r, f"{tag} {name}: the old call gives the same, naming its view")
        eq((z["control"]["view"]["w_before"], z["control_no_watts"]["view"]["w_before"]), (12.0, None), tag)
        for name in ("fps_limit_30", "other_graphics", "plugged", "watts_varied", "watts_varied_back",
                     "power_pending", "auto_tdp", "auto_unknown", "fps_limit_pending", "mixed_limits",
                     "later_build_other_view"):
            eq((z[name]["view"], z[name]["none"]), (None, None), f"{tag} {name}: abstains")


@test
def only_whole_sessions_at_this_target_count():
    """Codex review of #72, 5: mixed sessions, another FPS target, another goal or no target don't count."""
    for (dev, var), res in R.items():
        eq(res["sequences"]["sessions"], 1, f"{dev}/{var}")


@test
def measuring_is_known_per_metric():
    """Before any session nothing is claimed; a session with FPS but without APU watts measures FPS."""
    for (dev, var), res in R.items():
        ms = res["capabilities"]["measure"]
        eq(ms, {"before": ["unknown"], "fps": "ready", "apu_w": "unavailable", "temp": "unavailable"}, f"{dev}/{var}")


# ------------------------------------------------------------------ sessions and learning

@test
def learning_between_sessions_on_an_unknown_game():
    for (dev, var), res in R.items():
        s = res["sessions"]
        assert s["apply_ok"] and s["restore_ok"], (dev, var, s)
        eq(s["context"]["opt"], "equilibrado", f"{dev}/{var} learning context")
        eq(s["recorded"], [True, True], f"{dev}/{var}")
        eq(s["learned_from"], [True, True], f"{dev}/{var}")
        eq(s["power_context"]["limit"], 15, f"{dev}/{var}: a readable power limit reaches learning")


@test
def missed_target_never_saves_power_end_to_end():
    for (dev, var), res in R.items():
        w = res["sessions"]["power_after_two"]["watts"]
        assert w is None or w >= 15, (dev, var, res["sessions"]["power_after_two"])


@test
def a_mixed_session_is_recorded_but_not_learned():
    for (dev, var), res in R.items():
        s = res["sessions"]
        eq((s["mixed_recorded"], s["mixed_learned"]), (True, False), f"{dev}/{var}")


@test
def fps_recorded_without_watts():
    for (dev, var), res in R.items():
        assert res["sessions"]["no_watts_recorded"], (dev, var)


@test
def energy_evidence_without_editable_graphics():
    """Plan U2's output: with graphics SweetSpot can't read, two controlled trials (the player names the scene and
    says nothing changes) give a traceable energy comparison, at lower confidence; without a trial, with the power
    limit changed mid-session or too few power readings, nothing is compared; FPS-only sessions stay in the history;
    nothing is learned or proposed from any of it (observation until blocks 01-03)."""
    for (dev, var), res in R.items():
        q, tag = res["evidence"], f"{dev}/{var}"
        eq(q["plain"], {"fps": True, "power": "graphics_unknown", "graphics": "graphics_unconfirmed"}, tag)
        eq(q["trials"], [{"fps": True, "power": True, "confidence": "low"}] * 2, tag)
        assert q["changed"].startswith("changed:") and "power" in q["changed"], (tag, q["changed"])
        eq(q["coverage"], "coverage", tag)
        eq(q["fps_only"], {"recorded": True, "fps": True, "power": "no_watts"}, tag)
        c = q["comparison"]
        assert c and c["comparable"] and c["confidence"] == "low", (tag, c)
        eq((c["limit"], c["delta_w"]), ([15, 15], -0.5), tag)
        assert c["trace"]["a"] and c["trace"]["b"] and c["trace"]["context"]["graphics"][0] == "trial", (tag, c)
        eq(q["comparable_n"], 1, tag + ": only the two trials compare")
        eq(q["learned"], {}, tag + ": nothing learned, nothing proposed")
        eq(q["pending"], {"source": "steam", "limit": None, "pending": True}, tag + ": a pending limit isn't effective")
        assert q["plugged_no_bat"], tag
        eq(q["legacy_ctx"], {"shortcut": {"source": "saved", "opt": "bateria"},
                             "unverified": {"source": "unverified", "opt": "bateria"},
                             "pending": {"source": "pending", "opt": None}}, tag + ": graphics learning where it was")


# ------------------------------------------------------------------ the plan's performance cases (learn.py, pure)

CTX = dict(limit=15, min_w=8, max_w=30, step_w=1, rows=[{"key": "shadows", "category": "shadows"}])


def kinds(fps, gpu, n, low=None):
    perf = performance.judge([[fps, fps if low is None else low, 8, 240 + 30 * i, "gamescope", 0] for i in range(10)], 60)
    return [learn.classify({"fps": fps, "gpu": gpu, "w": 10, "perf": perf}, 60, 15, 30)] * n


@test
def missed_target_never_saves_power():
    d = learn.decide(kinds(55, 60, 2), {**CTX, "priority": "bateria"})
    assert not (d and d["kind"] == "power" and d["watts"] < 15), d


@test
def missed_target_never_settles():
    d = learn.decide(kinds(55, 95, 3), {**CTX, "priority": "equilibrado"})
    assert not (d and d["kind"] == "settled"), d


@test
def one_session_decides_nothing():
    eq(learn.decide(kinds(53, 80, 1), {**CTX, "priority": "equilibrado"}), None, "53 FPS, GPU 80 %, one session")


@test
def gpu_under_85_is_not_proof_of_cpu():
    d = learn.decide(kinds(53, 80, 2), {**CTX, "priority": "equilibrado"})
    eq(d, {"kind": "cause_pending"}, "said as it is: not known")


@test
def unstable_lows_never_spend_margin():
    d = learn.decide(kinds(60, 60, 2, low=28), {**CTX, "priority": "equilibrado"})
    assert not (d and (d["kind"] == "gfx" and d["steps"] > 0 or d["kind"] == "power" and d["watts"] < 15)), d


@test
def reaching_the_target_is_a_pass():
    eq(learn.check_step(58, [60, 60], 60), "pass", "58 -> 60")
    eq(learn.check_step(58, [60, 58.7], 60), "fail", "both must be there")
    eq(learn.check_step(59, [60, 60], 60), "fail", "it already was: only the gain says it helped")


@test
def stable_sessions_settle_after_three():
    """59.9 FPS with 53.3 lows (docs/PLAN.md, Forza at 17 W): the recommendation stops changing after three; that it
    meets the goal is said after two (performance.goal)."""
    k = kinds(59.9, 80, 3, low=53.3)
    eq(learn.decide(k[:2], {**CTX, "priority": "bateria"}), None, "two")
    eq(learn.decide(k, {**CTX, "priority": "bateria"}), {"kind": "settled"}, "three")


@test
def what_waits_is_written_only_if_it_is_still_what_was_accepted():
    """Block 02: graphics queued for the close (also after a restart), and limits waiting for the launch, belong to a
    priority, an FPS target and a proposal. Going back to them before they're written, they stand."""
    for (dev, var), res in R.items():
        q, tag = res["block02"], f"{dev}/{var}"
        for name in ("queue_same", "queue_goal_back"):
            eq(q[name], {"took": True, "written": True, "left": None, "notices": ["gfx_applied"], "op": {}}, f"{tag} {name}")
        eq(q["queue_goal"], {"took": True, "written": False, "left": None, "notices": [], "op": {}}, tag + ": another priority")
        eq(q["queue_override"], {"took": True, "written": False, "left": None, "notices": ["gfx_failed"], "op": {}},
           tag + ": other values than the ones accepted: said, and nothing left broken")
        eq((q["queue_restart"]["written"], q["queue_restart"]["left"]), (False, None), tag + ": also when the plugin starts again")
        eq(q["open"], {"ok": False, "code": "running", "op": {}}, tag)
        eq(q["proposals"], ["bateria", "calidad", "equilibrado", "rendimiento"], tag)
        eq(q["seen_changed"], {"ok": False, "code": "proposal_changed", "written": False}, tag)
        eq(q["panel_wait"], [True, False, True, False], tag + ": Power Control's: same, another priority, back, another target")
        for name in ("steam_same", "steam_goal_back"):
            eq((q[name]["sent"], q[name]["saved"], q[name]["cap"]), (["fps", "watts"], 10, 30 if dev == "steam_deck_lcd" else 40), f"{tag} {name}")
        eq(q["steam_goal"], {"sent": [], "waits": [], "saved": None, "cap": None}, tag + ": the game keeps what it had: nothing")
        eq(q["twice"], [17, {}, 60, {}], tag + ": what never took effect isn't what there was")
        eq((q["state_native"], q["state_native_waits"]), ({"held": 17, "waiting": False}, {"held": None, "waiting": True}), tag)
        eq(q["steam_restore"], {"off": True, "watts": None, "fps": None}, tag + ": a Restore is never out of date")


@test
def graphics_belong_to_the_very_request_until_they_are_written():
    no, ok = [False, [], None, {}, False], [True, ["gfx_applied"], None, {}, False]
    for (dev, var), res in R.items():
        w, tag = res["block02"]["while_waiting"], f"{dev}/{var} "
        eq(w["queue_target"], {"written": False, "left": None, "notices": [], "op": {}}, tag + "another FPS target before the close")
        for k, want in (("goal", no), ("target", no), ("cancelled", no), ("back", ok), ("values", [False, ["gfx_failed"], None, {}, False]),
                        ("again", [True, ["gfx_applied"], None, {}, True]), ("other", ok),
                        ("again_failed", [True, ["gfx_failed", "gfx_applied"], None, {}, True])):
            eq(w[k], want, tag + k)
        eq((w["direct_goal"], w["direct_target"]), ([False, False, "moved_on", {}],) * 2, tag + "direct")
        eq((w["direct_back"], w["direct_values"]), ([True, True, None, {}], [False, False, "proposal_changed", {}]), tag + "direct")
        # the same while the copy is made, in its thread: refused, and that copy isn't left behind
        for k, want in (("goal", []), ("target", []), ("cancel", []), ("values", ["gfx_failed"]), ("direct_goal", False), ("direct_target", False)):
            eq(w["copy_" + k], [False, want, False], tag + "copy_" + k)
        for k in ("other", "back"):
            eq(w["copy_" + k], [True, ["gfx_applied"], True], tag + "copy_" + k)
        eq(w["order"], ["written", "choice", "calidad", "bateria"], tag + "a choice made during the write comes after it")
        eq(res["block02"]["tried"], [["open", False], ["open", False], [False, True], ["open", False], [None, True]],
           tag + "not confirmed: with the game open it's offered again, closed it waits")
        eq(w["restart_target"], [False, None], tag + "restart")
        eq(w["queueing"], ["changed", "calidad", None], tag + "the priority chosen while it's queued stays")
        eq(res["block02"]["queue_end"], [True, False, True, True, None], tag + "the end of one isn't the end of another")
        eq(res["block02"]["pending_done"], [True, True, False, True, False, True, None], tag + "Power Control's")


@test
def a_verification_is_tied_to_all_it_was_measured_with():
    for (dev, var), res in R.items():
        b, tag = res["block03"], f"{dev}/{var} "
        eq((b["one"], b["two"]), (None, "meets"), tag)
        eq(len(b["each"]), 12, tag)
        for k, v in b["each"].items():
            eq(v, [None, "meets"], tag + k + ": breaks it, and going back finds it")
        eq(b["plugged"], [None, None, "meets"], tag + "the charger: each its own")
        eq(b["docked"], [["screen"], "unknown", True, "changed:where", "meets"], tag + "docked half way: of neither screen, and no proof against")
        eq(b["pushed_out"], "meets", tag + "thirty sessions at another priority don't take the proof with them")
        eq(b["private"], [], tag)
        eq(b["free"], ["meets", None, "meets", "meets", None, "meets", None, "meets"],
           tag + "with no limit of its own: the watts it was last played with that way, never those of a limit; and where nothing sets one")
        eq(b["first_version"], [11, None], tag + "a version not known before isn't an update")


@test
def one_proposal_shown_written_and_compared():
    """Plan block 04. [value, Auto-TDP's target, source, blocked, whether it matches what's there, offered by Optimize]"""
    for (dev, var), res in R.items():
        b, tag = res["block04"], f"{dev}/{var} "
        w, tg, q, u, s = b["base"], 40 if dev == "rog_ally_x" else 30, b["panel"], b["auto"], b["steam"]
        new, done = [w, None, "profile", None, False, True], [w, None, "profile", None, True, False]
        eq((q["first"], q["wrote"], q["after"]), (new, True, done), tag + "with Power Control: shown, written, in place")
        eq((q["suggests"], q["suggestion"]), (done, [{"code": "suggestion", "watts": w - 3}]), tag + "its suggestion only informs")
        eq((q["learned"], q["learned_wrote"]), ([w + 2, None, "local", None, False, True], [True, [w + 2, None, "local", None, True, False]]), tag + "SweetSpot's own limit is changed")
        eq(q["theirs"], [[w + 7, None, "player", "player_limit", None, False], False, w + 7,
                         [{"code": "external", "part": "power", "reason": "has_limit", "now": w + 7, "fps": None, "would": w + 2}]], tag + "the player's isn't, and it's said")
        eq((q["theirs_asked"], q["off_again"]), (False, [w + 2, None, "local", None, False, True]), tag + "nor by an order from before; once off, it's offered again")
        eq(q["clamped"], [True, [30 if dev == "rog_ally_x" else 15, None, "estimate", None, False, True]], tag + "taken in part: SweetSpot's all the same")
        eq(q["from_before"][3:], ["player_limit", None, False], tag + "one from before it was noted is the player's")
        auto = [w, tg, "profile", None, True, False]
        eq((u["first"], u["wrote"], u["after"], u["moved"]), ([w, tg, "profile", None, False, True], True, auto, auto), tag + "everybody's Auto-TDP: one of the game's own, at its target")
        eq(([u["theirs"][0][1], *u["theirs"][0][3:]], u["theirs"][1], u["over"]), ([tg + 20, "player_limit", None, False], False, [True, False]), tag + "the player's Auto-TDP moves only if they ask, and while it's that one")
        eq((b["waits"], b["unseen"]), ([True, False, True], [w, None, "profile", None, None, False]), tag + "a limit of theirs since; never looked at")
        eq((s["first"], s["ours"], s["switched_off"]), (new, done, new), tag + "without Power Control")
        eq(([s["theirs"][0][0], *s["theirs"][0][2:]], s["theirs"][1:]), ([w + 6, "player", "player_limit", None, False], [False, ["player_owns"]]), tag + "Steam's slider moved by the player")
        eq(b["graphics"], [{"bateria": [True, True], "calidad": [True, True]}, True, True, True, True], tag + "the graphics shown are the ones written and compared")
        eq(b["ids"], [3, True], tag)


@test
def the_players_limit_and_what_waits_are_told_apart_right_before_writing():
    """[the order to write, why not, what's left waiting]"""
    for (dev, var), res in R.items():
        n, s, w, tag = res["block04"]["now"], res["block04"]["steam"], res["block04"]["base"], f"{dev}/{var} "
        eq((n["none"], n["stands"], n["theirs"]), ([None, None, None], [w, None, w], [None, "theirs", None]), tag + "only the player's own limit ends it")
        eq((n["shared"], n["older"], n["obsolete"]), ([15, None, 15],) * 2 + ([None, None, 15],), tag + "two priorities that share it; noted by an older version; no longer right: not written, nor forgotten here")
        eq((n["read"], n["unread"], n["read_again"], n["plugged"]),
           ([[10, None, 10], True], [[None, "unknown", 10], "unknown"], [[10, None, 10], True], [[None, None, 10], False]), tag + "one failed reading ends nothing")
        s_ = "sweetspot"
        eq(n["left"], [s_, None, None, None, None, None, None, s_], tag + "the same kind at the same watts; an Auto-TDP with no target known, or only an intention, isn't")
        eq(n["left_auto"], [s_, s_, None, None, None, None, None, None, None], tag + "an Auto-TDP by its target, if it's a number")
        eq((n["old_intent"], n["more"]), ("theirs", []), tag + "a write from long ago explains nothing; and more watts are no saving")
        eq(n["closed"][2:4], ["player", "player_limit"], tag + "nobody has looked since it was closed: still theirs")
        for k in ("never", "only_fps"):
            eq(s[k], [["player", "player_limit"], False, None], tag + k + ": Steam's slider moved by the player, and then taken off")
            eq(s[k + "_said"], [["in_profile", w]], tag + "said for what it is: in the game's own profile, in force or not")
        eq(s["everybodys"], [["profile", None], True, None], tag + "moved for every game, it isn't this one's")
        f, v22 = res["block04"]["launch"], 22 if dev == "rog_ally_x" else 14  # (a Deck takes no more than 15)
        eq((f["before"], f["refused"], f["written"]), ([v22, None, v22],) * 3, tag + "SweetSpot's own there, another order waits: it's that one till it's over, refused in between or not")
        eq((f["list"], f["done"], f["list_after"], f["other_look"]), (None, True, None, None), tag + "and nobody calls it the player's meanwhile")
        eq(f["seen"], [v22, None, "estimate", None, True, False], tag)
        eq((s["old_order"], s["profile_off"]), ([False, None], [None, None]), tag + "Steam's")
        eq(f["over_goal"], [17, None], tag + "the target they asked for is the game's, at any priority")
        eq((s["off_helper"], s["off_steam"]), ([w, None, ["watts"]], [None, None, []]), tag + "only what was in Steam's profile goes with it")
        eq(f["over"], [[17, None], [17, None], [None, "theirs"]], tag + "the player's Auto-TDP, moved by them")
        eq(s["all_off"], [[w, None, "profile", None, False, True], None, True, True], tag + "the game's own profile turned off: nothing in it is in force, and SweetSpot's goes in a new one")
        eq(s["trial"], [True, None, w], tag + "what a comparison left there is its own")
        eq(f["writing"], [v22, None, v22], tag + "not ended by its own value while it's being written")
        for k in ("before", "while_away", "from_main", "taken_off"):
            eq(s[k], [False, "player_limit", None], tag + k + ": found there, and not written over")
        eq((s["was_ours"], s["was"]), (12, None), tag + "what SweetSpot had in a profile that's turned off is remembered; the player's, not as its own")
        eq(s["mixed"], [["fps", "watts"], False, ["fps"], True, "player_limit", True, ["graphics"]],
           tag + "power that isn't known to be SweetSpot's holds only the power: the FPS limit is written and the graphics are offered")
        for k in ("before_shared", "nothing", "back_with_ours", "confirmed_ours"):
            eq(s[k], [True, None, w], tag + k)
        eq(list(s["fps_after"]), ["fps"], tag + "an FPS limit doesn't take the player's watts away")


@test
def the_first_watts_go_with_the_fps_they_were_said_for():
    """30, 40, 60 and 90 FPS on made-up games: with a reference, with none, with half of one and with an AI's."""
    x = R[("rog_ally_x", "dist")]["block05"]["matrix"]
    ref = x["ref"]
    eq({g: ref[g]["None"][:4] for g in ref}, {"bateria": [60, 17, "measured", None], "equilibrado": [60, 25, "documented", "documented"],
                                             "calidad": [45, 28, "documented", "documented"]}, "Automatic starts at the reference, whole")
    eq([ref["bateria"][f][:2] for f in ("30", "40", "60", "90")], [[30, 12], [40, 14], [60, 17], [90, 22]], "the player's FPS, always")
    eq(ref["bateria"]["40"][2:], ["estimated", "ref_fps", [["ref_fps", 14, 40, [60, 17]]]], "40: an estimate, and from what")
    eq(ref["bateria"]["60"][4], [], "the reference itself needs no excuse")
    eq([ref["calidad"][f][1:4] for f in ("30", "40", "60", "90")],
       [[22, "estimated", "ref_fps"], [26, "estimated", "ref_fps"], [30, "estimated", "ref_top"], [30, "estimated", "ref_top"]], "as far as this console goes, and said")
    eq([x["half"]["bateria"]["None"][:4], x["half"]["bateria"]["None"][4]], [[40, 17, "estimated", "no_fps"], []], "watts for no FPS in particular")
    eq(x["half"]["calidad"]["None"][:4], [60, 22, "estimated", "device"], "FPS with no watts: no reference")
    eq(x["ai"]["calidad"]["None"][:4], [60, 30, "estimated", "external"], "an AI's isn't a documented target; its watts still go with its FPS")
    eq({g: v["None"][:4] for g, v in x["plain"].items()}, {"bateria": [40, 12, "estimated", "device"], "equilibrado": [60, 18, "estimated", "device"],
                                                           "calidad": [60, 22, "estimated", "device"]}, "a game nobody knows")
    d = R[("steam_deck_lcd", "dist")]["block05"]["matrix"]
    eq({g: v["None"][:4] for g, v in d["ref"].items()}, {"bateria": [30, 10, "estimated", "other_device"], "equilibrado": [40, 15, "estimated", "other_device"],
                                                         "calidad": [40, 15, "estimated", "other_device"]}, "another console's: a seed, at this one's FPS")
    eq(d["ref"]["bateria"]["90"][0], 60, "nor more than its screen shows")
    for dev in DEVICES:  # more FPS never asks for fewer watts
        for name, goals in R[(dev, "dist")]["block05"]["matrix"].items():
            for g, v in goals.items():
                ws = [v[f][1] for f in ("30", "40", "60", "90")]
                eq(ws, sorted(ws), f"{dev} {name} {g}")


@test
def updating_moves_no_target_in_use():
    k = R[("rog_ally_x", "dist")]["block05"]
    eq(k["migration"], {"fresh": 45, "chosen": 45, "other": 45, "applied": 60, "queued": 60, "waits": 60, "limit": 60, "noted": 60, "asked_other": 45,
                        "explicit": 50, "played": 60, "played_other": 45, "learned": 60, "nobodys": 60, "situation": 60, "order": 60, "order_other": 45,
                        "moved": [40, 40, 45], "moved_no_preset": [40, 40, 45], "moved_no_goal": [40, 40, 45]}, "only what was in use keeps the ladder's, and nothing is written")
    eq(k["held"], {"starts": 45, "later": 45, "explicit": 60, "back": 45, "elsewhere": 50, "not_the_players": 50}, "used from now on")
    d = R[("steam_deck_lcd", "dist")]["block05"]["migration"]
    eq({n: f for n, f in d.items() if f != 40}, {"explicit": 50, "moved": [30, 30, 40], "moved_no_preset": [30, 30, 40], "moved_no_goal": [30, 30, 40]}, "another console's reference is no target here")


@test
def updating_undoes_no_limit():
    for dev, old, new in (("rog_ally_x", 17, 14), ("steam_deck_lcd", 15, 10)):
        w = R[(dev, "dist")]["block05"]["watts"]
        eq(w["old"], old, dev)
        eq([w["in_force"][1:4], w["differs"]], [[old, "estimated", "kept"], False], f"{dev}: there's nothing to do again")
        eq(w["waits"], [old, old], f"{dev}: accepted, and still handed over")
        eq(w["gone"][1], new, f"{dev}: with none left, today's")
        eq([w["theirs"], w["learned"]], ["player_limit", [old - 1, "learned", None]], dev)


@test
def what_was_applied_since_is_no_earlier_version_s():
    """The reference applied, then another target: 17 W at 60 aren't the 17 of 40, waiting or in force; nor is what waited for 60 handed over at 40."""
    q = R[("rog_ally_x", "dist")]["block05"]["watts"]["since"]
    battery = [[30, 12, "ref_fps", True], [40, 14, "ref_fps", True], [60, 17, None, False], [90, 22, "ref_fps", True], [60, 17, None, False]]
    quality = [[30, 22, "ref_fps", True], [40, 26, "ref_fps", True], [60, 30, "ref_top", True], [90, 30, "ref_top", True], [45, 28, "documented", False]]
    eq(q["battery_on"], [[60, 17], *battery, [45, 28]], "and Quality, chosen after it, starts at its own reference")
    eq(q["quality_on"], [[45, 28], *quality, [60, 17]])
    eq(q["battery_waits"], [[60, 17], *battery, None, [45, 28]])
    eq(q["quality_waits"], [[45, 28], *quality, None, [60, 17]])
    for dev, old in (("rog_ally_x", 17), ("steam_deck_lcd", 15)):
        w = R[(dev, "dist")]["block05"]["watts"]["since"]
        eq([w["again"], w["again_on"]], [[old, "estimated", "kept"]] * 2, f"{dev}: accepted again, it doesn't become another")
        for name in ("alone", "applied"):
            eq(w[f"panel_{name}"], [old, 40 if dev == "rog_ally_x" else 30, old, "kept", False], f"{dev}: nor with Power Control ({name})")
    for name in ("steam", "helper"):
        eq(q[f"dropped_{name}"], [14, 17, 14, "ref_fps"], f"{name}: another accepted and never written")
    eq(q["panel"], [14, 14, "ref_fps", 14], "Power Control: what was accepted is what's handed over")


@test
def the_graphics_to_start_with_come_from_the_games_own_file():
    """[which, why, how sure, what it draws, frame generation]: every candidate, to look at. It's on in that file: nothing is told as measured."""
    full, own = [1920, 1080], [1280, 720]
    for (dev, var), res in R.items():
        k, tag = res["graphics_start"], f"{dev}/{var} "
        want = {"30": ["own", "room_not_measured", "estimate", own, "on"], "40": ["own", "room_not_measured", "estimate", own, "on"],
                "45": ["own", "its_reference", "estimate", own, "on"], "60": ["lighter:equilibrado", "measured_there", "estimate", [1129, 635], "on"],
                "90": ["own", "no_measured_lighter", "estimate", own, "on"]}
        eq(k["fps"], want if dev == "rog_ally_x" else {f: ["own", "no_reference", "estimate", own, "on"] for f in want}, tag + "another console's reference says nothing here")
        eq(k["made"], ["now", "own", "lighter:equilibrado", "lighter:bateria", "richer"], tag)
        eq([k["now"][x] for x in ("internal", "why")] + [k["now"]["upscaler"]["on"], k["now"]["percent"]["value"], k["now"]["framegen"]["state"]], [full, [], False, 1.0, "on"], tag + "three things apart")
        eq(k["bad"], [], tag + "written and read back as meant, the rest as it was")
        eq(k["in_use"], ["in_use", "no_measured_lighter" if dev == "rog_ally_x" else "no_reference", "its_reference" if dev == "rog_ally_x" else "no_reference"],
           tag + "applied at that target; played with other graphics isn't using these")
        eq(k["untouched"], True, tag + "looking changes nothing")
        eq([x[0] for x in k["unreal"][:-1]], ["now", "own", "lighter:equilibrado", "lighter:bateria", "richer"], tag)
        eq({(x[1], tuple(x[2])) for x in k["unreal"][:-1]}, {(None, ("unsaid",))}, tag + "what the file doesn't say isn't full size")
        eq([k["unreal"][-1]["why"], k["none"]], ["no_reference", None], tag)


OWN, BALANCED = ["2", "2", "2", "1"], ["1", "2", "2", "2"]


@test
def more_fps_start_from_the_priority_measured_at_them():
    """[priority and target, graphics, watts, how sure, what's said]"""
    for (dev, var), res in R.items():
        k, tag = res["graphics_start"]["flow"], f"{dev}/{var} "
        if dev != "rog_ally_x":
            eq({x[1] == OWN and x[4] == [] for x in k["walk"].values()}, {True}, tag + "measured on another console: nothing changes")
            continue
        said = {"from": "equilibrado", "goal": "calidad", "fps": 60, "why": None, "watts": 25}
        eq(k["walk"], {"30": [["calidad", 30], OWN, 22, "estimated", []], "40": [["calidad", 40], OWN, 26, "estimated", []], "45": [["calidad", 45], OWN, 28, "documented", []],
                       "60": [["calidad", 60], BALANCED, 25, "measured", [said]], "90": [["calidad", 90], OWN, 30, "estimated", []], "None": [["calidad", 45], OWN, 28, "documented", []]},
           tag + "only where it was measured; the image isn't raised at fewer; the priority and the target are the player's")
        eq(k["table"], {"Video/ShadowQuality": "1", "Video/FoliageQuality": "2", "Video/TextureQuality": "2", "Video/FSRMode": "2"}, tag + "the table says what's written, all of it")
        eq(k["applied"], [True, True, BALANCED, 25, [BALANCED, 25], "calidad", 60], tag + "shown, asked for, written, and still that one")
        eq([k["profile_later"], k["there"], k["and_back"]], [[BALANCED, [{**said, "why": "unmeasured"}]], OWN, BALANCED], tag + "in use at 60, whatever the profile says later")
        eq(k["learned_on_it"], [["1", "1", "2", "2"], [{**said, "why": "adapted"}]], tag + "what's learned goes on top, and then it isn't the measured one")
        eq(k["queued"], [True, BALANCED], tag)
        eq(k["restored"], [True, "equilibrado", BALANCED], tag + "put back: it starts where a new one does")
        eq(k["taken_back"], [[True, "1"], [True, "1"], [False, "2"]], tag + "an offer from before frame generation was looked at")
        eq(k["failed"], [False, None], tag + "a write that fails notes nothing")
        eq(k["called_off"], [[BALANCED, "equilibrado"], None, None], tag + "nor a queue called off")
        eq(k["ceiling"], [True, False], tag + "Balanced may still be raised to Quality's own")


@test
def no_set_raises_textures_nor_turns_frame_generation_on():
    """Shown, asked for and written are the same, and the file's own stays where nobody can answer for more."""
    for (dev, var), res in R.items():
        x, tag = res["graphics_start"]["flow"]["raises"], f"{dev}/{var} "
        for n, v in x.items():
            if n != "edited":
                eq([v["ok"], v["same"], v["after"], v["keys"]], [True, True, True, []], tag + n + ": the same everywhere, and frame generation isn't written")
        eq(x["edited"], ["1"], tag + "what the player set for it is theirs")
        eq([x["switch"]["file"][4], x["option"]["file"][4], x["both_options"]["file"][4], x["switched_on_by_player"]["file"][4]], ["off", None, None, "on"], tag + "as it was")
        if dev != "rog_ally_x":
            continue
        t = x["textures"]
        eq([t["asked"], t["file"][:4], t["text"], t["power"], t["why"]], [["1", "2", "0", "2"]] * 2 + ["Bajo", [25, "estimated"], [["equilibrado", "adapted"]]], tag + "Balanced's, with the file's textures, and no longer the measured one")
        # Balanced's 60 came with frames nobody drew: they aren't a measurement to start from, and Battery's are
        eq([x["switch"]["why"], x["switch"]["asked"][2], x["switch"]["power"]], [[["bateria", "adapted"]], "0", [17, "estimated"]], tag + "by its switch")
        eq([x["option"]["why"], x["option"]["power"]], [[["bateria", None]], [17, "measured"]], tag + "by an option")
        assert "4" not in [x[n][w][3] for n in ("option", "both_options") for w in ("asked", "file")], tag + "the option that comes with it isn't written"
        eq([x["switched_on_by_player"]["why"], x["switched_on_by_player"]["power"]], [[["equilibrado", "fg"]], [25, "estimated"]], tag + "on already: the player's, and an estimate")


@test
def an_option_that_comes_with_frame_generation_is_read_and_never_brought_in():
    U, twin, shadow = "Graphics/Upscaler", "Graphics/UpscalerCopy", "Video/ShadowQuality"
    for (dev, var), res in R.items():
        o, tag = res["graphics_start"]["flow"]["option"], f"{dev}/{var} "
        for n, writes in (("only_entry", []), ("another_says_it", [])):
            eq(o[n], ["on", "on", writes, True, "4", ["fg_on", None, "fg_on", 0, False, 0]], tag + n + ": it isn't written, and the file still says it's on: nothing is verified, learned nor proven")
        eq([o["without_it"][0], o["without_it"][1], o["without_it"][2][:2], o["without_it"][2][5]], [None, True, [None, "meets"], 1], tag + "with the other option, as always")
        for n in ("own", "elsewhere", "higher", "older"):
            x = o[n]
            eq([x["asked"], x["on"], x["offered"], x["wrote"], x["fg"], x["kept"]], [{shadow: "2", U: "1"}, False, None, [True, "1", "1", "2"], None, True], tag + n + ": learned with it, and not brought in")
        for n in ("mirrors", "only_the_copy", "last_check"):
            x = o[n]
            eq([x["asked"], x["on"], x["wrote"], x["fg"], x["kept"]], [{shadow: "1", U: "1", twin: "1"}, False, [True, "1", "1", "1"], None, True], tag + n + ": in neither place, and the rest of what was learned is")
        eq(o["one_label"], [[U, shadow], False], tag + "another setting with the same label has its own values")
        eq(o["reads"], 1, tag + "48 learned entries")
        for n in ("edited", "captured"):
            eq(o[n], [["4"], True, "4", "on"], tag + n + ": the player's own")


@test
def a_setting_said_twice_verifies_nothing():
    """[state, FPS shown, verdict, learned or voted, proofs, the file as it was, the same file]"""
    for (dev, var), res in R.items():
        d, tag = res["graphics_start"]["flow"]["twice"], f"{dev}/{var} "
        for n in ("0_1", "1_0", "sections"):
            eq(d[n], ["ambiguous", 45, None, False, 0, True, True], tag + n)
        eq(d["compact"], ["on", 45, None, False, 0, True, True], tag)
        for n in ("same", "compact_off"):
            eq(d[n], ["off", 45, "meets", True, 1, True, True], tag + n)


@test
def what_was_in_use_stays_with_its_own_graphics():
    for (dev, var), res in R.items():
        s, tag, moved = res["graphics_start"]["flow"]["stays"], f"{dev}/{var} ", BALANCED if dev == "rog_ally_x" else OWN
        for n in ("applied", "applied_unsaid", "waits", "cant_be_written", "not_measured", *(f"no_reference_{f}" for f in (30, 40, 60, 90))):
            eq(s[n], OWN, tag + n)
        eq([s["applied_at_45"], s["waits_other"]], [moved] * 2, tag + "in use at another target isn't at this one")
        eq([s["by_target"], s["by_priority"], s["by_slider"]], [[True, OWN], [True, OWN], OWN], tag + "from before it was noted: there and back, and with Steam's slider moved by the player")
        eq(s["by_history"], [OWN, OWN], tag + "though the session that said so is gone")
        eq(s["learned"], ["0", "2", "2", "1"], tag + "learned on its own graphics")
        eq(s["captured"], ["3", "3", "3", "0"], tag + "the player's capture")
        eq(s["edited"][0], ["3", *moved[1:]], tag + "the player's edit, over whichever")
        if dev == "rog_ally_x":
            eq([s["edited"][1][0], s["edited"][1][1][0]["why"]], ["estimated", "adapted"], tag + "and then it's an estimate")


@test
def frames_nobody_drew_verify_nothing():
    for (dev, var), res in R.items():
        k, tag = res["graphics_start"]["flow"], f"{dev}/{var} "
        for n, why in (("none", None), ("off", None), ("on", "fg_on"), ("ambiguous", "fg_ambiguous")):
            x = k["fg"][n]
            eq([x["state"], x["written"]], [None if n == "none" else n, True if n == "none" else 1], tag + n + ": read, and never touched")
            shown = 45
            eq(x["shown"], shown, tag + n + ": what was seen is kept")
            if why:
                eq([x["session"], x["verdict"], x["votes"], x["learned"], x["proofs"]], [["unknown", why, why], [None, why], 0, [None, None], 0], tag + n + ": no verdict, no vote, no margin, no proof")
                eq([x["why"][1], x["trial"]], [[why], why], tag + n + ": and it's said")
            else:
                eq([x["session"][:2], x["verdict"], x["proofs"]], [["met", None], ["meets", None], 1], tag + n + ": as always")
                assert x["trial"] not in ("fg_on", "fg_ambiguous") and x["learned"] != [None, None], tag + str(x)
        eq([k["fg"]["none"][f"then_{t}"] for t in ("none", "off", "on")], ["meets", None, None], tag + "not knowing of any isn't having it off")
        eq([k["fg"]["off"][f"then_{t}"] for t in ("none", "off", "on")], [None, "meets", None], tag)
        eq(k["json"], ["on", "off", "ambiguous", None, "on"], tag + "in a list; cut short, naming it and not")
        eq([k["cost"], k["rewritten"], k["unreadable"], k["gone"]], [[True, 0, True], "off", "ambiguous", None], tag + "read once each time it's written; there and not to be read isn't no hint")
        eq(k["averages"], [[4, 51.0, 2], [1, 110.0, 1]], tag + "never averaged together; with nothing else, what was seen")
        if dev == "rog_ally_x":
            eq([k["with_fg"][0], k["with_fg"][1][0], k["with_fg"][1][1][0]["why"]], [BALANCED, "estimated", "fg"], tag + "with it on, the measured set is an estimate")


@test
def the_optimal_column_is_what_optimize_writes():
    """The column, the preview and the file, for every kind of proposal. [setting, yours, optimal, as it is]"""
    S_, F_, R_, T_ = (f"Video/{k}Quality" for k in ("Shadow", "Foliage", "Reflection", "Texture"))
    for (dev, var), res in R.items():
        c, tag = dict(res["effective_column"]), f"{dev}/{var} "
        sizes = c.pop("sizes")
        full, X, Y, LX, LY = "1920×1080", "ResolutionSizeX", "ResolutionSizeY", "LastUserConfirmedResolutionSizeX", "LastUserConfirmedResolutionSizeY"
        eq(sizes.pop("names"), ["1280×720", f"{full} / 1280×720", full, full, full, full, "1920×— / —×1080", "ResolutionPreset: 7"], tag + "names as games write them")
        eq({n: x["row"] for n, x in sizes.items()}, {
            "one_of_a_pair": [f"{full} / 1600×1080", full, True], "turned": ["1080×1920", full, True], "as_it_is": [full, full, False], "crossed": ["1920×720 / 1280×1080", full, True],
            "only_the_width": ["1280×—", "1920×—", True], "not_there": ["1920×—", full, True], "the_games_height": ["1280×720", "1920×720", True], "the_games_pair": ["1280×1080", full, True],
            "all_the_games": ["1280×720", "1280×720", False], "no_axis": ["ResolutionIndex: 3", "ResolutionIndex: 5", True],
            "no_axis_besides": [f"{full} / ResolutionIndex: 3", f"{full} / ResolutionIndex: 5", True], "both_in_one": ["1280×720", full, True], "two_files": [f"{full} / 1280×720", full, True]}, tag + "each width with its own height")
        for n, x in sizes.items():
            eq([x["same"], x["ok"], x["after"]], [True, n != "all_the_games", [x["row"][1], True]], tag + n + ": the answer is the preview, and afterwards the file is what it said")
        eq([sizes[n]["file"] for n in ("one_of_a_pair", "turned", "only_the_width", "the_games_height", "the_games_pair", "no_axis", "both_in_one", "two_files")],
           [{X: "1920", Y: "1080", LX: "1920", LY: "1080"}, {X: "1920", Y: "1080"}, {X: "1920", Y: "720"}, {X: "1920", Y: "720"}, {X: "1920", Y: "1080", LX: "1600", LY: "900"},
            {"ResolutionIndex": "5"}, {"ScreenResolution": "1920x1080"}, [{X: "1920", Y: "1080"}] * 2], tag + "read back from the file")
        eq(c.pop("unreal_before"), [None, None, "calidad", "calidad"], tag + "Unreal: not Quality's while how much is drawn isn't")
        said = {"100": "100 %", "1920": "1920×1080", "1080": "1920×1080", "false": "No", "False": "No"}
        for n, x in c.items():
            if n not in ("not_checked", "opposite_switches", "opposite_switches_turned", "fraction", "a_width", "half_a_size"):  # what's read back from the file, in the menu's words
                eq({k: list(dict.fromkeys(said.get(str(v), str(v)) for v in got)) for k, (_, got) in x["promised"].items()},
                   {k: told.split(" / ") for k, (told, _) in x["promised"].items()}, tag + n + ": what the row promised is what the file has")
            eq(x["same"], [True, True, True], tag + n + ": the column is the preview, and the values that are written; looking changes nothing")
            can = n != "not_checked"
            eq(x["applied"], [can, can], tag + n)
            eq([x["wrote"], x["left_to_do"]], [True, 0] if can else [False, None], tag + n + ": written as said, and then nothing is left to do")
        eq(c["not_checked"]["untouched_file"], True, tag + "what can't be applied isn't")
        eq(c["verified"]["rows"], [[S_, "Ultra", "Alto", False], [F_, "Bajo", "Alto", False]], tag + "the profile's, not the reference's")
        eq([c[n]["rows"][0][1:] for n in ("one_label_two_values", "mirrors_apart")], [["Ultra / Bajo", "Alto / Medio", False], ["Alto / Bajo", "Alto", False]], tag + "one row for two keys says both, when they aren't the same")
        eq([[r[0], r[2]] for r in c["captured"]["rows"]], [[S_, "Bajo"], [T_, "Ultra"]], tag + "the player's capture")
        eq([[r[0], r[2]] for r in c["edited"]["rows"]], [[S_, "Bajo"], [F_, "Alto"]], tag + "the player's edit")
        eq([[r[0], r[2]] for r in c["learned"]["rows"]], [[S_, "Alto"], [F_, "Ultra"], [R_, "1"]], tag + "what was learned, from the profile's")
        eq([[r[0], r[2]] for r in c["borrowed"]["rows"]], [[S_, "Medio"], [F_, "Bajo"]] if dev == "rog_ally_x" else [[S_, "Alto"], [F_, "Alto"]], tag + "another priority's")
        eq([c["the_game_sets_it"]["rows"][1][1:], c["the_game_sets_it"]["file"][F_]], [["Bajo", "Bajo", True], "0"], tag + "the game's own")
        eq([c["left_out"]["not_applied"], c["left_out"]["file"][R_], [r[0] for r in c["left_out"]["rows"]], c["left_out"]["counts"]], [[R_], "High", [S_, F_], [2, 2, 5]],
           tag + "known, and not written: said apart, and not as something to do")
        for n in ("verified", "edited", "borrowed", "the_game_sets_it"):
            eq(c[n]["reference"], {S_: "1", F_: "1"}, tag + n + ": learning's reference is as it was")
        eq([[r[1:] for r in c[n]["rows"]] for n in ("the_game_sets_one_of_two", "two_files", "opposite_switches")],
           [[["Ultra", "Medio", False]], [["Ultra / Bajo", "Medio / Alto", False]], [["Sí", "No", False]]], tag + "only what's written; each file's; two switches that say one thing")
        eq([c[n]["rows"][0][1:] for n in ("opposite_switches_turned", "fraction", "a_width", "half_a_size")],
           [["Sí", "No", False], ["100 %", "67 %", False], ["1280×—", "1920×—", False], ["1280×720", "1920×720", False]], tag + "whichever comes first; a fraction; no width is a percentage; the half that's written")
        eq([r[1:] for r in c["unreal_share"]["rows"] if "ResolutionQuality" in r[0]], [["25 %", "100 %", False]], tag + "how much is drawn has its own row")
        eq(len(c["unreal"]["rows"]), 14, tag + "Unreal's")
        eq(c["unreal"]["reference"]["ScalabilityGroups/sg.ReflectionQuality"], "1", tag)


@test
def watts_that_cant_be_this_console_s_are_never_proposed():
    """[watts, source, what was dropped, shown = asked for = handed over]. Battery at 30 FPS: 12 W from the reference on the Ally X, 10 on the Deck."""
    a, d = (R[(dev, "dist")]["block05"]["sources"] for dev in DEVICES) if DEVICES[0] == "rog_ally_x" else (R[(dev, "dist")]["block05"]["sources"] for dev in DEVICES[::-1])
    seed = [10, "profile", [], True]
    eq(d["none"], seed)
    eq(d["lab"], [10, "profile", [["lab", 28, "out_of_range"]], True], "Deck: the old lab's 28")
    for k in ("own", "elsewhere", "higher", "older", "older_higher", "played_elsewhere"):
        eq(d[k], seed, f"Deck, {k}: neither as it was nor cut to 15")
    eq(d["elsewhere_margin"], [11, "estimate", [], True], "Deck: what it was lowered from can't be, what's left can")
    eq(d["own_then_lab"], [11, "estimate", [], True], "Deck: the next one that can be")
    eq(d["learned_over"], {"value": 10, "kept": 28}, "Deck: nor written down as learned here; what there was stays in its file")
    eq([d["vouched"], a["vouched"]], [[10, None], [28, 28]], "a vote doesn't vouch for watts that can't be")
    eq([d["never_accepted"], a["never_accepted"]], [[{"A/B": "Low"}, None, None], [{"A/B": "Low"}, None, 28]], "graphics nobody accepted don't come along")
    for x, least in ((a, 8), (d, 3)):
        eq([x["least_on"], x["least_waits"], x["least_gone"]], [[True, "kept", False, True]] * 2 + [least], "a shipped profile under the range: kept while it's there")
    eq(d["not_new"], None, "nor is it an improvement on offer")
    eq(d["graphics_stay"], [*seed, {"A/B": "1"}], "Deck: the graphics learned with it stay")
    eq([a[k][:2] for k in ("lab", "own", "elsewhere", "older")], [[28, "estimate"], [28, "local"], [28, "estimate"], [28, "estimate"]], "the Ally X takes them")
    for name, x in (("ally", a), ("deck", d)):
        eq([x[k][:2] for k in ("lab_good", "own_good", "older_good", "nameless")], [[11, "estimate"], [11, "local"], [11, "estimate"], [11, "local"]], name)
        eq(x["played"], [33, "local", [], True], f"{name}: past the model's range, and played here")
        eq(x["theirs"], [29, "player_limit", 29], f"{name}: the player's limit is theirs")
        eq([x["order_good_lab"], x["order_good_tune"], x["order_good_lab_same"]], [11, 11, 11], name)
        eq([x["lab_other_fits"][0], x["lab_other_fits"][1], x["lab_other_fits"][2]], [x["none"][0], "profile", [["lab", 14, "other_device"]]], f"{name}: another console's lab, though it fits")
        eq([x["lab_other"][:2], x["place_other"][:2]], [x["none"][:2]] * 2, name)
        eq(x["lab_same"][:2], [11, "estimate"], f"{name}: its own")
        eq([x["order_lab_other"], x["order_good_lab_other"], x["theirs_lab_other"]], [None, None, [29, "player_limit", 29]], f"{name}: nor does it bring an old order back; the player's stays")
        eq([x[f"place_{k}"][:2] for k in ("none", "empty", "text", "dict")], [[11, "local"]] * 4, f"{name}: they don't say, and this console is known")
        eq({k: v for k, v in x.items() if isinstance(v, list) and k not in ("theirs", "theirs_lab_other", "graphics_stay", "not_new", "vouched", "never_accepted", "least_on", "least_waits") and v[3:] != [True]}, {}, f"{name}: shown, asked for and handed over")
    eq(a["played_elsewhere"][:2], [12, "profile"], "on another console: it says nothing of this one")
    eq([d["order_lab"], d["order_tune"], a["order_lab"], a["order_tune"]], [None, None, 28, 28], "an order this console can't take isn't handed over; the good ones are")


@test
def a_console_nobody_knows_trusts_only_what_is_its_own():
    for dev in DEVICES:
        for name in ("sources", "sources_range"):
            u, tag = R[(dev, "dist")]["block05"]["unknown"][name], f"{dev} {name} "
            for k in ("none", "lab", "lab_good", "older", "older_good", "older_higher", "nameless"):
                eq([u[k][:2], u[k][3:]], [[None, None], [True]], tag + k + ": nobody says where it was measured")
            eq(u["lab_good"][2], [["lab", 11, "nameless"]], tag)
            for k in ("lab_other", "lab_other_fits", "place_other", "place_none", "place_empty", "place_text", "place_dict"):
                eq([u[k][:2], u[k][3:]], [[None, None], [True]], tag + k + ": that isn't saying it's this one's")
            eq(u["lab_other"][2], [["lab", 28, "other_device"]], tag)
            eq(u["lab_same"][:2], [11, "estimate"], tag + "its own")
            eq([u["order_lab_other"], u["order_good_lab_other"], u["order_good_lab_same"], u["theirs_lab_other"]], [None, None, 11, [29, "player_limit", 29]], tag)
            eq(u["vouched"], [None, None], tag + "a session at other watts doesn't vouch for them")
            eq(u["own_good"], [11, "local", [], True], tag + "learned here")
            eq(u["played"][:2], [33, "local"], tag + "and played here")
            eq(u["theirs"], [29, "player_limit", 29], tag)
            eq([u["order_good_lab"], u["order_good_tune"]], [11, 11], tag + "accepted before updating: handed over, whatever it came from")
        x = R[(dev, "dist")]["block05"]["unknown"]
        eq([x[n]["own"][:2] for n in ("sources", "sources_range")], [[28, "local"], [None, None]], "learned here, unless the system says it takes less")
        eq([x[n]["order_lab"] for n in ("sources", "sources_range")], [28, None], "the same for an order")


@test
def a_console_nobody_knows_gets_no_made_up_watts():
    for dev in DEVICES:
        u = R[(dev, "dist")]["block05"]["unknown"]
        for name, goals in u["matrix"].items():
            for g, v in goals.items():
                for f, x in v.items():
                    eq([x[1], x[3], [y[0] for y in x[4]]], [None, "unknown_device", ["unknown_device"]], f"{name} {g} {f}")
        eq(u["other_limit"], [None, 12], "the limit there is stays")
        eq(u["kept"][1:4], [12, "estimated", "kept"], "one left by an earlier version stays too")
        eq(u["kept"][4][0][0], "unknown_kept")
        eq([u["learned"], u["scaled"]], [[11, "learned", None], 20], "what was learned on it counts, and isn't stretched")
        eq(u["caps"], {"power": "ready", "fps_limit": "ready"}, "the rest goes on")
        eq([u["range"], u["no_range"]], [True, False], "its limits are the ones it says")


@test
def nothing_of_one_scenario_happens_in_the_next():
    for (dev, var), res in [*R.items(), (("rog_ally_x", "no boottime"), NO_BOOT)]:
        eq(res["stray"], [], f"{dev}/{var}: left running, or failed on its own")


@test
def a_launch_says_how_the_game_is_once():
    for (dev, var), res in R.items():
        for n, order in enumerate(("the oldest first", "the newest first")):
            one = {k: v[n] for k, v in res["launches"].items()}
            got = {k: [v["made"], [x[1] for x in v["said"]]] for k, v in one.items()}
            eq(got, {"once": [1, ["status"]], "closed": [1, []], "again": [2, ["status"]], "both": [2, ["status"]]}, f"{dev}/{var}, {order}")
            eq({k: v["by"] for k, v in one.items()}, {"once": [0], "closed": [], "again": [1], "both": [1]}, f"{dev}/{var}, {order}: said by its own session's")
            eq([v["early"] for v in one.values()], [0] * 4, f"{dev}/{var}, {order}: none was over before the steps were")


@test
def one_look_for_what_is_evaluated_and_written():
    for (dev, var), res in R.items():
        k, tag = res["block04"]["look"], f"{dev}/{var} "
        eq({(p[0], p[2]) for p in k["places"]}, {("own", 13), ("external", 17 if dev == "rog_ally_x" else 14)}, tag + f"readings that change by turns: {k['places']}")
        eq(k["queue"], [True, True, []], tag + "every two failed readings, together or apart: written once as accepted, never lost")
        eq(k["changed"], [], tag)


@test
def each_screen_resolution_and_charger_learns_its_own():
    for (dev, var), res in R.items():
        c, tag = res["block03"]["contexts"], f"{dev}/{var} "
        w = c["own"][0]
        assert w and w < 15, tag + str(c["own"])
        eq(c["own"][1:], [["watts"], None], tag)
        eq(c["others"], [[None, None, "context", None]] * 3, tag + "elsewhere: an estimate, without the margin found here")
        eq(c["marks"], [[None] * 4] * 3, tag + "nor what limits it, what didn't hold or what was settled")
        eq(c["verdict"], [None] * 3, tag + "nor the verification")
        eq(c["after"][0][0], w, tag + "failing elsewhere changes nothing here")
        assert all(x[1] for x in c["after"][1:]), tag + f"and it's learned there: {c['after']}"
        eq((c["back"], c["shown"]), ([w, None, 11], [w, None]), tag + "back: as it was left")
        eq(c["line"], [{"code": "estimate", "from": "context"}], tag + "and it's said")
        eq(c["proven"], ["meets", [], [17 if dev == "rog_ally_x" else 14]], tag + "verified there: no longer said to be an estimate")
        eq(c["first"], [True, False, "context", True, 1, 2], tag + "played there first with nothing to learn: it still starts from it, and its votes add up")
        eq(c["half_way"], None, tag + "changed half way: nobody's lesson")


@test
def a_resolution_is_a_whole_number_in_a_window_that_uses_it():
    for (dev, var), res in R.items():
        b, tag = res["block03"], f"{dev}/{var} "
        ok = {k for k, v in b["sizes"].items() if v}
        eq((ok, {tuple(b["sizes"][k]) for k in ok}), ({"good", "window", "exclusive"}, {(1920, 1080)}), tag + str(b["sizes"]))
        eq(len(b["sizes"]), 21, tag)
        eq(b["goal_sizes"], {"written": [1280, 720], "borderless_now": None, "made_borderless": None, "made_exclusive": [1280, 720], "bad_value": None,
                             "half": [1280, 1080], "said_twice": None, "none": [1920, 1080]}, tag + "the same rule for what a goal would write")


@test
def the_resolution_planned_is_the_one_read_afterwards():
    for (dev, var), res in R.items():
        for k, v in res["block03"]["parity"].items():
            eq(v, [[1920, 1080], [1280, 720], [1280, 720], [1280, 720]], f"{dev}/{var} {k}: read, planned, read once written, planned again")
        eq(len(res["block03"]["parity"]), 8, dev)


@test
def what_was_accepted_waits_while_it_is_not_known_where_it_is_played():
    for (dev, var), res in R.items():
        h, tag = res["block03"]["held"], f"{dev}/{var} "
        eq(h["graphics"], [True, "bateria", [], "Ultra", None, ["gfx_applied"]], tag + "neither written, lost nor said to fail; written once it's known")
        eq(h["one_failed_read"], [[], True, True], tag + "one failed read, wherever it falls: written as accepted, or kept")
        eq(h["panel_told"], ["tdp_pending"], tag + "the panel is told once it's known, once")
        eq(h["panel"], [True, 13, None, False], tag + "Power Control's: waits, stands on battery, doesn't docked")
        eq((h["steam"], h["steam_docked"]), ([False, 13, [13], True, 13], [False, 13, [], False, None]), tag + "Steam's")
        eq((h["helper"], h["helper_docked"]), ([[], 13, [13], 13], [[], 13, [], None]), tag + "the helper's")


@test
def a_battery_that_is_not_read_is_neither_side():
    for (dev, var), res in R.items():
        b, tag = res["block03"]["battery"], f"{dev}/{var} "
        eq((b["before"], b["now_unknown"]), ("meets", [None, [None], "bateria@=40|own|1920x1080|?"]), tag)
        for k in ("start", "close", "moment", "all"):
            eq(b[k], ["below", True, "charger_unknown", None, True, "meets"], tag + k + ": measured; no proof, no lesson, nothing against what was proven")
        eq(b["again"], "meets", tag + "read again: it counts again")


@test
def updated_under_it_is_no_versions_proof():
    for (dev, var), res in R.items():
        v, tag = res["block03"]["version"], f"{dev}/{var} "
        for k, (build, state, why) in {"updated": ("1", "unknown", ["changed:version"]), "lost": ("1", "unknown", ["changed:version"]),
                                       "updated_before_ctx": ("0", "below", ["median", "readings", "lows"])}.items():
            eq(v[k], [True, build, None, state, why, True, 3, "meets", None],
               tag + k + ": kept in the history, no vote, and neither version is proven or denied by it")


@test
def a_resolution_nobody_can_read_proves_nothing():
    for (dev, var), res in R.items():
        u, tag = res["block03"]["unknown"], f"{dev}/{var} "
        eq(u["good"], [None, "resolution_unknown", "unknown", 3, ["resolution_unknown"], None, None], tag + "neither verified nor its margin spent, and it's said")
        eq(u["measure"], [3, "met", None, 3], tag + "Measure keeps it, without calling it verified")
        eq(u["known"], [None, None, "meets"], tag + "once known, two of its own")
        eq(u["bad"], [False, True], tag + "one that doesn't hold still gets a correction")


@test
def what_is_written_is_still_todays_proposal():
    for (dev, var), res in R.items():
        d, tag = res["block03"]["accepted"], f"{dev}/{var} "
        eq(d["dock"], [False, False, "Medium"], tag + "docked between accepting and writing: neither the watts nor the graphics")
        eq((d["there_and_back"], d["same"]), ([True, True, "Ultra"],) * 2, tag + "and back: it stands")
        eq(d["last_moment"], ["proposal_changed", True], tag + "docked while the copy is made")
        eq(d["own_value"], [["High"] * 4, True], tag + "the player's own value on every screen, and docking writes nothing")


@test
def evidence_survives_what_happens_to_files():
    for (dev, var), res in R.items():
        b, tag = res["block03"], f"{dev}/{var} "
        u = b["file"]
        eq((u["missing"], u["same"]), (["meets", False], True), tag + "made from the history, and the same if made twice")
        eq(u["damaged"], ["meets", "meets", ['{"_v": 1, "7": {"cut'], 3], tag + "damaged: kept whole aside, and made again")
        eq(u["newer"], [True, "meets"], tag + "a newer SweetSpot's isn't touched")
        eq((u["cut_evidence"], u["cut_sessions"]), ([True, 1, "meets"], [True, 0, "meets"]), tag + "a write that fails leaves what there was")
        eq(u["history"], [[True], 1, "meets"], tag + "a damaged history is kept whole aside")
        eq(b["before"], [None, True, 1, True], tag + "from before block 03: history, not proof; and the player's own values stay")
        eq(b["custody"], [['{"7": [1]}', ['{"8": [']], ['{"_v": 99, "7": 5}', []]], tag + "a shortcut's data coming back: the same rules")
        eq(b["brought"], [None, None, True], tag + "learned on another console")
        eq(b["size"], [None, None, [1280, 720], None, None], tag + "a resolution said once; borderless, twice or not at all, not known")


@test
def what_waits_for_power_control_is_never_taken_for_empty():
    for (dev, var), res in R.items():
        u, tag = res["block02"]["unreadable"], f"{dev}/{var} "
        for k, e in (("read", "PermissionError"), ("cut", "JSONDecodeError"), ("list", "ValueError")):
            eq(u[k], {**dict.fromkeys(("entry", "done", "tried", "list"), e), "set": False, "clear": False}, tag + k)
            eq(u[k + "_kept"], True, tag + k + ": the other games' orders are as they were")
        eq((u["write"], u["write_kept"]), ({"done": "OSError", "tried": "OSError", "set": False, "clear": False}, True), tag + "a full disk")
        eq(u["folder"], ["unknown", 18, "OSError", "OSError", None, "OSError", "OSError", False, None, True],
           tag + "on the disk or not for good: said as it is, until it's known")
        eq(u["folder_start"], "OSError", tag + "nor is it taken for granted at start")
        eq(u["steam"], [[10, True, True, 10], [None, True, True, None], [10, True, True, 10]],
           tag + "Steam's: as ever; without the watts when Power Control has the power; whatever that list says")
        eq(u["healed"], [False, [True], None], tag + "cut halfway: set aside whole at the next start")
        eq(u["restart"], [True, None, True], tag + "removed for good, and only this game's")


@test
def what_the_blind_review_of_block_02_found():
    for (dev, var), res in R.items():
        q, tag = res["block02"], f"{dev}/{var}"
        eq(q["kept"], [True, False, False, False, None, []], tag + ": 1, what the panel kept is asked about before it's written")
        eq(q["shared"], [True, {"fps_limit": "open", "power": "open"}, ["fps", "watts"]], tag + ": 2, the same values for both priorities")
        eq((q["removal"][0], q["removal"][1], q["removal"][2]), ({"off": True}, {"off": True}, None), tag + ": 4, the Restore stands")
        eq(q["stale_queue"], [False, "close", True, None, True], tag + ": 5")
        eq(q["stale_accepted"], True, tag + ": 5, accepted again")
        eq(q["unreal"], [True, True, True, True], tag + ": 6, its window isn't the recommendation; a setting is")
        eq(q["late"], [False, False, False, None, None, True], tag + ": 7, and a removal is never late")
        v25, v30 = (25, 30) if dev == "rog_ally_x" else (13, 15)
        eq(q["clamped"], [v25, False, False, True], tag + ": 8")
        eq(q["clamped_state"], [[v25, {"current": v25, "matches": False, "applied": False}, True, None],
                                [v25, {"current": v30, "matches": True, "applied": True}, False, {}]],
           tag + ": 25 of 30 W isn't what's recommended, and is offered again; whole, the failure is over")
        back = {"fps": 0, "refresh": 60} if dev == "steam_deck_lcd" else {"fps": 0}
        eq(q["removal_screen"], [back, back], tag + ": the screen's refresh rate goes back with the limit")
        eq((q["restart_same"], q["restart_other"]), ([True, None], [False, None]), tag + ": 10")


@test
def learning_starts_from_what_is_applied_not_from_what_was_asked():
    for (dev, var), res in R.items():
        q, tag = res["block02"]["learn"], f"{dev}/{var}"
        eq(q, {"asked": {}, "applied": "bateria", "verdict": None, "proof": "unmeasured"}, tag)


@test
def spare_room_is_only_spent_while_the_target_holds():
    """Block 01 end to end: two stable sessions with room offer fewer watts; applied, two that don't quite hold bring the
    limit back, and that saving isn't offered again; not applied yet, one that doesn't hold withdraws it."""
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        low = 13 if dev == "rog_ally_x" else 14
        eq((q["margin_1"]["watts"], q["margin_1"]["perf"]["state"]), (None, "met"), tag + ": one session decides nothing")
        eq([q["margin_2"][k] for k in ("watts", "dir", "lowered")], [low, "down", [15]], tag)
        eq([q["after_1"][k] for k in ("watts", "kinds")], [low, ["near"]], tag + ": 38 of 40 once")
        eq([q["after_2"][k] for k in ("watts", "new", "dir", "floor")], [15, ["watts"], "back", 15], tag + ": twice")
        eq([q["floor"][k] for k in ("watts", "new")], [15, None], tag + ": room again, but not under what failed")
        eq([q["not_applied_other"][k] for k in ("watts", "new")], [low, ["watts"]], tag + ": a session that can't say")
        eq([q["misses_1"][k] for k in ("watts", "new", "dir")], [None, None, None], tag + ": the unapplied offer is off")


@test
def nothing_is_spent_without_a_known_stability():
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        for name, state in (("unstable", "unstable"), ("panel", "reached"), ("before", "reached")):
            x = q[name]
            eq((x["perf"]["state"], x["watts"], x["new"], x["settled"], x["kinds"], x["verdict"]),
               (state, None, None, None, [state] * 4, None), f"{tag} {name}: four sessions with the GPU at 60 %")
        for name, why in (("slept_short", "few_readings"), ("warm", "few_readings"), ("moved", "changed:power")):
            x = q[name]
            eq((x["perf"]["state"], x["perf"]["reasons"], x["watts"], x["kinds"], x["verdict"]),
               ("unknown", [why], None, [], None), f"{tag} {name}")
        eq((q["slept_long"]["perf"]["state"], q["slept_long"]["watts"] is not None), ("met", True),
           tag + ": a pause with enough played around it is still a session")
        eq(q["warm_measure"], {"n": 0, "hist": 2, "reached": None, "why": "few_samples", "perf": "unknown"},
           tag + ": one that ends in its warm-up is history, in no average")


@test
def what_the_blind_review_of_block_01_found():
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        eq([q["update_back"][k] for k in ("watts", "dir")], [15, "back"], tag + ": an update keeps the way back")
        for name in ("update_withdrawn", "old_offer_off"):
            eq(q[name]["new"], None, f"{tag} {name}: a saving that isn't there is off")
        eq((q["update_withdrawn"]["watts"], q["old_offer_off"]["watts"]), (None, 15), tag)
        eq(q["old_offer_holds"]["new"], ["watts"], tag + ": it stands while the game holds")
        eq([q["loading"][k] for k in ("watts", "floor")] + [q["loading"]["perf"]["reasons"]], [q["margin_2"]["watts"],
           None, ["one_dip"]], tag + ": a loading screen in a short session takes nothing back")
        eq(q["then_nothing"]["verdict"], "meets", tag + ": a session that can't say changes nothing")
        eq(q["plugged_midway"], [None, None], tag + ": on battery and half plugged in aren't two alike")
        x = q["panel_unseen"]
        eq((x["perf"]["state"], x["verdict"], x["evidence"], x["watts"]), ("met", None, "power_unknown", None), tag)
        eq(q["panel_seen"], {"perf": ["met", "met"], "verdict": "meets"}, tag + ": looked at while playing")
        eq(q["panel_closed_again"], [None, "power_unknown"], tag + ": not known now: not claimed")
        eq(q["backend"], [True, True, None], tag + ": the made-up SteamOS Manager is gone with its scenario")
        eq(q["backend_halfway"], [["steamos-manager", "steamos-manager"], True, True, None], tag + ": and if it ends halfway, once it was found")
        for name in ("own_in_steam", "helper_no_limit"):
            eq(q[name], {"perf": ["met"] * 4, "verdict": [None, "meets", None, "meets"], "now": "meets"},
               f"{tag} {name}: judged at the watts in force while it ran, whatever is on now")
        eq((q["old_raise"], q["old_raise_after"]), ({"gfx": {}, "raised": [], "new": None}, None), tag)
        eq([x is not None for x in q["dips"]], [False, False, True], tag + ": a dip between two good ones is no vote")
        r = q["raises"]
        eq([x["dir"] for x in r[:2]], ["up", "back"], tag)
        first = r[0]["new"]
        eq(r[1]["new"], first, tag + ": the raise goes back")
        assert r[1]["no_raise"] == first and r[2]["new"] != first, (tag, r)
        assert r[4]["new"] is None or r[4]["new"][0] not in r[3]["no_raise"], (tag, r)


@test
def readers_that_contradict_each_other_prove_nothing():
    """Owner's review of #82, 1. Two sessions, graphics and power confirmed: 5 readings of gamescope's at the target, then
    10 of Power Control's at 32 of 60. The session's own median stays the one of everything."""
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        x = q["contradict"]
        eq((x["perf"]["state"], x["perf"]["reasons"], x["verdict"], x["watts"], x["new"], x["kinds"]),
           ("unknown", ["sources_disagree"], None, None, None, []), tag)
        m = q["contradict_measure"]
        eq((abs(m["fps"] - q["target"] * 32 / 60) < 0.1, m["reached"], m["perf"], m["states"]["unknown"]), (True, 0, "unknown", 2), tag + ": Measure says the same")
        eq((q["agree"]["perf"]["state"], q["agree"]["verdict"]), ("met", "meets"), tag + ": two that agree still serve")


@test
def measure_shows_the_verdict_the_session_closed_with():
    """The same two sessions followed from their close to what Measure is given: the state is the one they closed with, nothing
    is spent, settled nor verified, and lows the verdict couldn't use aren't shown as measured, nor next to another reader's."""
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        tg = q["target"]
        for name, state, low in (("unstable", "unstable", round(tg * 28 / 60, 1)), ("panel", "reached", None), ("no_low", "reached", None)):
            x = q["seen"][name]
            eq(x["closed"], [state, low], f"{tag} {name}: at the close")
            eq(x["spent"], [None] * 4, f"{tag} {name}: nothing learned nor verified")
            eq(x["rows"], [[state, None, low]] * 2, f"{tag} {name}: each session in Measure")
            eq(x["group"], [0, {"reached": "reached"}.get(state, state), {state: 2}], f"{tag} {name}: and together")
        x = q["seen"]["steady"]
        eq((x["closed"], x["rows"]), (["met", round(tg * 0.95, 1)], [["met", True, round(tg * 0.95, 1)]] * 2), tag + ": comparable lows are shown")
        x = q["seen"]["both"]
        eq((x["closed"][0], x["rows"]), ("met", [["met", True, None]] * 2), tag + ": two readers' lows are never one figure")
        eq(q["seen_pairs"]["same"], [[[15, 13], [True, True]]], tag + ": two limits, one reader")
        eq(q["seen_pairs"]["other"], [[[15, 13], [True, False]]], tag + ": the comparison stands, without the lows of the other reader")


@test
def graphics_nobody_saw_confirm_no_other_session():
    """Owner's review of #82, 2."""
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        for name in ("gfx_unknown", "gfx_no_print", "file_gone"):
            eq(q[name], ["met", None, "graphics_unknown", "met"], f"{tag} {name}: measured, never verified")
        eq(q["gfx_opaque"], ["met", "meets", None, "verified"], tag + ": a file it can't read, but the very same one")
        eq(q["gfx_opaque_changed"], ["met", None, "met"], tag + ": another content")
        eq(q["file_gone_midway"], ["unknown", ["changed:gfx"], None], tag)
        eq((q["file_gone_after"], q["file_back"]), ([None, "graphics_unknown"], "meets"), tag)
        eq(q["slider_untracked"], [[], ["steam_watts"]], tag)


@test
def the_cause_is_never_made_up():
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        eq((q["pending_cause"]["note"], q["pending_cause"]["watts"]), ("cause_pending", None), tag)
        eq((q["busy_near"]["settled"], q["busy_near"]["verdict"], q["busy_near"]["kinds"]), (None, "misses", ["near"] * 3),
           tag + ": 55 of 60 with the GPU at 95 %: never settled nor verified")


@test
def settled_is_looked_at_again():
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        eq([q[k]["settled"] for k in ("settled", "settled_bad_1", "settled_bad_2")], [True, True, None], tag)
        eq([q[k]["settled"] for k in ("settled_b", "settled_plugged")], [True, None], tag + ": another way of playing")
        eq([x is not None for x in q["alternate"]], [False, False, True],
           tag + ": on battery, plugged in, on battery: the two on battery agree, never one of each")


@test
def the_goal_is_met_or_missed_by_two_sessions_as_it_is_set_up_now():
    """docs/CAPABILITIES.md: the field U1 left for this block."""
    for (dev, var), res in R.items():
        q, tag = res["block01"], f"{dev}/{var}"
        eq((q["none"]["verdict"], q["none"]["evidence"]), (None, "no_session_yet"), tag)
        eq([(q[k]["verdict"], q[k]["evidence"]) for k in ("margin_1", "meets", "misses_1", "misses_2")],
           [(None, "not_enough_sessions"), ("meets", None), (None, "not_enough_sessions"), ("misses", None)], tag)
        eq((q["unstable"]["evidence"], q["panel"]["evidence"]), ("unstable", "stability_unknown"), tag)
        eq(q["other_limit"], [None, "no_session_yet"], tag + ": another power limit: history, not proof")
        eq(q["measure"], {"group": {"state": "verified", "n": 2, "met": 2, "unstable": 0, "below": 0},
                          "rows": ["met", "met"]}, tag + ": Measure says the same")


@test
def trial_compares_two_limits_and_puts_the_first_back():
    """Block U2.2 through the plugin on both simulated devices (SteamOS Manager and Steam faked): session 1 at the
    player's limit, session 2 one device step below, written only after the original was saved, confirmed by
    Steam's answer to that very request and read back from SteamOS Manager; compared over equivalent windows at
    high confidence, learned from by nothing; the original put back on the next launch, verified, once; a
    power-off mid session 2 recovered by a new backend on the next launch."""
    for (dev, var), res in R.items():
        q, tag = res["trial_flow"], f"{dev}/{var}"
        prof, b = q["prof"], q["b"]
        eq(q["offer"], {"ok": True, "mode": "auto", "graphics": "readable", "owner": "steam",
                        "step": 2 if dev == "rog_ally_x" else 1}, tag)
        eq((q["prepare_1"], q["prepare_running"], q["prepare_2"]), ("armed_1", "running", "armed_2"), tag)
        eq(q["offer_unmanaged"], {"ok": True, "mode": "manual", "note": "profile_not_ours"}, tag)
        eq(q["after_1"], {"state": "ready_2", "limit_a": prof, "limit_b": b, "why": None}, tag)
        eq((q["stale"], q["applying_on_disk"]), ([False, False, False], "applying"), tag + ": stale answers")
        eq(q["live"], {"n": 2, "started": True, "limit": b, "moved": False}, tag)
        eq(q["steam_cache_untouched"], True, tag + ": SweetSpot's own Steam limits untouched")
        eq(q["after_2"], {"state": "restore_on_launch", "b_ok": True, "why": None, "game_profile": b,
                          "result": {"comparable": True, "confidence": "high", "limit": [prof, b]}, "window": 12}, tag)
        eq(q["records"], [{"n": 1, "ok": True, "opt": False, "limit": prof, "win": 14},
                          {"n": 2, "ok": True, "opt": False, "limit": b, "win": 12}], tag)
        eq((q["measure_pairs"], q["tune_untouched"]), ([[prof, b]], True), tag)
        eq(q["after_restore"], {"state": "done", "game_profile": prof, "restore": "restored", "verified": True}, tag)
        eq((q["idempotent"], q["slept"]), (True, False), tag)
        for name, wide, left, minute in (("awake", 60, None, 2), ("slept", 50, 2, 0)):  # half of session 2 at 50 of 60, half at 60; asleep for a moment in this one
            x = q["awake"][name]
            tg = x["of"]
            eq([x["b"][k] for k in ("ok", "why", "win_min")], [True, None, 10], f"{tag} {name}: session 2 counts")
            b_fps = round(tg * wide / 60, 1)
            eq((x["judged"], x["record"]), ([b_fps, left], [b_fps, 18 + minute, 10, [2] * 5 + [minute] + [2] * 4, [6] * 5 + [3 * minute] + [6] * 4]), f"{tag} {name}: its record says what its verdict does")
            eq((x["b"]["fps"], x["result"], x["measure"]), (b_fps, [True, [tg, b_fps], [11.0, 9.5], [prof, b]], [tg, b_fps]), f"{tag} {name}: and so do the comparison and Measure")
        eq((q["cut_state"], q["after_power_off"]), ("active_2", "restore_on_launch"), tag)
        eq(q["recovered"], {"state": "ready_2", "game_profile": prof, "b_why": "cut"}, tag + ": repeat only session 2")
        eq(q["cancel"], "cancelled", tag)
        eq({k: v["observed"] for k, v in q["pairs"].items()},
           {"valid": 1, "cancelled": 0, "two_ones": 0, "no_verdict": 0}, tag + ": only a valid 1 + 2 pair")
        eq(q["tune_untouched_end"], True, tag)


FIXTURE = HERE / "frontend" / "fixtures" / "trial_views.json"


def _views_norm(x, key=None):
    """A trial_get answer without what changes from run to run (ids, dates, timestamps)."""
    if isinstance(x, dict):
        return {k: _views_norm(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_views_norm(v, key) for v in x]
    if key in ("id", "sid", "trial") and isinstance(x, str):
        return key.upper()
    if key in ("expires", "created") and isinstance(x, (int, float)):
        return "TS"
    if isinstance(x, str) and re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", x):
        return "2026-12-20 18:05" if key in ("a", "at") else "2026-12-21 19:40"
    return x


@test
def trial_views_match_the_panels_contract():
    """Block U2.3: what trial_get answers at every step of the simulated trial (start, both sessions, the restore,
    the result, a power-off, a cancel, a session 1 without enough evidence) is the contract the panel's screens are
    tested against (tests/frontend/trial.test.ts reads it). Same on every variant; regenerate with
    SWEETSPOT_FIXTURES=1 when the engine's view changes on purpose."""
    got = {}
    for dev in DEVICES:
        per = {var: _views_norm(R[(dev, var)]["trial_flow"]["views"]) for var in VARIANTS}
        for var in VARIANTS[1:]:
            eq(per[var], per[VARIANTS[0]], f"{dev}: {var} vs {VARIANTS[0]}")
        got[dev] = per[VARIANTS[0]]
    eq([v["step"] for v in got[DEVICES[0]]],
       ["offer", "offer_unmanaged", "armed_1", "session_1_warmup", "session_1_valid_3min", "ready_2", "armed_2",
        "applying", "session_2_valid", "restore_on_launch", "result", "after_power_off", "recovered", "cancelled",
        "session_1_short"])
    if os.environ.get("SWEETSPOT_FIXTURES"):
        FIXTURE.parent.mkdir(exist_ok=True)
        FIXTURE.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
    eq(got, json.loads(FIXTURE.read_text()), "trial_get changed: regenerate tests/frontend/fixtures/trial_views.json")


if __name__ == "__main__":
    failed = fixed = 0
    for fn, k in TESTS:
        try:
            fn()
        except AssertionError:
            if k:
                print(f"KNOWN {fn.__name__}  [{k[0]}] {k[1]}")
            else:
                failed += 1
                print(f"FAIL  {fn.__name__}")
                traceback.print_exc()
            continue
        except Exception:  # a broken test, not a known defect
            failed += 1
            print(f"ERROR {fn.__name__}")
            traceback.print_exc()
            continue
        if k:
            fixed += 1
            print(f"FIXED {fn.__name__}  [{k[0]}]: it passes now, move it to @test")
        else:
            print(f"ok    {fn.__name__}")
    req = sum(1 for _, k in TESTS if not k)
    print(f"\n{req - failed}/{req} passed, {sum(1 for _, k in TESTS if k) - fixed} known defects")
    sys.exit(1 if failed or fixed else 0)
