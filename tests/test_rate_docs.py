"""What both READMEs and docs/USER_JOURNEY.md say of the Steam Deck's refresh rate is what the backend does: a whole multiple of the FPS is asked for along with the FPS
limit, when there's one, and nobody promises that the screen will have it. The figures are worked out again by main.py's own code, with made-up consoles: no hardware, no
Steam.  Usage: python3 tests/test_rate_docs.py"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402

m, eq = h.m, h.eq
ROOT = Path(__file__).resolve().parents[1]
LCD, OLED = ({k: m.device.KNOWN[x][k] for k in ("max_hz", "refresh_min")} for x in ("steam_deck_lcd", "steam_deck_oled"))
TESTS: list = []


def test(f):
    TESTS.append(f)
    return f


def item(name: str, start: str) -> str:
    """That item of a list, whole: up to the next one."""
    text = (ROOT / name).read_text(encoding="utf-8")
    eq(text.count(start), 1, f"{name}: {start}")
    return re.sub(r"\s+", " ", re.split(r"\n(?=- |\d+\. |\n|#)", text[text.index(start):])[0])


def asked(fps: int, dev: dict) -> int:
    """The rate that goes to Steam with that limit."""
    was, m.device.detect = m.device.detect, lambda root=None: {**dev, "id": "made_up"}
    try:
        return m.Plugin._fps_want(1, fps)["refresh"]
    finally:
        m.device.detect = was


PUT = "If it's only put another way, put it so here too"
# Said as a fact: what the screen does, not what's asked of Steam
SURE = re.compile(r"refresh rate follows|rate follows the FPS|stays smooth|sets? it to|rate is set to|sigue a los FPS|para que el movimiento sea|la pantalla irá|screen will run", re.I)


@test
def the_readmes_say_whats_asked():
    said = {"README.md": ("- **Power and FPS limits**", ("only asks Steam for along with that FPS limit", "when the screen has one", "can be smooth", "isn't guaranteed")),
            "README.es.md": ("- **Límites de potencia y de FPS**", ("solo se la pide SweetSpot a Steam junto con ese límite de FPS", "cuando la pantalla lo tiene", "pueda ser fluido", "No está garantizado"))}
    figures = []
    for name, (start, has) in said.items():
        text = item(name, start)
        for x in has:
            assert x in text, f"{name}: it doesn't say {x!r}. {PUT}"
        figures.append([(int(a), int(b)) for a, b in re.findall(r"(\d+) FPS → (\d+) Hz", text)])
    eq(figures[0], figures[1], "the same figures in both")
    assert figures[0], "no figures"
    for fps, hz in figures[0]:
        eq([asked(fps, d) for d in (LCD, OLED)], [hz, hz], f"{fps} FPS, on both Steam Decks")


@test
def nobody_promises_it():
    for name, start in (("README.md", "- **Power and FPS limits**"), ("README.es.md", "- **Límites de potencia y de FPS**"), ("docs/USER_JOURNEY.md", "- **Smoothness.**"),
                        ("docs/USER_JOURNEY.md", "12. (Dec 17)")):
        found = SURE.search(item(name, start))
        assert not found, f"{name}: {found[0]!r}. It's asked of Steam: the screen may be at another one"


@test
def the_journeys_figures_are_the_codes():
    text = item("docs/USER_JOURNEY.md", "- **Smoothness.**")
    for dev, name in ((LCD, "Deck LCD"), (OLED, "OLED")):
        assert f"{name} {dev['refresh_min']}–{dev['max_hz']} Hz" in text, f"USER_JOURNEY.md, Smoothness: the {name}'s rates aren't {dev['refresh_min']}–{dev['max_hz']} Hz, or aren't found. {PUT}"
    want = f"47 FPS at {asked(47, LCD)} Hz, 25 at {asked(25, LCD)} Hz, 40 at {asked(40, OLED)} Hz on the OLED"
    assert want in text, f"USER_JOURNEY.md, Smoothness: what's asked for is {want!r}. {PUT}"
    none = [f for f in range(m.FPS_MIN, LCD["max_hz"] + 1) if m._even_refresh(f, LCD) is None]
    eq(none, list(range(none[0], none[-1] + 1)), "all in a row")
    assert f"(LCD {none[0]}–{none[-1]} FPS)" in text, f"USER_JOURNEY.md, Smoothness: the ones with no multiple are {none[0]}–{none[-1]}. {PUT}"
    eq([asked(f, LCD) for f in none], [LCD["max_hz"]] * len(none), "with none, the screen's top")
    twelve = item("docs/USER_JOURNEY.md", "12. (Dec 17)")
    eq([(int(f), int(z)) for f, z in re.findall(r"(\d+) FPS → (\d+) Hz", twelve)], [(25, asked(25, LCD)), (40, asked(40, OLED))], f"USER_JOURNEY.md, decision 12. {PUT}")


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", f.__name__, repr(e)[:700])
    print(f"\n{len(TESTS) - bad}/{len(TESTS)} passed")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
