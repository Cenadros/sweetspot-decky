"""The package a new player installs (U3): its contents, and the backend run from it instead of from the clone.

Stages what scripts/package.sh copies into a temporary folder (with a stand-in frontend bundle, so no build is needed),
audits it with tools/audit_package.py, and runs tests/clean_env.py against it. Never touches out/ (a pending Decky
install dialog may be reading it) and never downloads the Ludusavi index or its licence.

Plain script:  python3 tests/test_package.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import audit_package as A  # noqa: E402

TESTS = []
TMP = Path(tempfile.mkdtemp(prefix="sweetspot-pkg-"))


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def shipped() -> list:
    """What package.sh copies, read from the script itself so both stay in step."""
    line = next(ln for ln in (REPO / "scripts/package.sh").read_text().splitlines() if ln.startswith("cp -r "))
    return line.split('"$D/"')[0].split()[2:]


def stage(name: str, index: bool = True) -> Path:
    root = TMP / name
    d = root / "sweetspot"
    d.mkdir(parents=True)
    for item in shipped():
        src = REPO / item
        if item == "dist":
            (d / "dist").mkdir()
            (d / "dist/index.js").write_text("// stand-in for the frontend bundle\n")
        elif src.is_dir():
            shutil.copytree(src, d / item, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, d / item)
    data = d / "py_modules/advisor/data"
    if index:
        if not (data / "ludusavi.json.gz").exists():  # not in git: a small stand-in index
            import gzip
            with gzip.open(data / "ludusavi.json.gz", "wt") as f:
                json.dump({"steam": {}, "name": {}}, f)
        (data / "ludusavi-manifest.LICENSE").write_text("MIT (stand-in for the downloaded licence)\n")
    else:
        for f in ("ludusavi.json.gz", "ludusavi-manifest.LICENSE"):
            (data / f).unlink(missing_ok=True)
    return root


def zipped(root: Path) -> Path:
    return Path(shutil.make_archive(str(root) + "-zip", "zip", root, "sweetspot"))


@test
def package_sh_copies_what_the_plugin_needs():
    eq(sorted(shipped()), sorted(["dist", "main.py", "plugin.json", "package.json", "LICENSE", "profiles",
                                  "py_modules"]))
    sh = (REPO / "scripts/package.sh").read_text()
    assert "ludusavi-manifest.LICENSE" in sh and "audit_package.py" in sh, "licence and audit enforced"


@test
def clean_package_passes_the_audit():
    rep = A.audit(zipped(stage("good")))
    eq((rep["ok"], rep["errors"]), (True, []))
    eq(rep["profiles"], len(list((REPO / "profiles").glob("*.json"))))


@test
def without_the_index_it_still_ships_with_a_warning():
    rep = A.audit(stage("no-index", index=False))
    eq(rep["ok"], True)
    assert rep["warnings"] and "fewer games" in rep["warnings"][0], rep


@test
def audit_catches_what_must_not_ship():
    bad = {
        "ia_local": lambda d: (d / "ia_local").touch(),
        "consent": lambda d: (d / "research.json").write_text("{}"),
        "backup": lambda d: (d / "profiles/1.json.20261201-101010.bak").write_text("{}"),
        "pycache": lambda d: (d / "py_modules/__pycache__").mkdir() or (d / "py_modules/__pycache__/x.pyc").write_text(""),
        "draft": lambda d: (d / "profiles-draft").mkdir() or (d / "profiles-draft/1.json").write_text("{}"),
        "home": lambda d: (d / "main.py").write_text((d / "main.py").read_text() + "\n# /home/alice/games\n"),
        "steamid": lambda d: (d / "notes.txt").write_text("76561190123456789"),
        "email": lambda d: (d / "notes.txt").write_text("contact: someone@mail.test.org"),
        "index_licence": lambda d: (d / "py_modules/advisor/data/ludusavi-manifest.LICENSE").unlink(),
        "owner_claim": lambda d: _profile(d, lambda p: p.update(note="Verificado en tu Ally X")),
        "no_provenance": lambda d: _profile(d, lambda p: p.pop("provenance")),
        "ai_profile": lambda d: _profile(d, lambda p: p.update(research={"at": "x"})),
        "world_writable": lambda d: (d / "plugin.json").chmod(0o666),
        "link": lambda d: (d / "link").symlink_to("/etc/passwd"),
    }
    for name, spoil in bad.items():
        root = stage(f"bad-{name}")
        spoil(root / "sweetspot")
        rep = A.audit(root)
        assert not rep["ok"], f"{name} was not caught"


def _profile(d, change):
    f = sorted((d / "profiles").glob("*.json"))[0]
    p = json.loads(f.read_text())
    change(p)
    f.write_text(json.dumps(p))


@test
def unsafe_zip_entries_are_refused():
    z = TMP / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("sweetspot/main.py", "x")
        f.writestr("../outside.py", "x")
    rep = A.audit(z)
    assert any("unsafe entry" in e for e in rep["errors"]), rep


@test
def bundled_profiles_say_where_they_come_from():
    for f in sorted((REPO / "profiles").glob("*.json")):
        p = json.loads(f.read_text(encoding="utf-8"))
        prov = p.get("provenance") or {}
        eq(prov.get("source"), "bundled", f.name)
        assert "hardware" in prov.get("scope", []), f"{f.name}: values chosen for one device"
        eq(prov.get("device"), p.get("device"), f.name)
        eq("adapter_test" in prov["scope"], bool(p.get("adapter_verified") or p.get("checked") or p.get("menu_check")
                                                 or p.get("mapping_verified")), f.name)
        eq("edition" in prov["scope"], p["appid"] >= 0x80000000, f"{f.name}: a shortcut is one store's edition")
        assert not A.OWNER_CLAIM.search(json.dumps(p, ensure_ascii=False)), f.name


# The minute both runs save their sessions in (tests/clean_env.py). It was the wall clock's, and they failed now and then in CI: started together, one
# saved a session at 14:09 and the other at 14:10. To see it again, take it out of env below, run tests/clean_env.py rog_ally_x dist twice, a minute
# apart, and compare them: "evidence", "measure_view" and "trial_flow" differ, by the hour of their sessions.
MINUTE = "2031-05-06 07:08"


# Nor do they say how long the machine took (SWEETSPOT_TEST_LATE, in one of the two): on a slow one, trial_flow's "sid" said a reading less, "...|13|83"
# and not "...|14|84".
def _stable(x, key=None):
    """Without what's made up in each run: a trial's random ids and its timestamps. Nothing else: both runs share their minute (MINUTE)."""
    if isinstance(x, dict):
        return {k: _stable(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_stable(v, key) for v in x]
    if key in ("id", "trial") and isinstance(x, str):
        return key.upper()
    if key in ("expires", "created") and isinstance(x, (int, float)):
        return "TS"
    return x


def _saved_at(d: dict) -> dict:
    """When the sessions played in the run itself (not the made-up histories, that bring their dates) say they were saved, wherever they come out."""
    views = [v["trial"] for v in d["trial_flow"]["views"] if isinstance(v, dict) and v.get("trial")]
    return {"evidence": [d["evidence"]["comparison"]["trace"][k] for k in "ab"],
            **{f"measure_view.{k}": [r[1] for r in d["measure_view"][k]["rows"] if r[0] == "ses"] for k in ("no_profile", "shortcut")},
            **{f"trial_flow.{k}": [v[k]["at"] for v in views if (v.get(k) or {}).get("at")] for k in ("session_a", "session_b")},
            "trial_flow.result": [v["result"]["trace"][k] for v in views if v.get("result") for k in "ab"]}


def _norm(text: str) -> dict:
    d = json.loads(re.sub(r"/tmp/sweetspot-[\w-]+", "TMP", text))
    for k in ("trial_flow", "evidence"):
        d[k] = _stable(d.get(k))
    return d


@test
def installed_package_behaves_like_the_clone():
    """The backend imported from the staged package (not the clone): same answers, nothing reached outside."""
    pkg = stage("run") / "sweetspot"
    env = {**{k: v for k, v in os.environ.items() if k not in ("SWEETSPOT_PLUGIN_DIR", "SWEETSPOT_TEST_LATE")}, "SWEETSPOT_TEST_MINUTE": MINUTE}
    cmd = [sys.executable, str(REPO / "tests/clean_env.py"), "rog_ally_x", "dist"]
    procs = [subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True),
             subprocess.Popen(cmd, env={**env, "SWEETSPOT_PLUGIN_DIR": str(pkg), "SWEETSPOT_TEST_LATE": "1"}, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True)]
    outs = []
    for p in procs:
        o, e = p.communicate(timeout=600)
        assert p.returncode == 0, e[-2000:]
        for where, dates in _saved_at(json.loads(o)).items():
            eq([len(dates) > 0, set(dates)], [True, {MINUTE}], f"{where}: its sessions say the minute they were given")
        outs.append(_norm(o))
    clone, package = outs
    eq(package["blocked"], clone["blocked"], "no other process or connection")
    eq(package["install_info"]["ludusavi"]["licence"], True, "the package carries the index's licence")
    for d in (clone, package):  # the clone may lack the licence (it is downloaded when publishing)
        d["install_info"]["ludusavi"].pop("licence")
    diff = sorted(k for k in clone if clone[k] != package.get(k) and k != "index_entries")
    eq(diff, [], "sections that differ")


@test
def package_starts_without_the_index():
    pkg = stage("run-no-index", index=False) / "sweetspot"
    r = subprocess.run([sys.executable, str(REPO / "tests/clean_env.py"), "steam_deck_lcd", "dist"],
                       env={**os.environ, "SWEETSPOT_PLUGIN_DIR": str(pkg)}, capture_output=True, text=True,
                       timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    out = json.loads(r.stdout)
    eq(out["index_entries"], 0)
    assert all(c.get("research_available") is False for c in out["runs"][0].values())


if __name__ == "__main__":
    failed = 0
    try:
        for f in TESTS:
            try:
                f()
                print(f"ok    {f.__name__}")
            except Exception:
                failed += 1
                print(f"FAIL  {f.__name__}")
                traceback.print_exc()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    sys.exit(1 if failed else 0)
