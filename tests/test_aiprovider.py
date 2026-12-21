"""Optional AI research, without Decky: consent, providers and the Claude Code runner (py_modules/advisor/aiprovider.py,
research.py). A fake `claude` script in a temporary HOME stands in for Claude Code: no network, no real account.

Plain script:  python3 tests/test_aiprovider.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

# The machine running the tests may have Claude Code installed: never find it
_HOME = tempfile.mkdtemp(prefix="sweetspot-ai-home-")
os.environ["HOME"], os.environ["PATH"] = _HOME, "/usr/bin:/bin"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import aiprovider as A, research as R  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def tmp() -> Path:
    return Path(tempfile.mkdtemp(prefix="sweetspot-ai-"))


def fake_claude(home: Path, body: str) -> Path:
    exe = home / ".local/bin/claude"
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text("#!/bin/sh\n" + body)
    exe.chmod(0o755)
    return exe


@test
def off_by_default():
    d = tmp()
    st = A.state(A.load(d / "research.json"), str(d))
    eq((st["enabled"], st["experimental"], st["provider_available"], st["runs"]), (False, True, False, 0))
    eq(A.may_run({}, str(d)), "no_consent")


@test
def old_marker_is_only_noted():
    d = tmp()
    (d / "ia_local").touch()
    data = A.migrate(d / "research.json", d / "ia_local")
    eq((A.enabled(data), data["legacy_marker"]), (False, True))
    fake_claude(d, "exit 0\n")
    eq(A.may_run(data, str(d)), "no_consent", "with Claude Code installed too")
    eq(A.migrate(d / "research.json", d / "ia_local"), data, "noted once")
    eq(A.state(data, str(d))["legacy_notice"], True)
    eq(A.state(A.close_legacy_notice(d / "research.json"), str(d))["legacy_notice"], False, "closed by the player")
    A.grant(d / "r2.json", A.CONSENT_VERSION)
    data = A.load(d / "r2.json")
    data["legacy_marker"] = True
    eq(A.state(data, str(d))["legacy_notice"], False, "not once turned on")


@test
def consent_is_versioned_and_revocable():
    d, f = tmp(), None
    f = d / "research.json"
    for bad in (A.CONSENT_VERSION - 1, A.CONSENT_VERSION + 1):
        try:
            A.grant(f, bad)
            raise AssertionError("an older or unknown dialog was accepted")
        except ValueError as e:
            eq(str(e), "stale_consent")
    eq(f.exists(), False, "a refused consent stores nothing")
    A.grant(f, A.CONSENT_VERSION, now=lambda: 1000)
    eq(A.enabled(A.load(f)), True)
    data = A.load(f)
    data["consent_version"] = A.CONSENT_VERSION - 1  # the dialog changed since
    f.write_text(json.dumps(data))
    st = A.state(A.load(f), str(d))
    eq((st["enabled"], st["stale_consent"]), (False, True))
    A.grant(f, A.CONSENT_VERSION)
    A.revoke(f, now=lambda: 2000)
    eq((A.enabled(A.load(f)), A.load(f)["revoked_at"]), (False, 2000))
    try:
        A.grant(f, A.CONSENT_VERSION, pid="other")
        raise AssertionError("unknown provider accepted")
    except ValueError as e:
        eq(str(e), "unknown_provider")


@test
def no_provider_means_no_run():
    d = tmp()
    A.grant(d / "r.json", A.CONSENT_VERSION)
    eq(A.may_run(A.load(d / "r.json"), str(d)), "no_provider", "consent without Claude Code")
    fake_claude(d, "exit 0\n")
    eq(A.may_run(A.load(d / "r.json"), str(d)), None)


@test
def concurrent_writes_keep_the_file():
    d = tmp()
    f = d / "r.json"
    A.grant(f, A.CONSENT_VERSION)
    th = [threading.Thread(target=A.count_run, args=(f,)) for _ in range(20)]
    th += [threading.Thread(target=A.revoke, args=(f,))]
    for t in th:
        t.start()
    for t in th:
        t.join()
    eq((A.load(f)["runs"], A.enabled(A.load(f))), (20, False))
    eq([p.name for p in d.iterdir()], ["r.json"], "no temporary files left")


@test
def private_values_are_never_sent():
    vals = {"Video/sg.ShadowQuality": "3", "Video/DirectionalShadow": "2", "Video/bUseVSync": "False",
            "Video/ResolutionSizeX": "1280", "Video/Quality": "C:\\Users\\alice\\game", "Video/APIKey": "sk-abc123",
            "alice@example.invalid|Quality": "3", "bob@example.invalid|Quality": "2", "Video/PlayerName": "Ana",
            "Net/LastServerIP": "1", "Video/TextureQuality": "192.168.1.4", "Video/EffectsQuality": "hola mundo",
            "Video/FoliageQuality": "76561190000000000", "Video/FogQuality": "https://x", "Video/LodBias": "x" * 41,
            "Audio/Quality": "2", "C:\\Users\\alice|GraphicsQuality": "2", "Video/ReflectionQuality": "\"High\""}
    req, labels, removed = R.payload("Game", "Unreal", "ini", vals, {"id": "rog_ally_x"})
    eq(sorted(s["label"] for s in req["settings"]),
       ["DirectionalShadow", "ReflectionQuality", "ResolutionSizeX", "bUseVSync", "sg.ShadowQuality"])
    eq(removed, len(vals) - 5)
    prompt = R.prompt_for(req)
    for bad in ("alice", "bob", "example.invalid", "Users", "sk-abc", "Ana", "192.168", "hola", "7656119", "https",
                "Video/", "Audio"):
        assert bad not in prompt, bad
    eq(set(labels.values()) <= set(vals), True, "labels map back to the file's keys, kept apart from the request")


@test
def words_only_when_they_are_graphics_options():
    """Codex review of af8f6e8: a short word is free text unless it is a known graphics option or one a checked
    profile lists for that setting; numeric registry values are their own format, not an ID."""
    vals = {"Video/ShadowQuality": "Alice", "Video/TextureQuality": "High", "Video/EffectsQuality": "\"Epic\"",
            "Video/FogQuality": "Custom1", "Video/FoliageQuality": "very high", "Video/PostProcessQuality": "Bob"}
    req, _, removed = R.payload("G", None, "ini", vals, {"id": "x"}, known={"Video/FogQuality": {"Custom1"}})
    eq({s["label"]: s["value"] for s in req["settings"]},
       {"TextureQuality": "High", "EffectsQuality": "\"Epic\"", "FogQuality": "Custom1", "FoliageQuality": "very high"})
    prompt = R.prompt_for(req)
    assert "Alice" not in prompt and "Bob" not in prompt, prompt
    reg = {"HKCU\\Software\\X|Quality_h1": "dword:00000002", "HKCU\\Software\\X|Shadow_h2": "qword:0000000000000003",
           "HKCU\\Software\\X|Fsr_h3": "hex:41,6c,69,63,65", "HKCU\\Software\\X|Lod_h4": "dword:7656119"}
    req, _, _ = R.payload("G", None, "reg", reg, {"id": "x"})
    eq({s["label"]: s["value"] for s in req["settings"]}, {"Quality_h1": "dword:00000002",
                                                          "Shadow_h2": "qword:0000000000000003"},
       "registry numbers kept; byte lists (they can hold text) and malformed ones dropped")
    assert "dword:00000002" in R.prompt_for(req)


@test
def known_options_come_only_from_checked_profiles():
    """Codex review of 2119c3f: a value vouches for itself only with positive evidence (bundled, adapter checked,
    mapping checked in the game's menu). Every other profile falls back to the closed list."""
    files = [{"key": "Video/ShadowQuality", "value": "Alice", "options": {"Bob": "x"}}]
    checked = {"adapter_verified": True, "mapping_verified": "menu, 2026-12-14",
               "provenance": {"source": "bundled", "adapter_checked": True, "scope": ["hardware", "adapter_test"]},
               "presets": {"bateria": {"files": files}}}
    negatives = {
        "codex_case": {"adapter_verified": False, "presets": {"a": {"files": files}}},
        "discovered": {"capture": {"method": "auto"}, "_source": "auto", "presets": {"bateria": {"files": files}}},
        "captured": {**checked, "presets": {"bateria": {"files": files, "captured_at": "2026-12-20"}}},
        "learned": {**checked, "presets": {"bateria": {"files": files, "engine_auto": "Automático"}}},
        "ai": {**checked, "research": {"at": "x"}},
        "no_marks": {"adapter_verified": True, "presets": {"bateria": {"files": files}}},
        "no_menu_check": {k: v for k, v in checked.items() if k != "mapping_verified"},
        "not_bundled": {**checked, "provenance": {"source": "ai_research", "adapter_checked": True}},
        "adapter_unchecked": {**checked, "adapter_verified": False,
                              "provenance": {"source": "bundled", "adapter_checked": False}},
    }
    vals = {"Video/ShadowQuality": "Alice"}
    for name, prof in negatives.items():
        known = R.known_options(prof)
        req, _, _ = R.payload("G", None, "ini", vals, {"id": "x"}, known=known)
        assert "Alice" not in R.prompt_for(req), name
        eq(req["settings"], [], name)
    eq(R.known_options(checked), {"Video/ShadowQuality": {"Alice", "Bob"}})
    req, _, _ = R.payload("G", None, "ini", vals, {"id": "x"}, known=R.known_options(checked))
    assert "ShadowQuality = Alice" in R.prompt_for(req), "a checked profile's own option is sent"


@test
def bundled_profiles_that_vouch_for_values():
    """Only the shipped profiles whose mapping was checked in the menu qualify (the rest use the closed list)."""
    root = Path(__file__).resolve().parent.parent / "profiles"
    ok = sorted(f.stem for f in root.glob("*.json") if R.checked_profile(json.loads(f.read_text(encoding="utf-8"))))
    eq(ok, ["1817070", "2446852746", "2483190", "808910"], "adapter checked and mapping checked in the menu")
    for f in root.glob("*.json"):
        p = json.loads(f.read_text(encoding="utf-8"))
        eq(R.checked_profile(p), bool(p.get("adapter_verified") and (p.get("mapping_verified") or p.get("menu_check")
                                                                     or p.get("checked"))), f.name)


@test
def the_preview_is_all_of_it():
    vals = {f"Video/sg.Quality{i}": str(i) for i in range(30)}
    req, _, _ = R.payload("G", None, "ini", vals, {"id": "x"})
    eq(len(req["settings"]), 30, "no cut: the preview lists every setting that will be sent")


@test
def duplicate_names_are_numbered_not_prefixed():
    vals = {"Low/sg.ShadowQuality": "1", "High/sg.ShadowQuality": "3"}
    req, labels, _ = R.payload("G", None, "ini", vals, {"id": "x"})
    eq([s["label"] for s in req["settings"]], ["sg.ShadowQuality", "sg.ShadowQuality #2"])
    assert "Low/" not in R.prompt_for(req) and "High/" not in R.prompt_for(req)
    eq(labels, {"sg.ShadowQuality": "High/sg.ShadowQuality", "sg.ShadowQuality #2": "Low/sg.ShadowQuality"})


@test
def shortcut_names_lose_personal_text():
    eq(R.safe_name("My Game C:\\Users\\alice\\game.exe"), "My Game")
    eq(R.safe_name("Doom (alice@mail.org) 76561190000000000"), "Doom")
    eq(R.safe_name("/home/alice/game.sh"), None)
    eq(R.safe_name("Cyberpunk 2077"), "Cyberpunk 2077")


@test
def preview_and_request_are_the_same_data():
    vals = {"Video/sg.ShadowQuality": "3"}
    a, _, _ = R.payload("G", None, "ini", vals, {"id": "x"})
    b, _, _ = R.payload("G", None, "ini", dict(vals), {"id": "x"})
    eq(R.digest(a), R.digest(b))
    c, _, _ = R.payload("G", None, "ini", {"Video/sg.ShadowQuality": "2"}, {"id": "x"})
    assert R.digest(a) != R.digest(c), "a changed value changes the digest"


@test
def answers_only_about_what_was_sent():
    spec = {"file": "x.ini", "format": "ini", "keys": ["Video/sg.ShadowQuality", "Secret/sg.Other"]}
    values = {"Video/sg.ShadowQuality": "3", "Secret/sg.Other": "1"}
    data = {"presets": {"bateria": {"changes": [{"key": "sg.ShadowQuality", "value": "1"},
                                                {"key": "Secret/sg.Other", "value": "0"}]}}}
    prof, dropped = R.to_profile(1, "G", spec, values, data, {"sg.ShadowQuality": "Video/sg.ShadowQuality"})
    eq([f["key"] for f in prof["presets"]["bateria"]["files"]], ["Video/sg.ShadowQuality"])
    eq(dropped, 1, "a key it guessed but was never sent is dropped")


def _request():
    return R.payload("Game", "Unreal", "ini", {"Video/sg.ShadowQuality": "3"}, {"id": "rog_ally_x"})[0]


@test
def runner_uses_the_players_claude_offline():
    d = tmp()
    answer = {"is_error": False, "structured_output": {"confidence": "media", "presets": {}}}
    fake_claude(d, f"cat > \"$HOME/prompt.txt\"\necho '{json.dumps(answer)}'\n")
    out = R.run(_request(), str(d), A.Gate())
    eq(out, answer["structured_output"])
    prompt = (d / "prompt.txt").read_text()
    eq(prompt, R.prompt_for(_request()), "what reaches Claude Code is the request's prompt")
    assert "sg.ShadowQuality = 3" in prompt and str(d) not in prompt


@test
def stopped_gate_never_starts_the_process():
    d = tmp()
    fake_claude(d, "touch \"$HOME/started\"\n")
    g = A.Gate()
    g.stop()
    try:
        R.run(_request(), str(d), g)
        raise AssertionError("ran after stop")
    except A.Cancelled:
        pass
    eq((d / "started").exists(), False)


@test
def cancel_stops_the_process():
    d = tmp()
    fake_claude(d, "sleep 30\n")
    g = A.Gate()
    threading.Timer(0.5, g.stop).start()
    t0 = time.monotonic()
    try:
        R.run(_request(), str(d), g)
        raise AssertionError("no error after cancel")
    except RuntimeError:
        pass
    assert time.monotonic() - t0 < 5, "the process was not stopped"


@test
def gate_waits_for_a_start_in_progress():
    g, order = A.Gate(), []

    def slow_start():
        time.sleep(0.3)
        order.append("started")
    th = threading.Thread(target=g.unless_stopped, args=(slow_start,))
    th.start()
    time.sleep(0.05)
    g.stop()
    order.append("stop returned")
    th.join()
    eq(order, ["started", "stop returned"], "stop() returns only after a start that had begun")


@test
def proposal_is_never_a_checked_adapter():
    spec = {"file": "x.ini", "format": "ini", "keys": ["sg.ShadowQuality"]}
    data = {"confidence": "alta", "sources": ["https://a", "ftp://b"],
            "presets": {"bateria": {"changes": [{"key": "sg.ShadowQuality", "value": "1"},
                                                {"key": "sg.ShadowQuality", "value": "low"},
                                                {"key": "Other", "value": "1"}]}}}
    prof, dropped = R.to_profile(1, "Game", spec, {"sg.ShadowQuality": "3"}, data)  # without labels: older callers
    eq((prof["adapter_verified"], prof["provenance"]["source"], prof["provenance"]["checked"]),
       (False, "ai_research", False))
    eq((dropped, len(prof["presets"]["bateria"]["files"])), (2, 1), "other keys and other types are dropped")
    eq(prof["sources"], ["https://a"])


@test
def provider_errors_say_what_to_do():
    for msg, code in (("Invalid API key · Please run /login", "not_signed_in"), ("Claude AI usage limit reached", "quota"),
                      ("API Error: Connection error. getaddrinfo ENOTFOUND", "offline"), ("segfault", "provider_error"),
                      ("", "provider_error")):
        eq(A.classify_error(msg), code, msg)


@test
def module_has_no_network_or_decky():
    src = (Path(A.__file__)).read_text()
    for bad in ("import decky", "urllib", "socket", "http.client", "subprocess"):
        assert bad not in src, bad


if __name__ == "__main__":
    os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)
    failed = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    sys.exit(1 if failed else 0)
