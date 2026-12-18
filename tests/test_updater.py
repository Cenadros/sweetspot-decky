"""In-plugin updates (py_modules/advisor/updater.py).

Plain script (no pytest needed):  python3 tests/test_updater.py
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import updater  # noqa: E402

TESTS = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def rel(tag, body="", pre=False, assets=True, draft=False):
    d = updater.DOWNLOADS + tag
    a = [{"name": "sweetspot.zip", "browser_download_url": f"{d}/sweetspot.zip"},
         {"name": "sweetspot.zip.sha256", "browser_download_url": f"{d}/sweetspot.zip.sha256"}]
    return {"tag_name": tag, "prerelease": pre, "draft": draft, "assets": a if assets else [],
            "published_at": "2026-12-20T10:00:00Z", "html_url": f"{updater.PAGES}releases/tag/{tag}", "body": body}


@test
def versions_order_like_semver():
    order = ["0.1.0-beta.1", "0.1.0-beta.2", "0.1.0", "0.1.1-dev.3", "0.1.1-dev.12", "0.1.1", "0.2.0", "1.0.0"]
    for a, b in zip(order, order[1:]):
        assert updater.newer_than(b, a), (b, a)
        assert not updater.newer_than(a, b), (a, b)
    assert not updater.newer_than("0.2.0", "0.2.0")
    assert not updater.newer_than("garbage", "0.1.0")
    assert updater.is_test_build("0.1.1-dev.3") and not updater.is_test_build("v0.1.1")


@test
def only_newer_stable_releases_with_a_zip():
    rs = [rel("v0.1.0"), rel("v0.3.0"), rel("v0.2.0"), rel("v0.4.0-beta.1", pre=True), rel("v0.5.0", assets=False),
          rel("v0.6.0", draft=True)]
    eq([r["version"] for r in updater.pending(rs, "0.1.0")], ["0.3.0", "0.2.0"])
    eq([r["version"] for r in updater.pending(rs, "0.3.1-dev.4")], [], "a test build only sees higher releases")
    eq([r["version"] for r in updater.pending(rs, "0.2.1-dev.4")], ["0.3.0"])


@test
def malformed_or_foreign_releases_are_skipped():
    good = rel("v0.3.0")
    foreign = rel("v0.4.0")
    foreign["assets"][0]["browser_download_url"] = "https://evil.example/sweetspot.zip"
    local = rel("v0.5.0")
    for a in local["assets"]:
        a["browser_download_url"] = "file:///etc/passwd"
    odd = dict(rel("v0.6.0"), html_url="javascript:alert(1)")
    got = updater.pending([1, {"tag_name": 5}, None, foreign, local, odd, good], "0.1.0")
    eq([r["version"] for r in got], ["0.6.0", "0.3.0"])
    eq(got[0]["url"], updater.PAGES + "releases", "a page outside the repository is replaced")
    try:
        updater.pending({"message": "API rate limit exceeded"}, "0.1.0")
        raise AssertionError("an error payload must be reported, not read as no releases")
    except ValueError:
        pass


@test
def notes_split_by_language_with_important_items():
    body = ("### What's new\r\n\r\n- **Important:** tables are recalculated.\r\n- Measure shows the\r\n  session.\r\n"
            "\r\n### Novedades\r\n\r\n- **Importante:** las tablas se recalculan.\r\n- Medir muestra la partida.\r\n")
    n = updater.split_notes(body)
    eq(n["en"], ["Measure shows the session."])
    eq(n["es"], ["Medir muestra la partida."])
    eq(n["important"], {"en": ["tables are recalculated."], "es": ["las tablas se recalculan."]})
    eq(updater.split_notes("Just a line\n- and an item")["en"], ["Just a line", "and an item"], "unexpected shape")


@test
def the_real_changelog_section_parses():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import release_notes
    secs = release_notes.sections((Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text())
    body = next((b for v, b in secs.items() if b), "")
    n = updater.split_notes(body)
    assert n["en"] and len(n["en"]) + len(n["important"]["en"]) == len(n["es"]) + len(n["important"]["es"]), n


@test
def sha_files():
    h = "a" * 64
    eq(updater.parse_sha(f"{h}  sweetspot.zip\n"), h)
    eq(updater.parse_sha("nope"), None)


def run():
    ok = 0
    for f in TESTS:
        try:
            f()
            print(f"ok    {f.__name__}")
            ok += 1
        except Exception:
            print(f"FAIL  {f.__name__}")
            traceback.print_exc()
    print(f"\n{ok}/{len(TESTS)} passed")
    sys.exit(0 if ok == len(TESTS) else 1)


if __name__ == "__main__":
    run()
