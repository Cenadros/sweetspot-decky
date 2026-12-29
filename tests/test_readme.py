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
FEATURES, FIRST, GAMES, SHORTCUTS, DIAGNOSIS = 1, 2, 3, 4, 5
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


# What the panel says or does of the diagnosis: what shows that it does, and the words that each README tells it with. Both, or neither
COPY = "the copy button"
FACTS = {
    COPY: ("diag.copy", {"en": "", "es": ""}, {"en": "a second button, \"{copy}\"", "es": "un segundo botón, «{copy}»"}),
    "it replaces the clipboard's": ("diag.copy.idle", {"en": "replaces what's in the clipboard", "es": "sustituye lo que haya en el portapapeles"},
                                    {"en": "replaces what's in the clipboard", "es": "sustituye lo que haya en el portapapeles"}),
    "there may be no clipboard": ("diag.copy.missing", {"en": "can't be used", "es": "no se puede usar"}, {"en": "clipboard can't be used", "es": "portapapeles no se puede usar"}),
    "it may be denied": ("diag.copy.denied", {"en": "didn't allow it", "es": "no lo ha permitido"}, {"en": "doesn't allow it", "es": "no lo permite"}),
    "it may not be known": ("diag.copy.unsure", {"en": "can't be told whether it was copied", "es": "no se sabe si se ha copiado"},
                            {"en": "can't tell whether it was copied", "es": "no sabe si se ha copiado"}),
    "neither kept nor sent": ("diag.lead", {"en": "isn't kept nor sent", "es": "no se guarda ni se envía"}, {"en": "isn't kept in a file or sent", "es": "no se guarda en un archivo ni se envía"}),
}


def privacy(k: str) -> str:
    return one_line(next(x for x in sections(k) if x.startswith({"en": "Privacy", "es": "Privacidad"}[k])))


@test
def the_diagnosis_is_told_as_the_panel_has_it():
    """If the panel starts or stops doing any of it, both READMEs have to say so, in the diagnosis' own section and in Privacy."""
    ui = (ROOT / "src/diagnosisui.tsx").read_text(encoding="utf-8")
    # the button itself, that copies when it's pressed: not only its code or its words
    copies = bool(re.search(r'<DialogButton[^\n]*\.press\(\)\}>\{tk\("diag\.copy"\)\}</DialogButton>', ui))
    for k in TEXT:
        says, text = SAYS[k], one_line(sections(k)[DIAGNOSIS]).lower()
        eq("diag.copy" in says, copies, f"{k}: diag.copy is in the texts, and its button in src/diagnosisui.tsx, or neither. If the button is only written another way, look for it so here")
        for fact, (key, shown, told) in FACTS.items():
            there = key in says and shown[k] in says[key].lower()
            want = told[k].format(copy=says.get("diag.copy", "")).lower()
            eq(want in text, there, f"{k}, {fact}: the README's section has {want!r} if {key} has {shown[k]!r}, and only then. "
               "If one of them is only put another way, put it so in FACTS too")
        for where, words in (("Privacy", privacy(k)), ("Features", one_line(sections(k)[FEATURES]))):
            eq(bool(re.search(r"cop(?:y the diagnosis|y if you want)|copiar (?:diagnóstico|si quieres)", words, re.I)), copies, f"{k}, {where}: that it can be copied")
        eq(bool(re.search("clipboard|portapapeles", privacy(k))), copies, f"{k}, Privacy: where it's left")
        if copies:
            for where, words in (("the diagnosis", text), ("Privacy", privacy(k).lower())):
                assert not (no := re.search(r"no button|ningún botón|stays on your screen|se queda en tu pantalla|only a preview|solo una vista previa", words)), f"{k}, {where}: {no[0]!r}, and it can be copied"


@test
def the_outcomes_of_a_copy_are_these():
    """One more, and it has to be told in both READMEs."""
    found = re.search(r"export type Copy = ([^;]+);", (ROOT / "src/diagnosis.ts").read_text(encoding="utf-8"))
    assert found, "src/diagnosis.ts has no type Copy: if it's only called otherwise, look for it so here"
    kinds = set(re.findall(r'"(\w+)"', found[1]))
    # (refused: a damaged one, that the backend doesn't give)
    eq(kinds, {"idle", "copying", "copied", "missing", "denied", "unsure", "refused"}, "the outcomes of a copy: tell the new one in both READMEs, and add it here")


@test
def whose_a_shortcuts_data_are():
    """What may be another game's is left out, or it's counted: whichever the diagnosis does is what's told."""
    out = "unsure_owner" in diagnostics.LEFT
    for k, words, before in (("en", "may open another game by now is left out", "may still count the earlier game's data"),
                             ("es", "ahora puede abrir otro juego se deja fuera", "puede seguir contando en él los datos del juego anterior")):
        text = one_line(sections(k)[DIAGNOSIS]).replace("*", "")
        eq([words in text, before in text], [out, not out], f"{k}: the README has {words!r} if diagnostics.LEFT has unsure_owner, and {before!r} if not. "
           "If it's only put another way, put it so here too")
        assert not out or SAYS[k]["diag.left"].lower() in text.lower(), k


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
