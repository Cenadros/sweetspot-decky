"""Clean install (plan block 00): what SweetSpot does for a player with none of the developer's data.

Plain script (no pytest needed):  python3 tests/test_clean_install.py
Each device and variant runs in its own process (tests/clean_env.py): temporary directories, simulated Ally X and
Steam Deck LCD, no network, no Power Control, no Claude Code, no subprocess. Nothing on the real machine is written.

Two kinds of test:
- @test: behaviour that is required today. A failure is a regression.
- @known("block", "why"): a defect reproduced at bb44113. The test asserts the behaviour we want; while it fails it is
  reported as KNOWN and doesn't fail the run. Once it passes the run fails, so the fix is noticed and the test is
  moved to @test in the block that fixes it.
"""
import json
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "py_modules"))
from advisor import learn  # noqa: E402

DEVICES = ("rog_ally_x", "steam_deck_lcd")
VARIANTS = ("bare", "dist", "history")
DEFAULT_W = {"rog_ally_x": 18, "steam_deck_lcd": 9}  # the device's Balanced default: a seed, not a measurement
EDITABLE = ("INI", "JSON", "Unreal", "Shortcut")
NOTHING = ("Empty", "Small", "Binary")


def _run(dv):
    r = subprocess.run([sys.executable, str(HERE / "clean_env.py"), *dv], capture_output=True, text=True,
                       timeout=300, cwd=HERE.parent)
    if r.returncode:
        raise RuntimeError(f"clean_env {dv} failed:\n{r.stderr[-3000:]}")
    return dv, json.loads(r.stdout)


with ThreadPoolExecutor(max_workers=3) as pool:
    R = dict(pool.map(_run, [(d, v) for d in DEVICES for v in VARIANTS]))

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


@known("U4", "with no Proton prefix, detection never looks at the game's install folder (_auto_detect)")
def native_game_found_without_prefix():
    for where, dev, var, run in every():
        c = run["Native"]
        assert c["native_direct_candidates"] >= 1, where  # the finder itself does see it
        assert c["detected"], (where, c)


@known("U4", "a template (DefaultSettings.ini) with more graphics keys than the game's settings.ini is chosen and "
            "written: nothing ranks template or default names down")
def decoy_files_are_never_written():
    for where, dev, var, run in every():
        c = run["Decoy"]
        assert c["decoys_untouched"], (where, c)
        assert c["file"].endswith("/settings.ini"), (where, c["file"])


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
        eq(res["research"]["marker_no_claude"], False, f"{dev}/{var}: marker, no Claude Code")
        eq(res["research"]["claude_no_marker"], False, f"{dev}/{var}: Claude Code alone")


@test
def research_needs_the_hidden_marker():
    """Characterisation, not a requirement: with Claude Code present, "Research" only appears with ia_local, a file
    the published zip doesn't ship. The README promises it with Claude Code alone. Decision pending (U3)."""
    for (dev, var), res in R.items():
        eq(res["research"]["claude_with_marker"], True, f"{dev}/{var}")


# ------------------------------------------------------------------ failures while writing

@test
def a_failed_write_leaves_the_file_as_it_was():
    for (dev, var), res in R.items():
        for case, r in res["partial"].items():
            assert not r["ok"] and r["file_identical"], (dev, var, case, r)


@known("02", "a failed write leaves a full 'optimize' backup behind; it takes a slot and the next restore targets it")
def a_failed_write_leaves_no_backup():
    for (dev, var), res in R.items():
        r = res["partial"]["game_folder_read_only"]
        eq(r["backups_after"], r["backups_before"], f"{dev}/{var}")


@known("02", "a write that can't happen raises PermissionError to the caller instead of returning an error result")
def a_failed_write_returns_a_result():
    for (dev, var), res in R.items():
        for case, r in res["partial"].items():
            assert r["raised"] is None and r["error"], (dev, var, case, r)


# ------------------------------------------------------------------ bundled adapters (dist and history)

@test
def editions_characterised():
    """Diablo IV: the Steam edition's adapter isn't verified (no write), the Battle.net shortcut's is; a shortcut
    with another id doesn't get the profile. Forza with no settings file offers its rows but can't write yet."""
    for (dev, var), res in R.items():
        if var == "bare":
            continue
        e = res["editions"]
        eq((e["2344520"]["can_apply"], e["2344520"]["apply_ok"], e["2344520"]["rows"]), (False, False, 28), "steam")
        eq((e["2446852746"]["can_apply"], e["2446852746"]["apply_ok"]), (True, True), "battle.net")
        eq((e["3100000098"]["profile"], e["3100000098"]["apply_ok"]), (None, False), "other shortcut id")
        eq((e["2483190"]["rows"], e["2483190"]["apply_ok"]), (22, False), "forza without file")


@known("U1", "Forza with no settings file says it can apply graphics, then the write fails")
def can_apply_means_the_file_exists():
    for (dev, var), res in R.items():
        if var != "bare":
            f = res["editions"]["2483190"]
            assert not f["can_apply"] or f["apply_ok"], (dev, var, f)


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


@known("01", "end to end: Battery with 15 W readable, two sessions at 55 of 60 FPS (GPU 60 %) lower the power limit")
def missed_target_never_saves_power_end_to_end():
    for (dev, var), res in R.items():
        w = res["sessions"]["power_after_two"]["watts"]
        assert w is None or w >= 15, (dev, var, res["sessions"]["power_after_two"])


@test
def a_mixed_session_is_recorded_but_not_learned():
    for (dev, var), res in R.items():
        s = res["sessions"]
        eq((s["mixed_recorded"], s["mixed_learned"]), (True, False), f"{dev}/{var}")


@known("U2", "a session is only recorded when the device reports APU watts (_close_session needs apu_n)")
def fps_recorded_without_watts():
    for (dev, var), res in R.items():
        assert res["sessions"]["no_watts_recorded"], (dev, var)


@known("U1/U2", "with nothing editable, the panel's 'optimized' and its FPS limit give no learning context: power "
                "can't be measured or learned without checkable graphics (_learn_context)")
def power_context_without_graphics():
    for (dev, var), res in R.items():
        assert res["sessions"]["empty_context"], (dev, var)


# ------------------------------------------------------------------ the plan's performance cases (learn.py, pure)

CTX = dict(limit=15, min_w=8, max_w=30, step_w=1, rows=[{"key": "shadows", "category": "shadows"}])


def kinds(fps, gpu, n, low=None):
    return [learn.classify({"fps": fps, "gpu": gpu, "w": 10, "low": low}, 60, 15, 30)] * n


@known("01", "55 of 60 FPS counts as reached (MISS = 90 %); with a GPU at 60 % two sessions in Battery go to 14 W")
def missed_target_never_saves_power():
    d = learn.decide(kinds(55, 60, 2), {**CTX, "priority": "bateria"})
    assert not (d and d["kind"] == "power" and d["watts"] < 15), d


@known("01", "three sessions at 55 of 60 FPS with a busy GPU settle the recommendation")
def missed_target_never_settles():
    d = learn.decide(kinds(55, 95, 3), {**CTX, "priority": "equilibrado"})
    assert not (d and d["kind"] == "settled"), d


@test
def one_session_decides_nothing():
    eq(learn.decide(kinds(53, 80, 1), {**CTX, "priority": "equilibrado"}), None, "53 FPS, GPU 80 %, one session")


@known("01", "two sessions at 53 FPS with the GPU at 80 % are called CPU-limited from the GPU reading alone")
def gpu_under_85_is_not_proof_of_cpu():
    d = learn.decide(kinds(53, 80, 2), {**CTX, "priority": "equilibrado"})
    assert not (d and d["kind"] == "cpu_limited"), d


@known("01", "lows are ignored: 60 FPS with repeated 28 FPS lows counts as room to spare and raises graphics")
def unstable_lows_never_spend_margin():
    d = learn.decide(kinds(60, 60, 2, low=28), {**CTX, "priority": "equilibrado"})
    assert not (d and (d["kind"] == "gfx" and d["steps"] > 0 or d["kind"] == "power" and d["watts"] < 15)), d


@known("01", "check_step judges reaching the target by the 6 % gain alone. Not reachable today (a step is only tried "
            "below 90 % of the target); it becomes real if block 01 raises MISS")
def reaching_the_target_is_a_pass():
    eq(learn.check_step(58, [60, 60]), "pass", "58 -> 60")


@test
def stable_sessions_settle_after_three():
    """59.9 FPS with 53.3 lows (docs/PLAN.md, Forza at 17 W): today 'settled' needs three sessions; there is no
    'verified' state yet (block 01 proposes one after two comparable sessions)."""
    k = kinds(59.9, 80, 3, low=53.3)
    eq(learn.decide(k[:2], {**CTX, "priority": "bateria"}), None, "two")
    eq(learn.decide(k, {**CTX, "priority": "bateria"}), {"kind": "settled"}, "three")


if __name__ == "__main__":
    failed = fixed = 0
    for fn, k in TESTS:
        try:
            fn()
        except Exception:
            if k:
                print(f"KNOWN {fn.__name__}  [{k[0]}] {k[1]}")
            else:
                failed += 1
                print(f"FAIL  {fn.__name__}")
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
