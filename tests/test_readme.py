"""README.md and README.es.md say the same, and what the panel says: the same sections, links that lead somewhere, and each label with the very words of
its language. Only reads the repository: no network, nothing of the console.  Usage: python3 tests/test_readme.py"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
from advisor import capabilities, diagnostics  # noqa: E402

TEXT = {"en": (ROOT / "README.md").read_text(encoding="utf-8"), "es": (ROOT / "README.es.md").read_text(encoding="utf-8")}
SAYS = {k: {m[1]: json.loads(m[2]) for m in re.finditer(r'^\s*"([^"]+)":\s*("(?:[^"\\]|\\.)*"),?\s*$', (ROOT / f"src/i18n/{k}.ts").read_text(encoding="utf-8"), re.M)} for k in TEXT}
QUOTES = {"en": ('"', '"'), "es": ("«", "»")}
# the sections this checks word by word, by their place among the "##" ones
FIRST, GAMES, SHORTCUTS, DIAGNOSIS = 2, 3, 4, 5
TESTS: list = []


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, what=""):
    assert a == b, f"{what}: {a!r} != {b!r}"


def plain(text: str) -> str:
    """Without its code blocks, where a # or a quote is something else."""
    return re.sub(r"^ *```.*?^ *```", "", text, flags=re.S | re.M)


def sections(lang: str) -> list:
    return re.split(r"^## ", plain(TEXT[lang]), flags=re.M)[1:]


def anchor(title: str) -> str:
    """GitHub's, for a heading."""
    return re.sub(r"[^\w\- ]", "", title.strip().lower()).replace(" ", "-")


def links(text: str) -> list:
    return re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|href)="([^"]+)"', text)


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text)


@test
def both_have_the_same_sections():
    shape = {k: [re.match(r"#+", x)[0] for x in re.findall(r"^#+ .*", plain(t), re.M)] for k, t in TEXT.items()}
    eq(shape["en"], shape["es"])
    for a, b in zip(sections("en"), sections("es")):
        what = a.splitlines()[0]
        for name, mark in (("bullets", r"^\s*- "), ("rows", r"^\|"), ("steps", r"^\d+\. "), ("pictures", r"<img ")):
            eq(len(re.findall(mark, a, re.M)), len(re.findall(mark, b, re.M)), f"{what}: {name}")


@test
def the_index_is_the_sections():
    for k in TEXT:
        first, *rest = sections(k)
        eq(re.findall(r"^- \[(.+?)\]\(#(.+?)\)$", first, re.M), [(x.splitlines()[0], anchor(x.splitlines()[0])) for x in rest], k)


@test
def every_link_of_its_own_leads_somewhere():
    for k, t in TEXT.items():
        here = {anchor(re.sub(r"^#+ ", "", x)) for x in re.findall(r"^#+ .*", plain(t), re.M)}
        own = [x for x in links(t) if not re.match(r"https?://", x)]
        assert len(own) > 20, own
        for x in own:
            path, _, at = x.partition("#")
            assert (ROOT / path).exists() if path else at in here, f"{k}: {x}"


@test
def both_lead_to_the_same_places():
    def out(k):
        return sorted(re.sub(r"\?label=.*", "", x).replace("README.es.md", "README.md") for x in links(TEXT[k]) if x.startswith("http"))
    eq(out("en"), out("es"))


@test
def what_it_says_in_quotes_is_on_the_screen():
    """In the new sections, all that's between quotes is a text of the panel's, in that language, and the same one in both."""
    names = {k: {} for k in TEXT}
    for k in TEXT:
        for key, x in SAYS[k].items():
            names[k].setdefault(x.rstrip(".").lower(), set()).add(key)
            # "{fps} FPS (automatic)", "{w} W, an estimate.": what comes after the figures
            for bit in re.split(r"\{\w+\}(?: FPS| W,)?", x)[1:]:
                names[k].setdefault(bit.strip(" .").lower(), set()).add(key)
    said = {}
    for k, (a, b) in QUOTES.items():
        for n in (FIRST, GAMES, SHORTCUTS, DIAGNOSIS):
            found = [x for x in re.findall(f"{a}([^{a}{b}]+){b}", one_line(sections(k)[n])) if x != "SweetSpot"]
            for x in found:
                assert x.lower() in names[k], f"{k}: nothing on the screen says {x!r}"
            said.setdefault(n, []).append([names[k][x.lower()] for x in found])
    for n, (en, es) in said.items():
        eq(len(en), len(es), sections("en")[n].splitlines()[0])
        for keys in en:
            assert any(keys & other for other in es), f"{keys} isn't in the Spanish one"
    assert sum(len(x[0]) for x in said.values()) > 12, "it looked at nothing"


@test
def the_summarys_lines_and_the_datas():
    for k in TEXT:
        text = one_line(sections(k)[FIRST])
        at = [text.find(f"- **{SAYS[k][x]}**") for x in ("fs.goal", "fs.state", "fs.next", "fs.why")]
        assert -1 not in at and at == sorted(at), (k, at)
        for x in ("fs.measured", "fs.age", "fs.source", "fs.watts"):
            assert f"**{SAYS[k][x]}**" in text, (k, SAYS[k][x])


@test
def every_state_is_explained():
    """All there are, and the one of a game that nothing can be told of now; none that there isn't."""
    keys = [f"caps.state.{x}" for x in capabilities.STATES] + ["list.unchecked"]
    order = {}
    for k in TEXT:
        rows = [x for row in re.findall(r"^\| (\*\*.+?) \|", sections(k)[GAMES], re.M) for x in re.findall(r"\*\*(.+?)\*\*", row)]
        eq(sorted(rows), sorted(SAYS[k][x] for x in keys), k)
        order[k] = [next(x for x in keys if SAYS[k][x] == r) for r in rows]
    eq(order["en"], order["es"])


@test
def the_figures_are_the_codes():
    for k in TEXT:
        text = one_line(sections(k)[DIAGNOSIS])
        eq([str(diagnostics.MAX_ROWS) in text, bool(re.search(rf"(fewer than|menos de) {diagnostics.ENOUGH} ", text))], [True, True], k)


def notes(k: str) -> str | None:
    """The note at the top about what isn't published yet. None: there's nothing to tell apart, and it was taken out."""
    found = re.search(r"^> \[!NOTE\]\n((?:>.*\n)+)", TEXT[k], re.M)
    return found and " ".join(x[1:].strip() for x in found[1].splitlines())


@test
def whats_published_is_told_from_whats_here():
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    published = re.search(r"^## \[(\d+\.\d+\.\d+)\]", log, re.M)[1]
    # (these words are the changelog's: if they're put another way there, here too)
    waiting = "Optimize opens with a summary" in one_line(log[:re.search(r"^## \[\d", log, re.M).start()])
    eq([notes(k) is not None for k in TEXT], [waiting, waiting], "the note is there, in both, while the summary isn't published, and not after (docs/RELEASING.md)")
    if not waiting:
        return
    for k, page in (("en", "README.md"), ("es", "README.es.md")):
        note = notes(k)
        eq(re.findall(r"\*\*(\d+\.\d+\.\d+)\*\*", note), [published], f"{k}: the note at the top is of another version (docs/RELEASING.md)")
        assert f"/blob/v{published}/{page}" in note and "Unreleased" in note, k


@test
def nothings_promised_of_the_diagnosis():
    for k in TEXT:
        text = one_line(sections(k)[DIAGNOSIS])
        assert not re.search(r"export|\bsoon\b|pronto|próxim|upcoming|futur|will be able|podrás", text, re.I), k


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, type(e).__name__, str(e)[:700])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
