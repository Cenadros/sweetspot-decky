"""A setting by itself that the game writes: Optimize takes no step of it, and leaving it out is no reason for more power nor fewer FPS, unless its file says it's at its lowest (docs/design/b06/APPLIED.md).
Made-up games in a folder of the run's own; the power is only what's proposed, nothing's applied.  Usage: python3 tests/test_game_writes.py"""
import contextlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from origin_bench import entries, m  # noqa: E402
from test_group_step import THEN, before, two_and_one, wrote  # noqa: E402
from test_origin_real import GOAL, HERE, POWER, S, SHORT, SPARE, STEADY, eq, game, go, limit as limit_  # noqa: E402
from test_raise_applied import LOW, by_the_game, own  # noqa: E402
from test_session_ids import R, T  # noqa: E402

from advisor import optimal  # noqa: E402

TESTS = []
NOTHING = {"watts": None, "gfx": None, "note": None, "fps": None, "said": [], "check": None}


def test(f):
    TESTS.append(f)
    return f


def then(old=True):
    """The plugin as it was, in memory: the negative control"""
    return before(THEN, as_a_whole=True) if old else contextlib.nullcontext()


def says(a) -> dict:
    e = (entries(a) or {}).get(HERE) or {}
    n = e.get("note") or {}
    return {"watts": e.get("watts"), "gfx": e.get("gfx") or None, "note": n.get("kind"), "fps": n.get("fps"), "said": [k for k in ("cpu_limited", "checked") if e.get(k)], "check": (e.get("check") or {}).get("key")}


def put(a, v, k=S):
    """The game writes it"""
    f, name = B.file_of(a), k.rpartition("/")[2]
    t, n = re.subn(rf"(?m)^{name}=.*$", f"{name}={v}", f.read_text())
    eq(n, 1)
    f.write_text(t)


def its(writes="3", there="3", r="0", watts=None, make=game):
    """S is the game's: Optimize would write one thing, and the file has another. R is Optimize's"""
    a = make(((S, writes), (R, r)))
    if watts:
        limit_(a, watts)
    go(a, "optimize")
    by_the_game(a, S)
    put(a, there)
    return a


def profile(a, change):
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    change(d["presets"][GOAL]["files"])
    f.write_text(json.dumps(d))


@test
def whats_known_to_be_the_lowest():
    """shift() leaves as it is what it doesn't know how to lower, and that's no lowest"""
    scale, words, toggle = {"kind": "scale", "order": ["0", "1", "2"]}, {"kind": "words"}, {"kind": "toggle"}
    for sc, v, known in ((scale, "0", True), (scale, 0, True), (scale, "0.0", True), (scale, '"0"', True), (scale, "1", False), (scale, "7", False), (scale, "", False), (scale, None, False), (scale, "nan", False), ({"kind": "scale", "order": []}, "0", False),
                         (words, "Low", True), (words, "Very Low", True), (words, "Medium", False), (words, "Custom", False), (toggle, "False", True), (toggle, False, True), (toggle, "0", True), (toggle, "True", False), (toggle, "maybe", False),
                         (None, "0", False), ({}, "0", False), ({"kind": "other"}, "0", False)):
        eq(optimal.least(sc, v), known, (sc, v))
        if known:
            eq(m._same_value(optimal.shift(sc, v, -1), v), True, (sc, v))


@test
def it_could_go_down():
    """At 3 in the file, whatever Optimize would write, with the rest at its lowest: nothing's lowered, learned nor offered, with room in the watts or without. AS IT WAS: a word of a step that never was, or the watts by what Optimize would write"""
    for writes, watts, was in (("3", None, {"note": "cause_pending", "said": ["cpu_limited"]}), ("0", None, {"watts": 19}), ("3", 35, {"note": "cause_pending", "said": ["cpu_limited"]}), ("0", 35, {"note": "cant_reach"})):
        for old in (True, False):
            a = its(writes, watts=watts)
            with then(old):
                go(a, *[SHORT] * 2, "optimize", *[SHORT] * 2)
            x = says(a)
            if old:
                eq({k: x[k] for k in was}, was, (writes, watts))
            else:
                eq([x, wrote(a)], [NOTHING, ("3", "0")], (writes, watts))


@test
def its_at_its_lowest():
    """0 in the file: there's nothing in it to lower, whatever Optimize would write, and it's the watts, or that it can't"""
    for writes in ("0", "3"):
        a = its(writes, "0")
        go(a, SHORT, SHORT)
        eq(says(a), {**NOTHING, "watts": 17}, writes)
        a = its(writes, "0", watts=35)
        go(a, SHORT, SHORT)
        x = says(a)
        eq([x["note"], bool(x["fps"]), x["watts"], x["said"]], ["cant_reach", True, None, []], writes)


@test
def the_lower_target_on_offer_is_only_the_next_stop():
    """24 FPS of 60, whoever reads them: 45 is offered, and nobody has seen it held (how it's told: tests/frontend/panel_state.test.ts)"""
    for source in ("gamescope", "panel"):
        a = its("0", "0", watts=35)
        go(a, *[(0.4, 97, 10.0)] * 2, during=lambda ses: ses.update(fps=[[*x[:4], source, *x[5:]] for x in ses["fps"]]))
        note = entries(a)[HERE]["note"]
        eq([note[k] for k in ("kind", "avg", "target", "fps")], ["cant_reach", 24, 60, 45], source)


@test
def the_fps_it_notes_are_the_later_sessions():
    """24 and 36 FPS, either way round: not both's average; and one played after them, that decides nothing by itself, doesn't change it"""
    for kind, gpu, watts in (("cant_reach", 97, 35), ("cause_pending", 75, None)):
        for one, two in ((0.4, 0.6), (0.6, 0.4)):
            a = its("0", "0", watts=watts)
            go(a, (one, gpu, 10.0), (two, gpu, 10.0))
            was = entries(a)[HERE]["note"]
            eq([was["kind"], was["avg"]], [kind, round(60 * two)])
            go(a, (0.5, gpu, 10.0))
            eq(entries(a)[HERE]["note"], was)


def options(*entries, group="/graphics"):
    return {"group_name": group, "options": [{"name": n, "value": v} for n, v in entries]}


# format: (key, [texts that say 0 of it and nothing else], [texts of which it isn't known, though most getters give 0])
SAYS = {
    "ini": ("V/S", ["[V]\nS=0\n", "[V]\nS=0\n[W]\nS=3\n", "[V]\n;S=3\nS = 0\n", "[V]\nS=0\n[W] ; other\nT=3\n", "[V]\nS=0\nP=Mods/*\n"],
            ["[V]\nS=0\nS=3\n", "[V]\nS=3\nS=0\n", "[V]\nS=0\n[W]\n[V]\ns=3\n", "[V]\nS=0\n[ v ]\nS=3\n", "[V]\n;S=0\n", "[V]\n[W] ; other\nS=0\n", "[V]\n/*\nS=0\n*/\n", "[W]\nS=0\n", "[V]\nT=1 /* old\nS=0\n*/\n", "\ufeff[V]\nS=3\n[V]\nS=0\n", "[V]\nS=0\n[V] ; other\nS=3\n"]),
    "kv": ("S", ["S 0\nT 1\n", "S=0\n#S=3\n"], ["S 0\nS 3\n", "S 0\ns 3\n", "/*\nS 0\n*/\n", "# S 0\n", "T 1 /* old\nS 0\n*/\n", "S 0\nseta S 3\n", "S 0\nT S\n", "S 0\nT 1 // S\n", "\ufeffS 3\nS 0\n"]),
    "vdf": ("S", ['"g"\n{\n"S" "0"\n}\n', '"S" "0" // the least\n// "S" "3"\n'], ['"S" "0"\n"s" "3"\n', '"S" "0"\n"g" { "S" "3" }\n', '// "S" "0"\n', '"S" "0"\nS 3\n', '"S" "0"\n"S"\n"3"\n', '"S" "0" [$X360]\n', '"T" "1" /* old\n"S" "0"\n*/\n']),
    "json": ("a.S", ['{"a": {"S": 0}, "S": 3}', '{"a": {"S": 0, "name": "x", "value": 3}}', '{"a": {"S": 0}, "b": {"S": 3}, "b": {}}'],
             ['{"a": {"S": 0, "S": 3}}', '{"a": {"S": 3, "S": 0}}', '{"a": {"S": 0}, "a": {"S": 3}}', '{"a":{},"a":{"S":0}}', '{"a":{"S":0},"A":{}}', '{"a": {"S": 0, "s": 3}}', '{"a": {"S": [0]}}', '{"a": [{"S": 0}]}', '{"a": {"S": 0}']),
    "options": ("/graphics|S", [json.dumps({"data": [options(("S", 0), ("T", 3)), options(("S", 3), group="/video")]})],
                [json.dumps({"data": x}) for x in ([options(("S", 0), ("S", 3))], [options(("S", 0)), options(("s", 3))], [options(("T", 0))])]
                + [json.dumps({"data": [options(("S", 0))]}).replace(a, b) for a, b in (('"value": 0', '"value": 3, "value": 0'), ('"name": "S"', '"name": "T", "name": "S"'), ('"group_name"', '"group_name": "/x", "group_name"'), ('"options"', '"options": [], "options"'), ('{"data"', '{"data": [], "data"'))]),
    "xml_elem": ("S", ["<root><S>0</S></root>", "<?xml version='1.0'?>\n<root><T a='>'>3</T><S>0</S><!-- <S>3</S> --></root>", "<root><S>0</S><![CDATA[<S>3</S>]]></root>"],
                 ["<root><!-- <S>0</S> --></root>", "<root><!-- <S>0</S> --><S>3</S></root>", "<root><!-- <S>3</S> --><S>0</S></root>", "<root><S>0</S><S><![CDATA[3]]></S></root>", "<root><S>0</S><S a='1'>3</S></root>", "<root><S>0</S><A><S>3</S></A></root>", "<root><S>0</S><x:S>3</x:S></root>", "<root><S>0</S><s>3</s></root>", "<root><S>0</S><S/></root>",
                  "<root><![CDATA[<S>0</S>]]></root>", "<root><?x <S>0</S> ?></root>", "<root><S>0</S>", "<root><S>0</S></rot>", "<S>0</S><T>1</T>", '<!DOCTYPE root [<!ENTITY e SYSTEM "file:///nowhere">]><root><S>0</S>&e;</root>', "<!DOCTYPE root><root><S>0</S></root>", "<root><S>0</S><!-- </root>", "<root a='1' a='2'><S>0</S></root>", "3<root><S>0</S></root>"]),
    "xml_attr": ("option@value", ['<root><option value="0"/></root>', '<root><option value="0"/><!-- <option value="3"/> --><other value="3"/></root>', '<root><option id="X"/><option value="0"></option></root>'],
                 ["<root><option value=\"0\"/><option value='3'/></root>", "<root><option value='3'/><option value=\"0\"/></root>", '<root><!-- <option value="0"/> --></root>', '<root><option value="0"/><option value="3"/></root>', '<root><option id="X" value="0"/><option value="3"/></root>', '<root><option my-value="0"/></root>',
                  '<root><option value="0" Value="3"/></root>', '<root><option value="0" value="3"/></root>', '<root><option value="0" isDynamic="1" dynamicValue="3"/></root>', '<root><option value="0" isDynamic="true" dynamicValue="3"/></root>', '<root><option value="0" isDynamic="1" ISDYNAMIC="0" dynamicValue="3"/></root>', '<root><option value="0"/>', '<root><![CDATA[<option value="0"/>]]></root>', '<!DOCTYPE root [<!ATTLIST option value CDATA "3">]><root><option value="0"/><option/></root>']),
    "xml_attr ": ("option[id=X]@value", ['<root><option id="X" value="0"/><option id="Y" value="3"/><option value="3"/></root>', '<root><option id="X" value="0"/><option id="A &amp; B" value="3"/></root>'],
                  ['<root><option id="X" value="0"/><option id="X" value="3"/></root>', "<root><option id=\"X\" value=\"0\"/><option value='3' id='X'/></root>", '<root><option id="X" value="0"/><option id="&#88;" value="3"/></root>']),
    "xml_attr   ": ("option[id=A &amp; B]@value", ['<root><option id="A &amp; B" value="0"/><option id="A" value="3"/></root>'], ['<root><option id="A &amp; B" value="0"/><option id="A &#38; B" value="3"/></root>']),
    "xml_attr  ": ("option[id=X]@dynamicValue", ['<root><option id="X" value="3" isDynamic="1" dynamicValue="0"/></root>'], ['<root><option id="X" value="3" isDynamic="0" dynamicValue="0"/></root>']),
    "reg": ("Software\\\\G|S", ['[Software\\\\G] 12\n"S"="0"\n[Software\\\\H]\n"S"="3"\n'], ['[Software\\\\G] 12\n"S"="0"\n"s"="3"\n', '[Software\\\\G] 12\n"S"="3"\n[Software\\\\G] 13\n"S"="0"\n', '[Software\\\\G] 12\n[Software\\\\H] x\n"S"="0"\n']),
}


def as_a_file(fmt, key, text) -> bool:
    """_all_least with that as the game's own file, only in memory"""
    real, m._own_text = m._own_text, lambda *x, **k: text
    try:
        e = {"file": "f", "format": fmt.strip(), "key": key, "value": "3"}
        return m._all_least(1, [(e, key)], {key: {"kind": "scale", "order": ["0", "1", "2", "3"]}}, {m._gkey(e)})
    finally:
        m._own_text = real


@test
def only_one_way_to_it():
    """In every format, what the getter gives is only gone by if it's all the file says of it. CONTROLS: the ones that do say 0, and 3 in their place, that isn't the lowest"""
    fooled = 0
    for fmt, (key, sure, unsure) in SAYS.items():
        for text in sure:
            eq([str(m.GETTERS[fmt.strip()](text, key)).strip('"'), as_a_file(fmt, key, text), as_a_file(fmt, key, text.replace("0", "3"))], ["0", True, False], (fmt, text))
            eq(as_a_file(fmt, key + "x", text), False, (fmt, text))
        for text in unsure:
            eq(as_a_file(fmt, key, text), False, (fmt, text))
            with contextlib.suppress(Exception):
                fooled += str(m.GETTERS[fmt.strip()](text, key)).strip('"') == "0"
    assert fooled > 30, fooled  # the getter alone would have said so


@test
def the_files_xml_as_a_parser_has_it():
    """Next to Python's own, on files made at random: the same elements, attributes and words, and wherever that one won't have it, neither. No entity is looked for in any"""
    import random
    from xml.parsers import expat

    def theirs(text):
        out, open_, p = [], [], expat.ParserCreate()

        def start(tag, attrs):
            out.append((tag, list(zip(attrs[::2], attrs[1::2])), []))
            open_.append(len(out) - 1)
        p.ordered_attributes, p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = True, start, lambda _: open_.pop(), lambda x: out[open_[-1]][2].append(x)
        p.Parse(text, True)
        return [(t, a, "".join(w)) for t, a, w in out]
    rng, same, refused = random.Random(6), 0, 0
    bits = ["<S>", "</S>", "<a>", "</a>", "<S/>", '<a v="0"/>', "<a v='3' w=\"1\">", "0", "3", " ", "\n", "<!-- <S>0</S> -->", "<![CDATA[<S>3]]>", "<?p x?>", "<", ">", '"']
    for i in range(20000):
        inside = [rng.choice(bits[4:14] if i % 2 else bits) for _ in range(rng.randrange(6))]
        text = rng.choice(["", "", "", "", "3", " "]) + "<r>" + "".join(f"<S>{x}</S>" if i % 2 and rng.random() < .3 else x for x in inside if not i % 2 or x != bits[6]) + "</r>"
        try:
            want = theirs(text)
        except expat.ExpatError:
            want = None
        try:
            got = m.discovery.xml_elements(text)
        except ValueError:
            got = None
        eq(got, want, text)
        same, refused = same + (want is not None), refused + (want is None)
    assert same > 5000 and refused > 2000, (same, refused)


@test
def it_doesnt_take_longer_than_the_file():
    """Four times the file, about four times as long, and not sixteen: many settings, one with many names of its own, and many tags"""
    import time
    many = lambda n: json.dumps({"data": [options(*((f"T{i}", 1) for i in range(n)), ("S", 0))]})  # noqa: E731
    wide = lambda n: json.dumps({"data": [{"group_name": "/graphics", "options": [{"name": "S", "value": 0, **{f"x{i}": i for i in range(n)}}]}]})  # noqa: E731
    tags = lambda n: "<root>" + '<T a="1">2</T>' * n + "<S>0</S></root>"  # noqa: E731
    for fmt, key, make in (("options", "/graphics|S", many), ("options", "/graphics|S", wide), ("json", "data.S", lambda n: json.dumps({"data": {"S": 0, **{f"x{i}": i for i in range(n)}}})), ("xml_elem", "S", tags),
                           ("xml_attr", "S@v", lambda n: "<root>" + '<T v="1"/>' * n + '<S v="0"/></root>'), ("ini", "V/S", lambda n: "[V]\n" + "T=1\n" * n + "S=0\n"), ("kv", "S", lambda n: "T 1\n" * n + "S 0\n"),
                           ("vdf", "S", lambda n: '"T" "1"\n' * n + '"S" "0"\n'), ("reg", "V|S", lambda n: "[V]\n" + '"T"=1\n' * n + '"S"=0\n')):
        def took(n):
            text, best = make(n), 9e9  # noqa: B023
            for _ in range(3):
                t = time.process_time()
                eq(str(m.discovery.only(fmt, text, key)), "0")  # noqa: B023
                best = min(best, time.process_time() - t)
            return best
        a, b = took(10000), took(40000)
        assert b < max(a, .002) * 10, (fmt, a, b)


@test
def it_isnt_known():
    """Not there, twice, of no scale, with no file, a file that can't be read, or that isn't its own: no lowest, no watts, no FPS. The rest of the file is as it was"""
    line = "ShadowQuality=0\n"
    ways = {"gone": lambda f: f.write_text(f.read_text().replace(line, "")), "twice": lambda f: f.write_text(f.read_text().replace(line, line * 2)), "twice, another": lambda f: f.write_text(f.read_text().replace(line, line + "ShadowQuality=3\n")),
            "other case": lambda f: f.write_text(f.read_text().replace(line, line + "shadowquality=3\n")), "empty": lambda f: f.write_text(f.read_text().replace(line, "ShadowQuality=\n")), "out of its scale": lambda f: f.write_text(f.read_text().replace(line, "ShadowQuality=9\n")),
            "a word": lambda f: f.write_text(f.read_text().replace(line, "ShadowQuality=Custom\n"))}
    for name, do in ways.items():
        for watts in (None, 35):
            a = its("0", "0", watts=watts)
            do(B.file_of(a))
            go(a, *[SHORT] * 4)
            eq(says(a), NOTHING, (name, watts))
    # nor one that this priority doesn't write, and the file doesn't have any more. Nor one with nobody to say what its values are. CONTROLS: it has it, at its lowest; the player's; and one that's no graphics
    for there, whose, watts in ((False, S, None), (True, S, 17), (True, "no scale", None), (False, "player", 17), (False, "Audio/Music", 17)):
        a = its("0", "0")
        if whose in (S, "no scale"):
            f = m.PROFILES_DIR / f"{a}.json"
            d = json.loads(f.read_text())
            if whose == S:  # another priority's entry says them
                d["presets"]["calidad"] = json.loads(json.dumps(d["presets"][GOAL]))
            d["presets"][GOAL]["files"] = [x for x in d["presets"][GOAL]["files"] if x["key"] != S]
            f.write_text(json.dumps(d))
        elif whose == "player":
            own(a, S, "0")
            go(a, "optimize")
        else:
            m._set_last(a, game_sets=[f"{{user}}/Docs/a.ini::{whose}"])
        if not there:
            f = B.file_of(a)
            f.write_text(re.sub(r"(?m)^(ShadowQuality|Music)=.*\n" if whose != "Audio/Music" else r"(?m)^Music=.*\n", "", f.read_text()))
        go(a, SHORT, SHORT)
        eq(says(a)["watts"], watts, (there, whose))
    a = its("0", "0")  # one the game's own file named, and nobody reads any more
    m._set_last(a, game_sets=["{user}/Docs/a.ini::Video/FogQuality"])
    go(a, *[SHORT] * 4)
    eq(says(a), NOTHING)
    a = its("0", "0")  # CONTROL: written, and of no kind that costs
    profile(a, lambda files: files.append({**files[0], "key": "Video/Fullscreen", "value": "1", "label": "Fullscreen"}))
    m._set_last(a, game_sets=["{user}/Docs/a.ini::Video/Fullscreen"])
    go(a, SHORT, SHORT)
    eq(says(a)["watts"], 17)
    for key, mode, watts in (("Video/PathTracing", "files", None), ("Video/PathTracing", "mark", 17), ("Video/FogQuality", "files", None)):  # one Optimize would write counts by its kind; one that's only a mark, if it's still taken as graphics
        a = its("0", "0")
        if mode == "files":
            profile(a, lambda files: files.append({**files[0], "key": key, "value": "0", "label": "Other"}))  # noqa: B023
        m._set_last(a, game_sets=["{user}/Docs/a.ini::" + key])
        go(a, SHORT, SHORT)
        eq([says(a)["watts"], says(a)["note"]], [watts, None], (key, mode))
    # a second place with no row for its group, that's the player's
    real, second = m._second_places, "Video/CustomScalabilityGroupSettings.ShadowQuality"
    m._second_places = lambda files: {m._gkey(f): next(x for x in files if x["key"] == S) for f in files or [] if f["key"] == second}
    try:
        for whose, watts in (("player", 17), (None, None)):
            a = its("0", "0")
            profile(a, lambda files: files.append({**next(x for x in files if x["key"] == S), "key": second}))
            if whose:
                own(a, S, "3")
            f = B.file_of(a)
            f.write_text(re.sub(r"(?m)^ShadowQuality=.*\n", "", f.read_text()))
            m._set_last(a, game_sets=[f"{{user}}/Docs/a.ini::{k}" for k in (S, second)])
            go(a, SHORT, SHORT)
            eq(says(a)["watts"], watts, ("second", whose))
    finally:
        m._second_places = real
    entry = lambda a: next(f for f in m._load_profile(a)["presets"][GOAL]["files"] if f["key"] == S)  # noqa: E731
    a = its("0", "0")
    e = entry(a)
    scales = m._optimal_table(a, GOAL)["scales"]
    least = lambda *es: m._all_least(a, [(x, S) for x in es], scales, {m._gkey(e)})  # noqa: E731
    eq([least(e), least(), least(e, {**e, "file": "{user}/Docs/none.ini"}), m._all_least(a, [(e, S)], {}, {m._gkey(e)})], [True, False, False, False])
    real = m._own_text
    for error in (PermissionError("no"), m._NotItsOwn("another's"), UnicodeDecodeError("utf-8", b"x", 0, 1, "no")):
        def fails(*x, **k):
            raise error  # noqa: B023
        m._own_text = fails
        try:
            eq(least(e), False, repr(error))
        finally:
            m._own_text = real
    # one that's Optimize's by itself, in the same row, counts by what it'd write as well
    other = {**e, "key": R, "value": "1"}
    put(a, "0", R)
    eq([least(e, other), least(e, {**other, "value": "0"})], [False, True])


@test
def said_twice_in_one_file():
    """0 and 3 in the same [Video], in either order: which one the game goes by isn't known. AS IT WAS, with 0 the one Optimize would write: 17 W, or that it can't and the lower FPS"""
    for there in (("0", "3"), ("3", "0")):
        for watts in (None, 35):
            for old in (True, False):
                a = its("0", "0", watts=watts)
                f = B.file_of(a)
                text = f.read_text().replace("ShadowQuality=0\n", "".join(f"ShadowQuality={v}\n" for v in there))
                f.write_text(text)
                eq([text.split("[Audio]")[0].count("ShadowQuality="), m.discovery.only("ini", text, S)], [2, None])
                with then(old):
                    go(a, SHORT, SHORT)
                x = says(a)
                if old:
                    eq([x["watts"], x["note"], bool(x["fps"])], [None, "cant_reach", True] if watts else [17, None, False], (there, watts))
                else:
                    eq(x, NOTHING, (there, watts))
                eq(f.read_text(), text, "the file is as it was")


def twice(theirs, a_, b_, writes="0"):
    """The same key in two files, and the game writes it in "theirs" (0, 1) of them. a_, b_: what each has"""
    a = game(((S, writes), (R, "0")))
    go(a, "optimize")
    f = B.file_of(a)
    other = f.with_name("b.ini")
    other.write_text(f"[Video]\nShadowQuality={b_}\n")
    profile(a, lambda files: files.append({**next(x for x in files if x["key"] == S), "file": "{user}/Docs/b.ini"}))
    m._set_last(a, game_sets=[f"{'{user}/Docs/' + 'ab'[i]}.ini::{S}" for i in theirs])
    put(a, a_)
    return a, other


@test
def in_two_files():
    """The game writes one, or both: no step of it, and only with both at their lowest is there nothing left. CONTROL: none's the game's"""
    for theirs in ((0,), (1,), (0, 1)):
        for a_, b_ in (("0", "0"), ("3", "0"), ("0", "3"), ("3", "3")):
            a, other = twice(theirs, a_, b_)
            go(a, SHORT, SHORT)
            eq(says(a), {**NOTHING, "watts": 17} if (a_, b_) == ("0", "0") else NOTHING, (theirs, a_, b_))
            eq([wrote(a)[0], other.read_text().split("=")[1].strip()], [a_, b_])
    a, other = twice((1,), "0", "0")
    other.unlink()
    go(a, *[SHORT] * 4)
    eq(says(a), NOTHING, "one of them isn't there")
    a, _ = twice((), "3", "3", "3")
    go(a, SHORT, SHORT)
    eq(says(a)["gfx"], {S: "2"}, "nobody's")


@test
def in_its_second_place():
    """Unreal's second place of a group (which is of which is made up here): with either the game's, no step, and only with both at their lowest is there nothing left"""
    real = m._second_places
    m._second_places = lambda files: {m._gkey(f): next(x for x in files if x["key"] == S) for f in files or [] if f["key"] == R}
    try:
        for key in (S, R):
            for s, r in (("0", "0"), ("3", "0"), ("0", "3")):
                a = game(LOW)
                go(a, "optimize")
                by_the_game(a, key)
                put(a, s)
                put(a, r, R)
                files = m._load_profile(a)["presets"][GOAL]["files"]
                least = m._all_least(a, [(f, S) for f in files if m._gkey(f) in m._step_places([S], files)], m._optimal_table(a, GOAL)["scales"], {f"{files[0]['file']}::{key}"})
                go(a, SHORT, SHORT)
                x = says(a)
                eq([least, x["watts"], x["gfx"], x["note"]], [(s, r) == ("0", "0"), 17 if (s, r) == ("0", "0") else None, None, None], (key, s, r))
    finally:
        m._second_places = real


@test
def a_second_place_goes_by_its_groups_scale():
    """The second place has no row nor scale of its own: it's looked at with its group, and isn't one that nobody knows"""
    real, second = m._second_places, "Video/CustomScalabilityGroupSettings.ShadowQuality"
    m._second_places = lambda files: {m._gkey(f): next(x for x in files if x["key"] == S) for f in files or [] if f["key"] == second}
    try:
        for v, watts in (("0", 17), ("3", None)):
            a = game(((S, "0"), (R, "0")))
            f = B.file_of(a)
            f.write_text(f.read_text().replace("[Video]\n", f"[Video]\n{second.rpartition('/')[2]}={v}\n"))
            profile(a, lambda files: files.append({**next(x for x in files if x["key"] == S), "key": second}))
            go(a, "optimize")
            put(a, v, second)
            m._set_last(a, game_sets=[f"{{user}}/Docs/a.ini::{second}"])
            go(a, SHORT, SHORT)
            eq(says(a), {**NOTHING, "watts": watts}, v)
        # with the group the player's, so is its second place: at 3, it's no reason to hold the watts back. R goes with it, and it's the game's, at its lowest or not
        for r, watts in (("0", 17), ("3", None)):
            a = two_and_one(((S, "0"), (R, "0")))
            f = B.file_of(a)
            f.write_text(f.read_text().replace("[Video]\n", f"[Video]\n{second.rpartition('/')[2]}=0\n"))
            profile(a, lambda files: files.append({**next(x for x in files if x["key"] == S), "key": second}))
            own(a, S, "3")
            go(a, "optimize")
            put(a, "3", second)
            put(a, r, R)
            m._set_last(a, game_sets=[f"{{user}}/Docs/a.ini::{k}" for k in (R, second)])
            go(a, SHORT, SHORT)
            eq([says(a)["watts"], says(a)["note"], wrote(a)[0]], [watts, None, "3"], r)
    finally:
        m._second_places = real


@test
def another_one_can_go_down():
    """R, that's Optimize's, is lowered, written and checked, as with S nobody's. If it doesn't help it's said, and it's so; if it helps, once it's at its lowest nothing more is asked for in S's place"""
    a = its(r="2")
    go(a, SHORT, SHORT)
    eq([says(a)["gfx"], says(a)["check"]], [{R: "1"}, R])
    go(a, "optimize", SHORT, SHORT, "optimize")
    eq([wrote(a), says(a)["said"], says(a)["watts"]], [("3", "2"), ["cpu_limited"], None])
    a = its(r="1")
    go(a, SHORT, SHORT, "optimize", STEADY, STEADY)
    eq([wrote(a), says(a)["said"]], [("3", "0"), ["checked"]])
    go(a, *[SHORT] * 4)
    eq([wrote(a), says(a)["watts"], says(a)["note"], says(a)["gfx"]], [("3", "0"), None, None, {R: "0"}])


@test
def some_that_go_together():
    """As they were: the game writes one, and neither moves; with both at their lowest, in the file, the watts"""
    for v, r, watts in (("3", "3", None), ("0", "0", 17), ("3", "0", None)):
        a = its(v, v, r, make=two_and_one)
        go(a, SHORT, SHORT)
        eq(says(a), {**NOTHING, "watts": watts}, (v, r))
    for writes, there in (("0", "3"), ("3", "0")):  # what Optimize would write isn't what tells it
        a = its(writes, there, writes, make=two_and_one)
        put(a, there, R)
        go(a, SHORT, SHORT)
        eq([says(a)["gfx"], says(a)["watts"], wrote(a)], [None, None, (there, there)], (writes, there))
        a = two_and_one(((S, writes), (R, writes), (T, "0")))  # both the game's, and another one Optimize's (with none, nobody knows what it was played with)
        go(a, "optimize")
        by_the_game(a, S, R)
        put(a, there)
        put(a, there, R)
        go(a, SHORT, SHORT)
        eq(says(a), {**NOTHING, "watts": 17 if there == "0" else None}, (writes, there, "both"))


@test
def the_power_thats_measured():
    """The sessions say by themselves that it's the power: the watts, whatever S could do"""
    a = its()
    go(a, POWER, POWER)
    eq(says(a), {**NOTHING, "watts": 17})


@test
def whats_spent_goes_back():
    """A raise of R, or the watts, goes back first, as it did. After it, nothing's asked for in S's place"""
    a = game(LOW)
    by_the_game(a, S)
    go(a, "optimize", SPARE, SPARE, "optimize")
    eq([says(a)["gfx"], wrote(a)[1]], [{R: "1"}, "1"])
    put(a, "3")
    go(a, SHORT, SHORT, "optimize")
    eq([says(a)["gfx"], wrote(a)], [{R: "0"}, ("3", "0")])
    go(a, *[SHORT] * 4)
    eq([says(a)["watts"], says(a)["note"], wrote(a)], [None, None, ("3", "0")])
    a = its("1", "3")  # (R's at its most with this one: the watts go down)
    own(a, R, "0")
    go(a, SPARE, SPARE)
    eq(says(a)["watts"], 13)
    limit_(a, 13)
    go(a, "optimize", SHORT, SHORT)
    eq(says(a)["watts"], 15, "to where it held")


@test
def a_check_of_what_isnt_optimizes_by_now():
    """S goes down, and then it's the game's, or the player's: let go with nothing concluded, and one from before they said "rest" too. The player's stays as it is, and it's the watts: it's their choice. CONTROL: nobody's"""
    for old_check in (False, True):
        for whose in ("game", "player", None):
            a = game(((S, "3"), (R, "0")))
            go(a, "optimize", SHORT, SHORT, "optimize")
            eq([wrote(a)[0], says(a)["check"]], ["2", S])
            if old_check:
                d = json.loads(m.TUNE_FILE.read_text())
                d[str(a)][HERE]["check"].pop("rest")
                m.TUNE_FILE.write_text(json.dumps(d))
            if whose == "game":
                by_the_game(a, S)
            elif whose:
                own(a, S, "3")
                go(a, "optimize")
            go(a, SHORT, SHORT)
            x = says(a)
            eq([x["said"], x["check"], x["watts"]], [[] if whose else ["cpu_limited"], None, 17 if whose == "player" else None], (whose, old_check))
            if whose:
                eq([wrote(a)[0], x["note"]], ["2" if whose == "game" else "3", None])


@test
def the_players():
    """The player's own is never moved, the game's too or not, and it's no reason not to ask for the watts"""
    for games in (False, True):
        a = its() if games else game(((S, "3"), (R, "0")))
        own(a, S, "3")
        go(a, "optimize")
        go(a, SHORT, SHORT)
        eq([says(a), wrote(a)[0]], [{**NOTHING, "watts": 17}, "3"], games)


@test
def nobodys_is_as_it_was():
    """With nothing the game's, all that's learned and written is the same"""
    lives = [((S, "3"), (R, "2")), ((S, "1"), (R, "0")), LOW]
    for make in (game, two_and_one):
        for values in lives:
            for kinds in ((SHORT,) * 4, (SPARE, SPARE, SHORT, SHORT), (POWER, POWER), (SHORT, SHORT, STEADY, STEADY)):
                out = []
                for old in (True, False):
                    a = make(values)
                    with then(old):
                        for k in ("optimize", *[x for k in kinds for x in (k, "optimize")]):
                            go(a, k)
                    out.append([says(a), wrote(a)])
                eq(out[0], out[1], (make.__name__, values, kinds))


def main():
    bad = 0
    for f in [f for f in TESTS if not sys.argv[1:] or f.__name__ in sys.argv[1:]]:
        try:
            f()
            print("ok   ", f.__name__)
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb, at = e.__traceback__, []
            while tb:
                if tb.tb_frame.f_code.co_filename == __file__:
                    at.append(tb.tb_lineno)
                tb = tb.tb_next
            print("FAIL ", f.__name__, at[1:], type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
