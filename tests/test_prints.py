"""The graphics' print, now and with a change (advisor/prints.py), next to what main.py's own _gfx_now says of the same made-up files, before and
after its own _apply_graphics writes them. Everything in a temporary folder. Usage: python3 tests/test_prints.py"""
import ast
import asyncio
import atexit
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "py_modules"))
sys.path.insert(0, str(ROOT / "tests"))
import test_device as T  # noqa: E402

atexit.register(shutil.rmtree, T.TMP, True)  # (this run's own folder, that test_device.py has just made: nothing is left behind)
if shutil.disk_usage(T.TMP).free < 50 << 20:
    raise SystemExit("Not enough room for the made-up games: 50 MB")
m = T.import_main()  # (the plugin's backend over a made-up console: test_device.py)
from advisor import evidence, gains as G, prints as P, proposals as Q  # noqa: E402

TESTS, IO = [], {f: (m.GETTERS[f], m.SETTERS[f]) for f in m.GETTERS}
OUT = Path(tempfile.mkdtemp(prefix="sweetspot-prints-", dir=T.TMP))
S, R, C, V = "Video/ShadowQuality", "Video/ReflectionQuality", "Video/ReflectionCopy", "Video/VSync"
INI = "[Video]\nShadowQuality=3\nReflectionQuality=3\nReflectionCopy=3\nVSync=true\nScale=0.50\n\n[Audio]\nMusic=73\n"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def entry(key, value, file="{user}/a.ini", fmt="ini", **k):
    return {"file": file, "format": fmt, "key": key, "value": value, "label": k.pop("label", key), **k}


class Game:
    """A made-up game: its files, in a folder of its own, and the priority's entries."""
    n = 0

    def __init__(self, files: dict, entries: list, names=None, **look):
        Game.n += 1
        self.dir = OUT / str(Game.n)
        self.dir.mkdir()
        for name, text in files.items():
            (self.dir / name).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8", errors="surrogateescape"))
        self.entries, self.names, self.extra = entries, names or {}, look

    def path(self, file: str) -> Path:
        return self.dir / self.names.get(file, file.rpartition("/")[2])

    def look(self) -> dict:
        places = {e["file"]: str(self.path(e["file"])) for e in self.entries}
        texts = {p: m._read_raw(Path(p)) if Path(p).exists() else None for p in places.values()}
        out = {"entries": self.entries, "places": places, "real": {p: str(Path(p).resolve()) for p in places.values()}, "texts": texts, **self.extra}
        eq(json.loads(json.dumps(out)), out, "it's all JSON")
        return out

    def real(self, fn):
        """main.py's own functions over this game: only where its files are, and what it noted, is made up."""
        presets = {"calidad": {"files": self.entries, **({"captured_at": "x"} if self.extra.get("captured") else {})}}
        profile = {"adapter_verified": True, "capture": {"file": self.entries[0]["file"], "format": self.entries[0]["format"], "method": "manual"}, "presets": presets}

        async def closed(*_a, **_k):
            return True

        def commit(_appid, targets, *_a, **_k):
            for p, data in targets.items():
                Path(p).write_bytes(data)
            return "stamp"
        fake = {"_load_profile": lambda a: profile, "_expand": lambda f, a: self.path(f), "_roots": lambda a: {"prefix": self.dir, "install": None}, "_files_there": lambda a, pr: all(self.path(e["file"]).exists() for e in pr["files"]),
                "_get_last": lambda a: {"game_sets": self.extra.get("game_sets") or []}, "_not_its_turn": lambda a: None, "_accepted_for": lambda a: 1, "_proposal": lambda *a: 1, "_moved_on": lambda *a: False,
                "_recover": lambda a: None, "_search_scope": lambda a: {}, "_own_file": lambda *a: True, "_game_running": lambda a: False, "_situation": lambda: "x", "_hold_auto": lambda *a: None,
                "_game_fps": lambda *a: 60, "_commit": commit, "_prune_backups": lambda a: None, "_op_set": lambda *a: None, "_screen_now": lambda: "own", "_plugged_now": lambda: False}
        old = {k: getattr(m, k) for k in fake}
        wait = m.Plugin._wait_closed
        try:
            for k, f in fake.items():
                setattr(m, k, f)
            m.Plugin._wait_closed = closed
            return fn(profile)
        finally:
            m.Plugin._wait_closed = wait
            for k, f in old.items():
                setattr(m, k, f)

    def gfx(self) -> dict:
        return self.real(lambda _: m._gfx_now(1, "calidad"))

    def write(self, learned: dict, mirrors=None):
        """The change as the plugin would make it: learned (_apply_tune), and written by _apply_graphics."""
        def go(profile):
            olds = m._tune_get, m._tune_ctx, m._load_overrides, m._generates
            m._tune_get, m._tune_ctx = (lambda a, g, *_: {"gfx": learned} if g == "calidad" else {}), (lambda *_: None)
            m._load_overrides, m._generates = (lambda a: {"calidad": {k: 1 for k in self.extra.get("fixed") or []}}), (lambda *_: False)
            try:
                m._apply_tune(1, profile)
            finally:
                m._tune_get, m._tune_ctx, m._load_overrides, m._generates = olds
            return asyncio.run(m.Plugin()._apply_graphics(1, "calidad"))
        kept = json.loads(json.dumps(self.entries))
        r = self.real(go)
        self.entries[:] = [e for e in self.entries]
        assert r.get("ok"), (r, kept)
        return r


def same_as_main(g: Game, moves: list, msg=""):
    """What's foretold is what _gfx_now says once it's really been written."""
    look = g.look()
    was = json.dumps(look)
    a, b = P.now(look, IO), g.gfx()
    eq([a["state"], a["print"]], ["confirmed", b.get("print")], f"{msg} now")
    p = P.after(look, IO, moves)
    eq(json.dumps(look), was, "nothing given is changed")
    eq(g.gfx(), b, "nor any file")
    eq(p["why"], None, msg)
    g.write({x["key"]: x["to"] for x in moves})
    c = g.gfx()
    eq([c["state"], p["print"]], ["confirmed", c["print"]], f"{msg} then")
    assert p["print"] != a["print"], msg
    return p["print"]


def move(key, was, to, file=None):
    return {"file": file, "key": key, "from": was, "to": to}


# ---------------------------------------------------------------- as _gfx_now says it

FORMATS = {
    "ini": (INI, [entry(S, "3"), entry(V, "true"), entry("Video/Scale", "0.50")], move(S, "3", "2")),
    "ini, its value in quotes": ('[Video]\nShadowQuality = "High"\nVSync=true\n', [entry(S, "High"), entry(V, "true")], move(S, '"High"', "Low")),
    "ini, CRLF and a mark at the start": (b"\xef\xbb\xbf[Other]\r\nA=1\r\n[Video]\r\nShadowQuality=3\r\nVSync=true\r\n", [entry(S, "3"), entry(V, "true")], move(S, "3", "2")),
    "ini, with bytes that aren't text": (b"[Video]\nShadowQuality=3\nName=\xff\xfe\nVSync=true\n", [entry(S, "3"), entry(V, "true"), entry("Video/Name", b"\xff\xfe".decode("utf-8", "surrogateescape"))][:2], move(S, "3", "2")),
    "kv": ('Shadows "3"\nVSync = 1\nScale 0.5   \n', [entry("Shadows", "3", fmt="kv"), entry("VSync", 1, fmt="kv"), entry("Scale", "0.5", fmt="kv")], move("Shadows", "3", "1")),
    "json": ('{"gfx": {"shadows": 3, "vsync": true, "scale": 0.5, "name": "ñ"}}', [entry("gfx.shadows", 3, fmt="json"), entry("gfx.vsync", True, fmt="json"), entry("gfx.scale", 0.5, fmt="json"), entry("gfx.name", "ñ", fmt="json")], move("gfx.shadows", 3, 2)),
    "json, a switch": ('{"gfx": {"shadows": 3, "vsync": true}}', [entry("gfx.shadows", 3, fmt="json"), entry("gfx.vsync", True, fmt="json")], move("gfx.vsync", True, False)),
    "json, a number as text": ('{"gfx": {"shadows": 3}}', [entry("gfx.shadows", 3, fmt="json")], move("gfx.shadows", "3", "2")),
    "xml_attr": ('<o><option id="Shadow" value="3"/><option id="Refl" value="2"/></o>', [entry("option[id=Shadow]@value", "3", fmt="xml_attr"), entry("option[id=Refl]@value", "2", fmt="xml_attr")], move("option[id=Shadow]@value", "3", "2")),
    "xml_elem": ("<g>\n<Shadow>3</Shadow>\n<Refl>2</Refl>\n</g>", [entry("Shadow", "3", fmt="xml_elem"), entry("Refl", "2", fmt="xml_elem")], move("Shadow", "3", "2")),
    "reg": ('WINE REGISTRY Version 2\n\n[Software\\\\Made\\\\Up] 1700000000\n"Shadow"=dword:00000003\n"Refl"=dword:00000002\n', [entry("Software\\\\Made\\\\Up|Shadow", "dword:00000003", fmt="reg"), entry("Software\\\\Made\\\\Up|Refl", "dword:00000002", fmt="reg")],
            move("Software\\\\Made\\\\Up|Shadow", "dword:00000003", "dword:00000001")),
    "reg, CRLF": ('WINE REGISTRY Version 2\r\n\r\n[Software\\\\Made] 1700000000\r\n"Shadow"=dword:00000003\r\n"Name"="x"\r\n', [entry("Software\\\\Made|Shadow", "dword:00000003", fmt="reg"), entry("Software\\\\Made|Name", '"x"', fmt="reg")],
                  move("Software\\\\Made|Shadow", "dword:00000003", "dword:00000001")),
    "vdf": ('"VideoConfig"\n{\n\t"setting.shadow"\t\t"3"\n\t"setting.refl"\t\t"2"\n}\n', [entry("setting.shadow", "3", fmt="vdf"), entry("setting.refl", "2", fmt="vdf")], move("setting.shadow", "3", "1")),
    "options": (json.dumps({"data": [{"group_name": "/graphics", "options": [{"name": "Shadow", "value": "High", "index": 1, "values": ["Low", "High"]}, {"name": "VSync", "value": True}]}]}, indent=1),
                [entry("/graphics|Shadow", "High", fmt="options"), entry("/graphics|VSync", True, fmt="options")], move("/graphics|Shadow", "High", "Low")),
}


@test
def each_format_as_the_plugin_reads_and_writes_it():
    eq({e["format"] for _, es, _ in FORMATS.values() for e in es}, set(m.GETTERS), "none is missing")
    for name, (text, entries, mv) in FORMATS.items():
        g = Game({"a.ini": text}, entries)
        same_as_main(g, [mv], name)


@test
def how_it_is_written_counts():
    """The others mean the same and are written in the profile's own form: the print is another for it."""
    for text, value in (("0.50", "0.5"), ('"1"', "1"), ("TRUE", "true"), ("0.50", 0.5), (" 1 ", 1)):
        g = Game({"a.ini": f"[Video]\nShadowQuality=3\nScale={text}\n"}, [entry(S, "3"), entry("Video/Scale", value)])
        same_as_main(g, [move(S, "3", "2")], text)
    # the naive way, changing only that value in what was read, isn't it
    g = Game({"a.ini": "[Video]\nShadowQuality=3\nScale=0.50\n"}, [entry(S, "3"), entry("Video/Scale", "0.5")])
    from advisor import identity
    naive = identity.classic([("{user}/a.ini", S, "2"), ("{user}/a.ini", "Video/Scale", "0.50")])
    got = P.after(g.look(), IO, [move(S, "3", "2")])
    eq([got["print"] != naive, got["kept"]], [True, naive], "it's told apart, for sessions from before may go by it")
    # and it's only another way of saying that very change
    g = Game({"a.ini": "[Video]\nShadowQuality=3\nScale=0.5\n"}, [entry(S, "3"), entry("Video/Scale", "0.5")])
    got = P.after(g.look(), IO, [move(S, "3", "2")])
    eq(got["kept"], got["print"])


@test
def the_same_graphics_written_again():
    g = Game({"a.ini": INI}, [entry(S, "3"), entry("Video/Scale", "0.5")])
    look = g.look()
    w = P.written(look, IO)
    assert w and w != P.now(look, IO)["print"], "0.50 becomes 0.5"
    g.write({})
    eq([g.gfx()["print"], P.written(g.look(), IO), P.now(g.look(), IO)["print"]], [w] * 3)
    eq(P.written(Game({"a.ini": INI}, [entry(S, "2")]).look(), IO), None, "it'd write something else")
    eq(P.written(Game({}, [entry(S, "2")]).look(), IO), None)


@test
def going_and_coming_back_is_the_first_print_again():
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(V, "true")])
    first = P.now(g.look(), IO)["print"]
    same_as_main(g, [move(S, "3", "2")])
    g.entries[0]["value"] = "2"
    eq(same_as_main(g, [move(S, "2", "3")]), first, "so sessions from before are still told as the same graphics")


@test
def several_files_and_names():
    # the same key in two files is two settings: they go by their file too
    files = {"a.ini": INI, "b.ini": INI.replace("ShadowQuality=3", "ShadowQuality=2")}
    two = [entry(S, "3"), entry(V, "true"), entry(R, "3", "{user}/b.ini")]
    g = Game(files, two)
    a = same_as_main(g, [move(R, "3", "2", "{user}/b.ini")])
    eq(m._get_ini((g.dir / "a.ini").read_text(), R), "3")
    g = Game(files, [entry(S, "3"), entry(V, "true"), entry(R, "3")])
    assert P.after(g.look(), IO, [move(R, "3", "2")])["print"] != a, "in the other file it's another print"
    # in both, by one key: which one has to be said, and the plugin moves both
    both = [entry(S, "3"), entry(S, "2", "{user}/b.ini")]
    g = Game(files, both)
    eq(P.now(g.look(), IO)["print"], g.gfx()["print"])
    for mv in ([move(S, "3", "1")], [move(S, "3", "1", "{user}/a.ini")]):
        eq(P.after(g.look(), IO, mv), {"print": None, "kept": None, "why": "which_file"})
    eq(P.after(g.look(), IO, [move(S, "3", "1", "{user}/a.ini"), move(S, "2", "1", "{user}/b.ini")])["why"], "split", "they don't agree now")
    g = Game({"a.ini": INI, "b.ini": INI}, [entry(S, "3"), entry(S, "3", "{user}/b.ini")])
    same_as_main(g, [move(S, "3", "1", "{user}/a.ini"), move(S, "3", "1", "{user}/b.ini")])
    # one file by two names: it's one place, and both names are in the print
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(V, "true", "{prefix}/x/a.ini")], names={"{prefix}/x/a.ini": "a.ini"})
    p = same_as_main(g, [move(S, "3", "2")])
    assert p != P.now({**g.look(), "entries": [entry(S, "2"), entry(V, "true")]}, IO)["print"]
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(S, "3", "{prefix}/x/a.ini")], names={"{prefix}/x/a.ini": "a.ini"})
    same_as_main(g, [move(S, "3", "2", "{prefix}/x/a.ini")])


@test
def one_file_through_a_linked_folder():
    """Each name would be written from its own copy and the last undoes the other: it isn't foretold."""
    g = Game({}, [entry(S, "3", "{user}/Docs/a.ini"), entry(V, "true", "{user}/Documents/a.ini")], names={"{user}/Docs/a.ini": "Docs/a.ini", "{user}/Documents/a.ini": "Documents/a.ini"})
    (g.dir / "Docs").mkdir()
    (g.dir / "Documents").symlink_to(g.dir / "Docs", target_is_directory=True)
    (g.dir / "Docs" / "a.ini").write_text(INI)
    eq([P.now(g.look(), IO)["print"], P.written(g.look(), IO), P.after(g.look(), IO, [move(S, "3", "2")])["why"]], [g.gfx()["print"], None, "one_file"])
    # two files, and nobody says where they lead
    g = Game({"a.ini": INI, "b.ini": INI}, [entry(S, "3"), entry(V, "true", "{user}/b.ini")])
    for real in ({}, None, {str(g.dir / "a.ini"): "x"}):
        eq(P.after({**g.look(), "real": real}, IO, [move(S, "3", "2")])["why"], "one_file")
    same_as_main(g, [move(S, "3", "2")])
    # a link that is the file itself, alone
    g = Game({"real.ini": INI}, [entry(S, "3"), entry(V, "true")])
    (g.dir / "a.ini").symlink_to(g.dir / "real.ini")
    same_as_main(g, [move(S, "3", "2")])


@test
def mirrors_go_together_or_not_at_all():
    es = [entry(S, "3"), entry(R, "3"), entry(C, "3")]
    pair = [move(R, "3", "2"), move(C, "3", "2")]
    for mirrors in ({R: [C]}, {C: [R]}):
        g = Game({"a.ini": INI}, [dict(e) for e in es], mirrors=mirrors)
        for one in pair:
            eq(P.after(g.look(), IO, [one])["why"], "mirror_left_out")
        eq(P.after(g.look(), IO, [pair[0], move(C, "3", "1")])["why"], "split")
        same_as_main(g, pair)
    g = Game({"a.ini": INI.replace("ReflectionCopy=3", "ReflectionCopy=1")}, [*es[:2], entry(C, "1")], mirrors={R: [C]})
    eq(P.after(g.look(), IO, [pair[0], move(C, "1", "2")])["why"], "split", "they don't agree now")
    g = Game({"a.ini": INI}, es[:2], mirrors={R: [C]})
    eq([P.after(g.look(), IO, x)["why"] for x in (pair[:1], pair)], ["mirror_left_out", "not_written"], "the priority doesn't write its pair")
    # Unreal's second place, that main.py moves by its label: told or not, it goes along
    ue = "[ScalabilityGroups]\nsg.ShadowQuality=3\n[/Script/X.CustomScalabilityGroupSettings]\nShadow=3\n"
    a, b = "ScalabilityGroups/sg.ShadowQuality", "/Script/X.CustomScalabilityGroupSettings/Shadow"
    g = Game({"a.ini": ue}, [entry(a, "3", label="Sombras"), entry(b, "3", label="Sombras")])
    eq(P.after(g.look(), IO, [move(a, "3", "2")])["why"], "mirror_left_out")
    same_as_main(g, [move(a, "3", "2"), move(b, "3", "2")])
    # the player set one of the two: the second place isn't moved from under its group, and the group by itself is
    es = [entry(a, "3", label="Sombras"), entry(b, "3", label="Sombras")]
    g = Game({"a.ini": ue}, [dict(e) for e in es], fixed=[a])
    eq([P.after(g.look(), IO, [move(b, "3", "2")], half=h)["why"] for h in (False, True)], ["fixed"] * 2)
    was = g.gfx()
    g.write({b: "2"})
    eq(g.gfx(), was, "nor does the plugin")
    g = Game({"a.ini": ue}, [dict(e) for e in es], fixed=[b])
    eq(P.after(g.look(), IO, [move(a, "3", "2")])["why"], "mirror_left_out", "a test never moves half")
    p = P.after(g.look(), IO, [move(a, "3", "2")], half=True)["print"]
    g.write({a: "2"})
    eq([p, m._get_ini((g.dir / "a.ini").read_text(), b)], [g.gfx()["print"], "3"])
    g = Game({"a.ini": ue}, [entry(a, "3", label=None), entry(b, "3", label=None)])
    eq(P.after(g.look(), IO, [move(a, "3", "2")])["why"], "mirror_left_out", "with no label nobody says they're one")
    same_as_main(g, [move(a, "3", "2"), move(b, "3", "2")])


@test
def made_up_files_one_after_another():
    """Whatever it foretells is what comes out; and it isn't always "I don't know"."""
    rnd, said, whys = random.Random(5), 0, set()
    ways = {"ini": lambda k, v: f"{k}{rnd.choice(['=', ' = '])}{v}", "kv": lambda k, v: f"{k}{rnd.choice([' ', ' = '])}{v}"}
    for n in range(150):
        fmt = rnd.choice(["ini", "kv", "json"])
        names = {f: rnd.sample(["Shadow", "Refl", "Copy", "Fog", "Scale", "Sync"], rnd.randint(1, 5)) for f in rnd.sample(["a", "b"], rnd.randint(1, 2))}
        files, es = {}, []
        for f, ks in names.items():
            vals = {k: rnd.choice(["3", "2", "0.50", "true", "High", "1.0"]) for k in ks}
            if fmt == "json":
                files[f] = json.dumps({"v": {k: json.loads(v) if v != "High" and rnd.random() < 0.7 else v for k, v in vals.items()}})
            else:
                body = [ways[fmt](k, rnd.choice(['{}', '"{}"']).format(v)) for k, v in vals.items()] + ["; a note", "Other=1"]
                files[f] = rnd.choice(["\n", "\r\n"]).join(["[V]", *body, ""])
            for k, v in vals.items():
                key = {"ini": f"V/{k}", "kv": k, "json": f"v.{k}"}[fmt]
                value = {"0.50": rnd.choice(["0.5", 0.5, "0.50"]), "1.0": rnd.choice([1, "1"]), "true": rnd.choice([True, "true"])}.get(v, rnd.choice([v, int(v)]) if v.isdigit() else v)
                es.append(entry(key, value if rnd.random() < 0.97 else "9", "{user}/" + f, fmt))
        g = Game(files, es)
        e = rnd.choice(es)
        v = next(v for x, v in P._read(g.look(), IO, P._texts(g.look())) if x is e)
        mv = [{"file": x["file"], "key": e["key"], "from": v, "to": to} for to in [rnd.choice(["1", "0", 1, 0.25, "Low", "false"])] for x in es if x["key"] == e["key"] and (x is e or rnd.random() < 0.9)]
        p = P.after(g.look(), IO, mv)
        if p["why"]:
            whys.add(p["why"])
            continue
        said += 1
        same_as_main(g, mv, f"{n} {fmt} {files} {es} {mv}")
    assert said > 90 and whys >= {"others_pending", "which_file", "not_taken"}, (said, whys)


# ---------------------------------------------------------------- it says nothing it isn't sure of

@test
def with_any_doubt_there_is_none():
    def why(moves, entries=None, text=INI, **look):
        g = Game({"a.ini": text} if text is not None else {}, entries or [entry(S, "3"), entry(V, "true")], **look)
        before = g.gfx()
        x = P.after(g.look(), IO, moves)
        eq(P.now(g.look(), IO)["print"], before.get("print"), "as _gfx_now")
        eq([x["print"], g.gfx()], [None, before])
        return x["why"]
    one = [move(S, "3", "2")]
    eq(why(one, text=None), "unknown_now")
    eq(why(one, text="[Video]\nVSync=true\n"), "unknown_now")
    eq(why(one, [entry(S, "3"), entry("Video/Gone", "1")]), "unknown_now")
    eq(why([move("gfx.a", 1, 2)], [entry("gfx.a", 1, fmt="json")], text="{not json"), "unknown_now")
    eq([why([]), why([move(S, "3", "3")]), why([move(S, "3", 3)]), why([move(S, "3", "3 ")])], ["no_change"] * 4)
    eq(why([move(V, "true", "1")]), "no_change", "it means the same")
    eq([why([move("Video/Scale", "0.50", "1")]), why([move(S, "3", "2", "{user}/z.ini")])], ["not_written"] * 2)
    eq(why(one * 2), "two_ways")
    eq(why(one, fixed=[S]), "fixed")
    eq(why([move(R, "3", "2"), move(C, "3", "2")], [entry(S, "3"), entry(R, "3"), entry(C, "3")], mirrors={R: [C]}, fixed=[C]), "fixed", "by any key of the pair")
    eq(why(one, captured=True), "captured")
    eq(why(one, game_sets=["{user}/a.ini::" + S]), "the_games")
    eq([why([move(S, "2", "1")]), why([move(S, None, "2")]), why([move(S, "3", None)])], ["moved_since", "no_value", "no_value"])
    eq(why(one, [entry(S, "3"), entry(V, "false")]), "others_pending", "Optimize would write something else with it")
    eq(why(one, [entry(S, "3"), {k: v for k, v in entry(V, "true").items() if k != "value"}]), "no_value")
    eq(why([move("/graphics|S", "High", "Ultra")], [entry("/graphics|S", "High", fmt="options")], text=json.dumps({"data": [{"group_name": "/graphics", "options": [{"name": "S", "value": "High", "index": 0, "values": ["High", "Low"]}]}]})), "cant_write", "its menu doesn't have it")
    # its own reader doesn't find what its writer wrote: a value that breaks the line
    eq(why([move(S, "3", "2\nX")]), "not_taken")


@test
def damaged_it_tells_nothing():
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(V, "true")])
    look, one = g.look(), [move(S, "3", "2")]
    for bad in ({}, None, 3, {k: v for k, v in look.items() if k != "entries"}, {**look, "entries": [3]}, {**look, "entries": [{}]}, {**look, "texts": {k: 5 for k in look["texts"]}}, {**look, "texts": 3}, {**look, "places": 3}):
        eq([P.now(bad, IO), P.written(bad, IO), P.after(bad, IO, one)["print"], P.steps(bad, IO, ROWS, {S: "3"})], [{"state": "unknown", "print": None}, None, None, {}], str(bad)[:80])
    for bad in ({"mirrors": 3}, {"mirrors": {S: 3}}, {"fixed": 3}, {"game_sets": 3}):
        eq(P.after({**look, **bad}, IO, one)["why"], "damaged", str(bad))
    eq([P.after(look, IO, x)["why"] for x in ([{}], [3], 3)], ["damaged"] * 3)
    eq([P.steps(look, IO, x, {S: "3"}) for x in (None, [3], [{}])], [{}] * 3)
    eq([P.context(at_the_moment(), "7", x) for x in (None, 3)] + [P.context(at_the_moment(power=3), "7", P.now(look, IO))], [None] * 3)


@test
def what_the_game_sets_isnt_in_it():
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(R, "3"), entry(V, "true")], game_sets=["{user}/a.ini::" + R])
    p = same_as_main(g, [move(S, "3", "2")])
    eq(P.now({**g.look(), "texts": {k: t.replace("ReflectionQuality=3", "ReflectionQuality=1") for k, t in g.look()["texts"].items()}}, IO)["print"], p)
    g = Game({"a.ini": INI}, [entry(S, "3")], game_sets=["{user}/a.ini::" + S])
    eq([P.now(g.look(), IO)["state"], g.gfx()["state"]], ["unknown", "unknown"], "all of it is the game's")


@test
def two_sections_of_one_name():
    """Its reader takes the first line with that name, whichever section repeats, and its writer too."""
    twice = "[Video]\nVSync=true\n[Audio]\nMusic=1\n[Video]\nShadowQuality=3\n"
    same_as_main(Game({"a.ini": twice}, [entry(S, "3"), entry(V, "true")]), [move(S, "3", "2")])


# ---------------------------------------------------------------- with the selector

FOUR = {"kind": "scale", "order": ["0", "1", "2", "3"], "labels": {}, "source": "profile"}
ROWS = [{"key": S, "category": "shadows", "scale": FOUR}, {"key": R, "category": "reflections", "scale": FOUR, "also": [C]}]


@test
def every_step_that_may_be_proposed():
    es = [entry(S, "3"), entry(R, "3"), entry(C, "3"), entry(V, "true")]
    g = Game({"a.ini": INI}, es)
    values = {e["key"]: P._read(g.look(), IO, P._texts(g.look()))[n][1] for n, e in enumerate(es)}
    got = P.steps(g.look(), IO, ROWS, values)
    eq(got.pop(G.fingerprint(values)), [g.gfx()["print"]], "how it is now")
    eq(set(got), {G.fingerprint({**values, **x}) for x in ({S: "2"}, {S: "1"}, {R: "2", C: "2"}, {R: "1", C: "1"})})
    eq(got[G.fingerprint({**values, R: "2", C: "2"})][0], same_as_main(g, [move(R, "3", "2"), move(C, "3", "2")]))
    fixed = Game({"a.ini": INI}, [dict(e) for e in es[:2]] + [dict(es[2]), dict(es[3])], fixed=[C])
    fixed.entries[1]["value"] = fixed.entries[2]["value"] = "3"
    half = P.steps(fixed.look(), IO, ROWS, values)
    eq(set(half), {G.fingerprint({**values, **x}) for x in ({}, {S: "2"}, {S: "1"}, {R: "2"}, {R: "1"})}, "today's learning moves the other one of the pair")
    eq(P.after({**fixed.look(), "mirrors": {R: [C]}}, IO, [move(R, "3", "2")])["why"], "mirror_left_out", "a test never does")
    alone = P.steps(fixed.look(), IO, [*ROWS, {"key": C, "category": "reflections", "scale": FOUR}], values)
    eq(set(alone), set(half))
    b = fixed.gfx()
    fixed.write({R: "2", C: "2"})
    assert fixed.gfx() != b
    eq([m._get_ini((fixed.dir / "a.ini").read_text(), k) for k in (R, C)], ["2", "3"])
    eq(half[G.fingerprint({**values, R: "2"})][0], fixed.gfx()["print"])
    loose = Game({"a.ini": INI}, [entry(S, "3"), entry(R, "3"), entry(C, "3"), entry(V, "true")])
    eq(len(P.steps(loose.look(), IO, [*ROWS, {"key": C, "category": "reflections", "scale": FOUR}], values)), 5, "nor its pair by itself, though it had a row of its own")
    eq(P.steps(g.look(), IO, ROWS, values), {}, "those values aren't the file's any more")
    eq(len(P.steps(g.look(), IO, ROWS, {R: "2"})), 1, "only how it is: its pair isn't among them")


@test
def all_that_goes_together_is_put_together():
    """What the files' side knows and what each row says, a row that comes twice too: none takes another's place."""
    es = [entry(S, "3"), entry(R, "3"), entry(C, "3"), entry(V, "true")]
    values = {S: "3", R: "3", C: "3", V: "true"}
    pair, alone = G.fingerprint({**values, R: "2", C: "2"}), G.fingerprint({**values, S: "2"})
    g = Game({"a.ini": INI}, es)
    row = {r["key"]: r for r in ROWS}
    none, both = [False, False], [move(R, "3", "2"), move(C, "3", "2")]

    def there(rows, **look):
        got = P.steps({**g.look(), **look}, IO, rows, values)
        return [pair in got, alone in got]
    eq(there(ROWS), [True, True])
    # one more that goes with it, by the files, whoever says it and through another
    for mirrors in ({R: [C, S]}, {R: [S]}, {S: [R]}, {C: [S]}, {S: [C]}, {S: ["Video/Gone"], C: [S]}):
        eq(there(ROWS, mirrors=mirrors), none, str(mirrors))
    for mirrors in ({R: [C, S]}, {R: [C], C: [S]}, {S: [C], C: [R]}):
        eq(P.after({**g.look(), "mirrors": mirrors}, IO, both)["why"], "mirror_left_out")
    # through one the player set: it's left where it is, and what's beyond it still goes along
    half = G.fingerprint({**values, R: "2"})
    eq([half in P.steps({**g.look(), "fixed": [C], "mirrors": more}, IO, ROWS, values) for more in ({}, {C: [S]})], [True, False])
    # by a row that comes twice, in any order, and by another's
    more = {**row[R], "also": [S]}
    for rows in ([*ROWS, more], [more, *ROWS], [row[S], more, row[R]], [*ROWS, {**row[S], "also": [C]}], [*ROWS, {**row[R], "also": [C, S]}]):
        three = G.fingerprint({**values, R: "2", C: "2", S: "2"})
        got = P.steps(g.look(), IO, rows, values)
        eq([pair in got, alone in got, three in got], [*none, rows[-1].get("also") == [C, S]], str(rows)[:120])
    # said twice the same, nothing changes
    eq(there([*ROWS, row[R], {**row[R], "also": []}], mirrors={C: [R]}), [True, True])
    # all three together, and as they come out of the real one
    p = P.steps({**g.look(), "mirrors": {C: [S]}}, IO, [{**row[R], "also": [C, S]}], values)[G.fingerprint({**values, R: "2", C: "2", S: "2"})][0]
    eq(p, same_as_main(g, [*both, move(S, "3", "2")]))


def at_the_moment(**k):
    return {"goal": "calidad", "target": 60, "fps_limit": {"value": None}, "plugged": False, "power": {"source": "steam", "limit": 15, "auto": False}, "where": {"device": "rog_ally_x", "screen": "own", "size": [1920, 1080]}, "version": "7", **k}


@test
def how_it_is_now_isnt_how_it_was():
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(V, "true")])
    gfx = P.now(g.look(), IO)
    now = P.context(at_the_moment(), "7", gfx)
    c = at_the_moment(gfx=g.gfx())
    rec = {"build": "7", "ctx0": c, "ctx1": c}
    eq(now, evidence.same_config(rec), "a session played as it is now is told as such")
    # each thing that's another now, and not in the session
    for k in ({"plugged": True}, {"target": 40}, {"goal": "bateria"}, {"version": "8"}, {"power": {"source": "steam", "limit": 13}}, {"power": {"source": "panel", "auto": True}}, {"where": {"device": "rog_ally_x", "screen": "external", "size": None}}, {"fps_limit": {"value": 40}}):
        there = P.context(at_the_moment(**k), k.get("version", "7"), gfx)
        assert there != now and there is not None, k
    # the file was changed since
    p = same_as_main(g, [move(S, "3", "2")])
    then = P.context(at_the_moment(gfx=c["gfx"]), "7", P.now(g.look(), IO))
    eq([then != now, then[evidence.WATTS + 2]], [True, p], "the print is the file's, whatever the context given says")
    # what isn't known, and what isn't of this moment
    eq([P.context(at_the_moment(), "7", {"state": "unknown", "print": None}), P.context(None, "7", gfx), P.context(at_the_moment(plugged=None), "7", gfx), P.context(at_the_moment(power={"source": "steam", "limit": None, "pending": True}), "7", gfx)], [None] * 4)
    for k in ({"fps": 60}, {"ctx0": c}, {"at": "2026-12-23 10:00"}, {"perf": {}}):
        eq(P.context({**at_the_moment(), **k}, "7", gfx), None, f"a session isn't how it is now: {k}")
    loose = P.context(at_the_moment(power={"source": "steam", "limit": None}, watts_on=15), "7", gfx)
    eq(loose[evidence.PLUG + 1:evidence.PLUG + 3], ["steam" + evidence.IN_FORCE, 15])


@test
def the_selector_over_real_prints():
    from test_watching import close
    from test_gains import play  # noqa: F401
    g = Game({"a.ini": INI}, [entry(S, "3"), entry(R, "3"), entry(C, "3"), entry(V, "true"), entry("Video/Scale", "0.5")])

    def played(look, n, gpu=97, base=50):
        out = []
        for _ in range(n):
            r = close({"Shadows": "3", "Reflections": "3", "Reflections2": "3", "Textures": "2"}, gpu, {}, goal="calidad", build="7", base=base)
            ctx = {**r["ctx0"], "gfx": {**P.now(look, IO), "at_goal": True}}
            r.update(ctx0=ctx, ctx1=ctx)
            r["ev"] = evidence.assess(r)
            out.append(r)
        return out

    def choose(rows, log=None):
        look = g.look()
        values = {e["key"]: v for e, v in P._read(look, IO, P._texts(look))}
        gfx = P.now(look, IO)
        c = rows[-1]["ctx0"]
        game = {"goal": "calidad", "values": values, "rows": ROWS, "limits": {"min_w": 7, "max_w": 29, "step_w": 2}, "steps": [7, 15, 29], "power": {"limit": 15, "source": "steam", "auto": False},
                "print": gfx["print"], "prints": P.steps(look, IO, ROWS, values), "context": P.context(c, "7", gfx)}
        return Q.choose(rows, json.loads(json.dumps(game)), log)
    before = g.look()
    rows = played(before, 2)
    o = choose(rows)
    eq([o["proposal"]["moves"], o["proposal"]["source"]], [{S: "2"}, "today"], "with no whole print there's no test")
    # applied, played and undone by hand: those graphics are known, though Scale is written in another way since
    g.write({S: "2"})
    there = played(g.look(), 1)
    # with room to spare there, it isn't sent back: by what was answered alone, with none of those sessions left
    log = json.loads(json.dumps(Q.answer([], o["proposal"], "applied")["log"]))
    g.entries[0]["value"] = "2"
    o = choose(played(g.look(), 2, 40, 62), log)
    eq([(o["proposal"] or {}).get("moves"), o["passed"][0]], [{"watts": 7}, {"source": "today", "key": S, "dir": "up", "why": "been_there"}])
    (g.dir / "a.ini").write_text(INI)
    g.entries[0]["value"] = "3"
    o = choose(there + rows)
    eq([o["proposal"]["moves"], o["passed"][0]["why"]], [{R: "2", C: "2"}, "been_there"])
    # or played at those before SweetSpot ever wrote them, in the file's own form
    (g.dir / "a.ini").write_text(INI.replace("ShadowQuality=3", "ShadowQuality=2"))
    g.entries[0]["value"] = "2"
    old = played(g.look(), 1)
    (g.dir / "a.ini").write_text(INI)
    g.entries[0]["value"] = "3"
    assert old[0]["ctx0"]["gfx"]["print"] != there[0]["ctx0"]["gfx"]["print"]
    o = choose(old + rows)
    eq([o["proposal"]["moves"], o["passed"][0]["why"]], [{R: "2", C: "2"}, "been_there"])
    # and what was played before says nothing once the file is another
    (g.dir / "a.ini").write_text(INI.replace("ShadowQuality=3", "ShadowQuality=1"))
    o = choose(rows)
    eq([o["proposal"], o["why"]], [None, "not_enough"])


@test
def it_opens_nothing_and_only_the_whole_print_is_used():
    src = (ROOT / "py_modules" / "advisor" / "prints.py").read_text()
    names = {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    eq(names, {"evidence", "gains", "identity", "optimal"})
    calls = {n.func.id if isinstance(n.func, ast.Name) else n.func.attr for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute))}
    assert not calls & {"open", "read_text", "write_text", "write_bytes", "exec", "eval", "time"}, calls
    for p in [ROOT / "main.py", *(ROOT / "py_modules").rglob("*.py")]:
        brought = [n for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, (ast.Import, ast.ImportFrom))]
        if p.name not in ("main.py", "observed.py"):  # (observed: what watching is given, that nothing calls either)
            assert not any("prints" in f"{getattr(n, 'module', None)}.{a.name}".split(".") for n in brought for a in n.names), p.name
    used = {n.attr for n in ast.walk(ast.parse((ROOT / "main.py").read_text())) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "prints"}
    eq(used, {"whole"}, "it's noted (docs/design/b06/IDENTITY.md), and nothing is chosen by them")


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:600])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
