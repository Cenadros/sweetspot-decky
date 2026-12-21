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
    vals = {"sg.ShadowQuality": "3", "DirectionalShadow": "2", "PowerSave": "1", "bUseVSync": "False",
            "PlayerName": "Ana", "LastServerIP": "1", "Steam_Id": "5", "UserId": "1", "SavePath": "x",
            "Lan": "192.168.1.4", "Quality": "a@b.c", "Res": "C:/Users/x", "Big": "76561190000000000",
            "Guid": "1234abcd-12ab-34cd", "Link": "https://x", "Long": "x" * 61}
    eq(sorted(R.safe_values(vals)), ["DirectionalShadow", "PowerSave", "bUseVSync", "sg.ShadowQuality"])


@test
def runner_uses_the_players_claude_offline():
    d = tmp()
    answer = {"is_error": False, "structured_output": {"confidence": "media", "presets": {}}}
    fake_claude(d, f"cat > \"$HOME/prompt.txt\"\necho '{json.dumps(answer)}'\n")
    out = R.run("Game", "Unreal", "ini", {"sg.ShadowQuality": "3"}, str(d))
    eq(out, answer["structured_output"])
    prompt = (d / "prompt.txt").read_text()
    assert "sg.ShadowQuality = 3" in prompt and str(d) not in prompt, "the prompt holds the settings, not paths"


@test
def cancel_stops_the_process():
    d = tmp()
    fake_claude(d, "sleep 30\n")
    stop = threading.Event()
    threading.Timer(0.5, stop.set).start()
    t0 = time.monotonic()
    try:
        R.run("Game", None, "ini", {"a": "1"}, str(d), cancel=stop)
        raise AssertionError("no error after cancel")
    except RuntimeError:
        pass
    assert time.monotonic() - t0 < 5, "the process was not stopped"


@test
def proposal_is_never_a_checked_adapter():
    spec = {"file": "x.ini", "format": "ini", "keys": ["sg.ShadowQuality"]}
    data = {"confidence": "alta", "sources": ["https://a", "ftp://b"],
            "presets": {"bateria": {"changes": [{"key": "sg.ShadowQuality", "value": "1"},
                                                {"key": "sg.ShadowQuality", "value": "low"},
                                                {"key": "Other", "value": "1"}]}}}
    prof, dropped = R.to_profile(1, "Game", spec, {"sg.ShadowQuality": "3"}, data)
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
