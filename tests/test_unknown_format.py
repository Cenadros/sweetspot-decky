"""A game whose settings this version can't read (docs/design/u4/README.md, "A format this version doesn't know"): another version's profile, or one written by hand, with a
format there's no reader for, or none. The session is measured and kept, what doesn't depend on its graphics goes on, nothing is written, and it's all back with a profile that can
be read. Through the backend's own steps, on made-up games.  Usage: python3 tests/test_unknown_format.py"""
import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_session_ids import GOAL, INI, R, S, T, m, play, plugin, rows, run  # noqa: E402

TESTS, ERRORS = [], []
LOW = "bateria"


class Log:
    """Nothing is hidden: whatever the backend logs as an error is a failure here."""
    def __getattr__(self, name):
        return (lambda msg, *a, **k: ERRORS.append(str(msg))) if name in ("error", "exception", "critical") else (lambda *a, **k: None)


m.decky.logger = Log()
m._panel_active = lambda: False
m._som_get = lambda prop="TdpLimit": {"TdpLimit": 15, "TdpLimitMin": 7, "TdpLimitMax": 30}.get(prop)
m.Plugin._power_backend = lambda self: "steamos-manager"


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


def profile_of(a) -> Path:
    return m.PROFILES_DIR / f"{a}.json"


def change(a, fn):
    """Its profile, changed. → as it was."""
    was = profile_of(a).read_text()
    d = json.loads(was)
    fn(d)
    profile_of(a).write_text(json.dumps(d))
    return was


def entry(key, value, **k):
    return {"file": "{user}/Docs/a.ini", "format": "ini", "key": key, "value": value, "label": key, **k}


def game():
    """With two priorities, both checked."""
    a = B.game()
    change(a, lambda d: d["presets"].update({LOW: {"files": [entry(S, "0"), entry(R, "1")], "tdp_w": 9}}))
    return a


def tree(a) -> dict:
    """The game's files and the copies taken of them, and what was found or captured of it."""
    out = {}
    for root in (m.STEAM / f"steamapps/compatdata/{a}", m.BACKUP_DIR / str(a), m.CAPTURES_DIR, m.DISCOVERED_DIR, m.PROFILES_DIR):
        for p in sorted(root.rglob("*")):
            if p.is_file() and (root.name in (str(a),) or p.name.startswith(str(a)) or str(a) in str(root)):
                out[str(p)] = p.read_bytes()
    return out


def seen(a) -> dict:
    """What the panel is told, but for when and which."""
    text = json.dumps(run(m.Plugin().get_game(a, True)), default=str)
    return json.loads(re.sub(r'"(stamp|at|date)": ("[^"]*"|[\d.]+)', r'"\1": ""', text))


def capture(fn):
    return lambda d: fn(d["capture"])


UNREAD = {
    "a format nobody knows": capture(lambda c: c.update(format="not_supported")),
    "no format": capture(lambda c: c.pop("format")),
    "a format that isn't a word": capture(lambda c: c.update(format=None)),
    "a format that's a list": capture(lambda c: c.update(format=["ini"])),
    "a format that's something else": capture(lambda c: c.update(format={"a": 1})),
    "no file": capture(lambda c: c.pop("file")),
    "a file that's a number": capture(lambda c: c.update(file=5)),
    "nothing like it": lambda d: d.update(capture=["ini"]),
}


@test
def opened_played_and_closed():
    for name, fn in UNREAD.items():
        a, p = game(), plugin()
        change(a, fn)
        before = tree(a)
        ERRORS.clear()
        noted = []
        run(play(p, a, during=lambda _s: noted.extend(x for x in ("last", "passive") if (m.LEARN_DIR / f"{a}.{x}.json").exists())))
        eq(noted, [], f"{name}: no other file is looked for in its place, not even to compare as it closes")
        (r,) = rows(a)
        eq([r["fps"], r["w"], r["min"], r["perf"]["state"], r["id"]["doubt"], m.identity.whole(r)], [60, 9.0, 12, "met", None, True], f"{name}: measured, and kept")
        eq([r["ctx0"]["gfx"], r["ctx1"]["gfx"], "whole" in r["ctx0"], m.evidence.same_config(r), B.samples(a) if str(a) in json.loads(m.EVIDENCE.read_text() if m.EVIDENCE.exists() else "{}") else []],
           [{"state": "unknown"}, {"state": "unknown"}, False, None, []], f"{name}: of its graphics nothing's made up")
        eq([r["ctx0"]["where"]["size"], r.get("opt")], [None, None], name)
        eq([tree(a), ERRORS], [before, []], f"{name}: nothing written, and nothing went wrong")


@test
def what_the_panel_is_told():
    for name, fn in UNREAD.items():
        a = game()
        good = seen(a)
        change(a, fn)
        before = tree(a)
        ERRORS.clear()
        g = seen(a)
        cap, was = g["eval"]["caps"], good["eval"]["caps"]
        eq([was["graphics"]["status"], cap["graphics"]["status"], cap["graphics"]["reason"], cap["graphics"]["writable"]], ["ready", "unavailable", "binary", False], name)
        eq({k: v for k, v in cap.items() if k != "graphics"}, {k: v for k, v in was.items() if k != "graphics"}, f"{name}: its power, its FPS and its measures are as they were")
        eq([g["can_apply_graphics"], g["can_capture"], g["capture_info"], g["proposals"], g["diffs"], g["gfx_gave_up"]], [False, False, None, {}, {}, True], name)
        eq([{k: v.get("tdp_w") for k, v in g["profile"]["presets"].items()}, g["fps_target"], g["auto_fps"]], [{k: v.get("tdp_w") for k, v in good["profile"]["presets"].items() if k in g["profile"]["presets"]}, good["fps_target"], good["auto_fps"]], name)
        told = "file" not in name and "nothing like" not in name
        eq([[f["format"] for f in g["known_locations"]["files"]], cap["graphics"]["exists"]], [["binario"] * told, True], name)
        eq([tree(a), ERRORS], [before, []], name)
        run(m.Plugin().get_editor(a, GOAL))
        run(m.Plugin().get_sessions(a, GOAL, 60))
        assert ERRORS == [], (name, ERRORS)


@test
def nothing_is_written():
    """Whatever is asked for: optimizing, capturing, learning or queueing. And the way back to a copy from before is still there."""
    for name, fn in UNREAD.items():
        a, p = game(), plugin()
        text = B.file_of(a).read_bytes()
        assert run(p.apply_graphics(a, LOW))["ok"]
        wrote = B.file_of(a).read_bytes()
        assert wrote != text
        change(a, fn)
        before = tree(a)
        ERRORS.clear()
        for r in (run(p.apply_graphics(a, GOAL)), run(p.apply_graphics(a, LOW)), run(p.capture_preset(a, GOAL)), m._learn_plan(a)):
            eq([r["ok"], tree(a) == before], [False, True], f"{name}: {r}")
        eq(m._research_request(a, "x")["code"], "no_file", name)
        eq([ERRORS, m._stamps(a) != []], [[], True], name)
        assert run(p.restore_last(a))["ok"], name
        eq(B.file_of(a).read_bytes(), text, f"{name}: as it was before")


@test
def its_watts_and_its_fps_go_on():
    a, p = game(), plugin()
    change(a, UNREAD["a format nobody knows"])
    ERRORS.clear()
    assert run(p.set_fps_target(a, 45))
    eq(m._game_fps(a, GOAL), 45)
    run(p.set_fps_cap(a, 45))
    run(p.set_native_tdp(a, 11))
    eq([(m._get_last(a).get("steam_pending") or {}).get("fps"), m._native_get().get(str(a))], [45, 11])
    last = m._get_last(a)
    last.pop("steam_pending")  # Steam answers: it has them
    m._last_file(a).write_text(json.dumps({**last, "steam": {"fps": 45, "watts": 11}, "fps_cap": 45}))
    run(play(p, a, fps=45))
    (r,) = rows(a)
    eq([r["target"], r["ctx0"]["fps_limit"]["value"], r["ctx0"]["power"]["limit"], r["perf"]["state"]], [45, 45, 11, "met"])
    eq(run(p.get_sessions(a, GOAL, 45))["group"]["n"], 1, "and it's in its measures")
    eq(ERRORS, [])


UE = "AppData/Local/Made/Saved/Config/Windows/GameUserSettings.ini"
WORDS = "[Video]\nShadowQuality=High\nReflectionQuality=High\nTextureQuality=High\nEffectsQuality=High\nScreenWidth=1920\nScreenHeight=1080\n"


@test
def nothing_is_found_for_it_nor_worked_out():
    """With a file any search would find, that says its resolution, and whose settings would be filled in by themselves for every priority."""
    ue = "[ScalabilityGroups]\n" + "".join(f"sg.{g}=3\n" for g in m.engines.UE_GROUP_LABEL) + "[/Script/Made.MadeSettings]\nResolutionSizeX=1920\nResolutionSizeY=1080\n"
    a, p = game(), plugin()
    f = B.file_of(a).parent.parent / UE
    f.parent.mkdir(parents=True)
    f.write_text(ue)
    was = profile_of(a).read_text()
    profile_of(a).unlink()
    eq(seen(a)["capture_info"]["format"], "ini", "with no profile, it's found")
    (m.DISCOVERED_DIR / f"{a}.json").unlink()
    profile_of(a).write_text(was)
    change(a, lambda d: d.update(capture={"file": "{user}/" + UE, "format": "not_supported", "keys": []}, presets={}))
    before = tree(a)
    ERRORS.clear()
    g = seen(a)
    eq([g["capture_info"], g["can_apply_graphics"], g["proposals"], m._size_set(a), tree(a)], [None, False, {}, None, before])
    run(play(p, a))
    eq([rows(a)[0]["ctx0"]["where"]["size"], tree(a), ERRORS], [None, before, []])
    # one found before there was that profile: it isn't what the profile says, and it isn't gone by either
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({"file": "{user}/" + UE, "format": "ini", "keys": ["ScalabilityGroups/sg.ShadowQuality"], "method": "auto", "rev": m.SPEC_REV}))
    g = seen(a)
    eq([g["capture_info"], g["can_apply_graphics"], g["proposals"], m._size_set(a), ERRORS], [None, False, {}, None, []])
    # with its file known, and part of one priority not: the others are worked out as ever, and not that one
    a = game()
    B.file_of(a).write_text(WORDS)
    keys = [f"Video/{x}Quality" for x in ("Shadow", "Reflection", "Texture", "Effects")]
    change(a, lambda d: d.update(capture={**d["capture"], "keys": keys}, presets={GOAL: {"files": [{**entry(S, "Low"), "format": "other"}], "tdp_w": 15}}))
    d = m._load_profile(a)
    eq([bool(d["presets"][LOW].get("files")), "files" in d["presets"][GOAL], d["unsupported"]["goals"]], [True, False, [GOAL]])
    eq(ERRORS, [])


MIXED = {
    "a setting in a format nobody knows": lambda fs: fs[1].update(format="not_supported"),
    "a setting with no format": lambda fs: fs[1].pop("format"),
    "a setting with no file": lambda fs: fs[0].pop("file"),
    "a setting whose format is a list": lambda fs: fs[1].update(format=["ini"]),
    "a setting that's a word": lambda fs: fs.append("x"),
    "a setting whose name is null": lambda fs: fs[1].update(label=None),
    "a setting with no value": lambda fs: fs[0].pop("value"),
    "one more, in a file of another kind": lambda fs: fs.append({"file": "{user}/Docs/b.bin", "format": "other", "key": "x", "value": 1}),
}


@test
def a_priority_with_part_of_it_unknown():
    """It isn't written, not even the part that could be; the rest of them are as they were, and it isn't filled in with others."""
    for name, fn in MIXED.items():
        a, p = game(), plugin()
        change(a, lambda d: fn(d["presets"][GOAL]["files"]))
        text = B.file_of(a).read_bytes()
        ERRORS.clear()
        g = seen(a)
        eq([sorted(k for k in g["proposals"] if k in (GOAL, LOW)), GOAL in g["diffs"], g["profile"]["unsupported"]["goals"], g["profile"]["unsupported"]["file"]], [[LOW], False, [GOAL], False], name)
        assert "files" not in g["profile"]["presets"][GOAL] and g["profile"]["presets"][GOAL]["tdp_w"], name
        c = g["eval"]["caps"]["graphics"]
        eq([c["writable"], c["reason"], c["next"] if "next" in c else None, g["can_apply_graphics"]], [False, "manual", None, True], f"{name}: not this one, no learning would put it right, and another can")
        r = run(p.apply_graphics(a, GOAL))
        eq([r["ok"], B.file_of(a).read_bytes()], [False, text], name)
        run(play(p, a))
        eq([rows(a)[0]["fps"], rows(a)[0]["ctx0"]["gfx"]["state"], "whole" in rows(a)[0]["ctx0"]], [60, "opaque", True], f"{name}: its file can be read, and what it says is known")
        # learned for it, or set by the player, it doesn't bring half of it back
        m._update_tune(a, GOAL, lambda gt: gt.update(gfx={S: "1"}), None, m._tune_ctx(a, GOAL))
        assert "files" not in m._load_profile(a)["presets"][GOAL], name
        eq([run(p.apply_graphics(a, GOAL))["ok"], B.file_of(a).read_bytes()], [False, text], name)
        assert run(p.apply_graphics(a, LOW))["ok"], name
        eq([m._get_ini(B.file_of(a).read_text(), S), ERRORS], ["0", []], name)


@test
def the_file_unknown_and_its_priorities_not():
    """The profile says its file is of a kind nobody knows, and its settings are written as another: it's the same file, and it isn't touched. One of another file is."""
    a, p = game(), plugin()
    other = B.file_of(a).with_name("b.ini")
    other.write_text(INI)

    def fn(d):
        d["capture"]["format"] = "not_supported"
        d["presets"][LOW]["files"] = [entry(S, "0", file="{user}/Docs/b.ini")]
    change(a, fn)
    text = B.file_of(a).read_bytes()
    ERRORS.clear()
    eq(m._load_profile(a)["unsupported"], {"file": True, "where": "{user}/Docs/a.ini", "goals": [GOAL]})
    eq([run(p.apply_graphics(a, GOAL))["ok"], run(p.apply_graphics(a, LOW))["ok"]], [False, True])
    eq([B.file_of(a).read_bytes(), m._get_ini(other.read_text(), S), ERRORS], [text, "0", []])


@test
def that_very_file_by_any_name():
    """The one that can't be read, said in another way, through a link or by another name of it: it isn't written. The same when it's what was found that can't be read."""
    def linked(f):
        f.with_name("link.ini").symlink_to(f)
        return "{user}/Docs/link.ini"

    def twin(f):
        B.os.link(f, f.with_name("twin.ini"))
        return "{user}/Docs/twin.ini"

    def folder(f):
        f.parent.with_name("Other").symlink_to(f.parent)
        return "{user}/Other/a.ini"
    for name, how in (("another way", lambda f: "{prefix}/drive_c/users/steamuser/Docs/a.ini"), ("a link", linked), ("a twin", twin), ("a linked folder", folder), ("itself", lambda f: "{user}/Docs/a.ini")):
        for where in ("profile", "found"):
            a, p = game(), plugin()
            as_ = how(B.file_of(a))
            text = B.file_of(a).read_bytes()

            def fn(d):
                d["presets"] = {g: {**pr, "files": [{**e, "file": as_} for e in pr["files"]]} for g, pr in d["presets"].items()}
                d["capture"].update(format="not_supported")
                if where == "found":
                    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(d.pop("capture")))
            change(a, fn)
            ERRORS.clear()
            g = seen(a)
            eq([g["can_apply_graphics"], g["eval"]["caps"]["graphics"]["reason"], g["profile"]["unsupported"]["goals"]], [False, "binary", [LOW, GOAL]], f"{name}, {where}")
            eq([run(p.apply_graphics(a, x))["ok"] for x in (GOAL, LOW)] + [B.file_of(a).read_bytes(), ERRORS], [False, False, text, []], f"{name}, {where}")


    a = game()  # and before it's there
    folder(B.file_of(a))
    B.file_of(a).unlink()
    eq([m._is_that_file(a, "{user}/Docs/a.ini", x) for x in ("{user}/Other/a.ini", "{prefix}/drive_c/users/steamuser/Docs/a.ini", "{user}/Docs/b.ini")], [True, True, False])


@test
def found_by_another_version_and_a_priority_unknown():
    """Both at once: what was found is kept, though a search would find something now."""
    a, p = game(), plugin()
    f = B.file_of(a).parent.parent / UE
    f.parent.mkdir(parents=True)
    f.write_text("[ScalabilityGroups]\n" + "".join(f"sg.{g}=3\n" for g in m.engines.UE_GROUP_LABEL))
    d = m.DISCOVERED_DIR / f"{a}.json"
    for what in ({"file": "{user}/Docs/a.ini", "format": "not_supported", "keys": []}, ["a list"], "a word", {"file": 5, "format": "ini"}, {"file": "{user}/Docs/a.ini", "format": "ini", "keys": {"Video": ["ShadowQuality"]}, "method": "auto", "rev": 99},
                 {"file": "{user}/Docs/a.ini", "format": "ini", "method": "auto", "rev": 99}):
        d.write_text(json.dumps(what))
        kept = d.read_bytes()
        was = change(a, lambda x: (x.pop("capture"), x["presets"][GOAL]["files"][0].update(format="other")))
        ERRORS.clear()
        g = seen(a)
        run(play(p, a))
        eq([d.read_bytes(), g["profile"]["unsupported"]["file"], GOAL in g["profile"]["unsupported"]["goals"], ERRORS], [kept, True, True, []], str(what))
        assert all(isinstance(x["file"], str) for x in g["known_locations"]["files"]), what
        m._claims(a, {})
        profile_of(a).write_text(was)


@test
def with_no_list_of_its_settings():
    """The format is known, and each priority says all it writes: it's read and optimized as ever. Only what'd be worked out from that list isn't."""
    for name, fn in (("none", lambda c: c.pop("keys")), ("null", lambda c: c.update(keys=None)), ("not all words", lambda c: c.update(keys=[S, 3, None, R])), ("a word", lambda c: c.update(keys="x"))):
        a, p = game(), plugin()
        change(a, capture(fn))
        ERRORS.clear()
        g = seen(a)
        eq([g["eval"]["caps"]["graphics"]["status"], g["can_apply_graphics"], "unsupported" in g["profile"]], ["ready", True, False], name)
        run(play(p, a))
        (r,) = rows(a)
        eq([r["fps"], r["ctx0"]["gfx"]["state"], r["ctx0"]["whole"]["why"]], [60, "confirmed", None], name)
        assert run(p.apply_graphics(a, LOW))["ok"], name
        eq([m._get_ini(B.file_of(a).read_text(), S), ERRORS], ["0", []], name)


@test
def an_unreal_game_with_no_list_of_its_settings():
    """Which section is the game's is told by that list: without it nothing is worked out for its priorities, and nothing is written in another section. What a priority says is."""
    a, p = game(), plugin()
    f = B.file_of(a).parent.parent / UE
    f.parent.mkdir(parents=True)
    f.write_text("[/Script/Made.MadeSettings]\nResolutionSizeX=1920\nResolutionSizeY=1080\n[ScalabilityGroups]\nsg.ShadowQuality=3\n")
    text, spec = f.read_bytes(), {"file": "{user}/" + UE, "format": "ini", "engine": "Unreal Engine"}
    mine = {"file": spec["file"], "format": "ini", "key": "ScalabilityGroups/sg.ShadowQuality", "value": "1", "label": "x"}
    change(a, lambda d: d.update(capture=spec, presets={LOW: {"files": [mine], "tdp_w": 9}}))
    ERRORS.clear()
    g = seen(a)
    eq([[k for k, v in g["profile"]["presets"].items() if v.get("files")], run(p.apply_graphics(a, GOAL))["ok"], f.read_bytes()], [[LOW], False, text])
    run(play(p, a))
    assert run(p.apply_graphics(a, LOW))["ok"]
    eq([f.read_text(), ERRORS], [text.decode().replace("ShadowQuality=3", "ShadowQuality=1"), []])


@test
def not_even_text():
    """Files that aren't text at all, and an AI proposal of any shape: nothing breaks, and they're kept."""
    a, p = game(), plugin()
    m.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    for f in (m.CAPTURES_DIR / f"{a}.json", m.DISCOVERED_DIR / f"{a}.json"):
        f.write_bytes(b"\xff\xfe\x00")
        ERRORS.clear()
        seen(a)
        run(play(p, a))
        eq([f.read_bytes(), rows(a)[-1]["fps"], ERRORS], [b"\xff\xfe\x00", 60, []], f.parent.name)
        f.unlink()
    f = m.USER_PROFILES_DIR / f"{a}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    for presets in ({GOAL: "x"}, {GOAL: {"files": ["x"]}}, {GOAL: {"files": 5}}, ["x"], {GOAL: {"files": [{**entry(S, "1"), "options": ["a"]}]}}, {GOAL: {"files": [{**entry(S, "1"), "label": 7}]}}):
        f.write_text(json.dumps({"appid": a, "research": {"at": "x"}, "presets": presets, "capture": json.loads(profile_of(a).read_text())["capture"]}))
        ERRORS.clear()
        seen(a)
        run(play(p, a))
        eq([rows(a)[-1]["fps"], run(p.apply_graphics(a, GOAL))["ok"], ERRORS], [60, False, []], str(presets))
    f.unlink()


@test
def something_empty_where_there_would_be_priorities():
    """A list, a word, a number or a null in place of the priorities isn't a profile that says none: that one has them filled in by themselves, and this one doesn't."""
    def words(d, **k):
        d["capture"]["keys"] = [f"Video/{x}Quality" for x in ("Shadow", "Reflection", "Texture", "Effects")]
        d.update(**k)
    for bad in ([], None, False, 0, "", "x", 5, [1]):
        for unread in (False, True):
            name = f"{bad!r} {unread}"
            a, p = game(), plugin()
            B.file_of(a).write_text(WORDS)
            change(a, words)
            m._load_profile(a)
            change(a, lambda d: (words(d, presets=copy.deepcopy(bad)), d["capture"].update(format="not_supported") if unread else None))
            before = tree(a)
            ERRORS.clear()
            g = seen(a)
            eq([g["can_apply_graphics"], g["proposals"], g["diffs"], g["profile"]["unsupported"]["file"], g["profile"]["unsupported"]["goals"], g["eval"]["caps"]["graphics"]["writable"]],
               [False, {}, {}, unread, sorted(m.PRESETS), False], name)
            assert not any(v.get("files") for v in g["profile"]["presets"].values()), name
            eq([run(p.apply_graphics(a, x))["ok"] for x in m.PRESETS], [False] * 4, name)
            run(play(p, a))
            (r,) = rows(a)
            eq([r["fps"], r["w"], r["perf"]["state"], tree(a), ERRORS], [60, 9.0, "met", before, []], name)
    # and with no word of them, or none said, they're worked out as ever
    for good in ("absent", "none"):
        a, p = game(), plugin()
        B.file_of(a).write_text(WORDS)
        change(a, lambda d: (words(d, presets={}), d.pop("presets") if good == "absent" else None))
        ERRORS.clear()
        g = seen(a)
        eq([g["can_apply_graphics"], "unsupported" in g["profile"], bool(g["profile"]["presets"][LOW]["files"])], [True, False, True], good)
        run(play(p, a))
        eq([rows(a)[0]["fps"], run(p.apply_graphics(a, LOW))["ok"], ERRORS], [60, True, []], good)


@test
def something_empty_where_there_would_be_a_file_or_its_settings():
    for bad in ([], False, 0, "", {}):
        a, p = game(), plugin()
        m._load_profile(a)
        change(a, lambda d: d.update(capture=copy.deepcopy(bad)))
        before = tree(a)
        ERRORS.clear()
        g = seen(a)
        run(play(p, a))
        eq([g["profile"]["unsupported"]["file"], g["can_apply_graphics"], rows(a)[0]["fps"], tree(a), ERRORS], [True, False, 60, before, []], f"file {bad!r}")
        if bad == []:
            continue
        a, p = game(), plugin()
        B.file_of(a).write_text(WORDS)
        change(a, lambda d: (d["capture"].update(keys=[S, R, T]), d["presets"][GOAL].update(files=copy.deepcopy(bad))))
        text = B.file_of(a).read_bytes()
        g = seen(a)
        eq([g["profile"]["unsupported"]["goals"], "files" in g["profile"]["presets"][GOAL], run(p.apply_graphics(a, GOAL))["ok"], B.file_of(a).read_bytes(), ERRORS], [[GOAL], False, False, text, []], f"settings {bad!r}")
    # nothing found isn't the same as something found that says nothing
    a = game()
    profile_of(a).unlink()
    for bad in ([], {}, "", False, 0):
        (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(bad))
        ERRORS.clear()
        seen(a)
        run(play(plugin(), a))
        eq([json.loads((m.DISCOVERED_DIR / f"{a}.json").read_text()), ERRORS], [bad, []], repr(bad))


@test
def what_goes_along_with_it_of_another_shape():
    """Names and menus of the wrong shape are as if they weren't there. Which settings the menu hides is another thing: without knowing it, none is written."""
    a = game()
    good = seen(a)
    junk = ("x", 5, [1], True, False, 0)
    for field, deep in (("menus", False), ("menu_names", False), ("settings", True), ("fitted", True)):
        for bad in (*junk, {"a": 1}) if field == "menus" else [x for x in junk if not (field == "fitted" and isinstance(x, list))]:
            a, p = game(), plugin()
            change(a, lambda d: (d["presets"][GOAL] if deep else d).update({field: copy.deepcopy(bad)}))
            ERRORS.clear()
            g = seen(a)
            run(play(p, a))
            eq([g["eval"]["caps"], sorted(g["proposals"]), rows(a)[0]["fps"], run(p.apply_graphics(a, LOW))["ok"], ERRORS], [good["eval"]["caps"], sorted(good["proposals"]), 60, True, []], f"{field} {bad!r}")
    for bad in ("x", 5, [1], True, {"a": 1}, "", 0, False):
        a, p = game(), plugin()
        B.file_of(a).write_text(WORDS)
        m._load_profile(a)
        change(a, lambda d: d.update(not_in_menu=copy.deepcopy(bad)))
        before = tree(a)
        ERRORS.clear()
        g = seen(a)
        run(play(p, a))
        eq([g["can_apply_graphics"], g["proposals"], g["profile"]["unsupported"]["goals"], [run(p.apply_graphics(a, x))["ok"] for x in m.PRESETS], rows(a)[0]["fps"], tree(a), ERRORS],
           [False, {}, sorted(m.PRESETS), [False] * 4, 60, before, []], f"not_in_menu {bad!r}")


@test
def numbers_and_lists_that_arent():
    """Watts or FPS that aren't a number, in this console's profile or in another's, that's fitted to this one; and the settings the game reverts, in the profile or in what was found."""
    junk = ("x", "60", [], [1], {}, {"a": 1}, True, False, float("nan"), float("inf"), None, 0)
    for field in ("target_fps", "tdp_w"):
        for dev in (None, "other_device"):
            for bad in junk:
                a, p = game(), plugin()
                change(a, lambda d: (d["presets"][GOAL].update({field: copy.deepcopy(bad)}), d.update(device=dev) if dev else None))
                ERRORS.clear()
                g = seen(a)
                run(play(p, a))
                eq([g["can_apply_graphics"], rows(a)[0]["fps"], run(p.apply_graphics(a, LOW))["ok"], ERRORS], [True, 60, True, []], f"{field} {dev} {bad!r}")
    for where in ("capture", "found"):
        for bad in ("x", 5, {}, [1], [[1]], True, False, None, 0):
            a, p = game(), plugin()
            B.file_of(a).write_text(WORDS)
            spec = {"file": "{user}/Docs/a.ini", "format": "ini", "keys": [S, R, T], "skip": copy.deepcopy(bad)}
            if where == "capture":
                change(a, lambda d: (d["capture"].update(spec), d.pop("presets")))
            else:
                profile_of(a).unlink()
                (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps(spec))
            ERRORS.clear()
            g = seen(a)
            run(play(p, a))
            eq([g["can_apply_graphics"], rows(a)[0]["fps"], ERRORS], [True, 60, []], f"skip {where} {bad!r}")


@test
def what_a_file_says_of_it_isnt_believed():
    """"unsupported" is worked out each time: one that comes in the profile, whatever it is, neither breaks anything, nor takes away what can be done nor allows what can't."""
    a = game()
    good = seen(a)
    for said in ("new", 5, [], ["x"], None, True, {}, {"file": True}, {"file": True, "where": "{user}/Docs/a.ini", "goals": [GOAL, LOW]}, {"goals": "x"}, {"goals": [[1]]}, {"where": 5}):
        a, p = game(), plugin()
        change(a, lambda d: d.update(unsupported=copy.deepcopy(said)))
        ERRORS.clear()
        g = seen(a)
        eq(["unsupported" in g["profile"], g["eval"]["caps"], g["can_apply_graphics"], sorted(g["proposals"])], [False, good["eval"]["caps"], True, sorted(good["proposals"])], repr(said))
        run(play(p, a))
        eq([rows(a)[0]["fps"], rows(a)[0]["ctx0"]["gfx"]["state"], run(p.apply_graphics(a, LOW))["ok"], ERRORS], [60, "confirmed", True, []], repr(said))
        a, p = game(), plugin()
        change(a, lambda d: (d.update(unsupported=copy.deepcopy(said)), d["capture"].update(format="not_supported")))
        text = B.file_of(a).read_bytes()
        eq([m._load_profile(a)["unsupported"], run(p.apply_graphics(a, LOW))["ok"], B.file_of(a).read_bytes()], [{"file": True, "where": "{user}/Docs/a.ini", "goals": [LOW, GOAL]}, False, text], repr(said))


@test
def nothing_of_the_right_shape():
    """Lists where there'd be names, words where there'd be lists: the session is measured all the same, and nothing is written nor lost."""
    for name, fn in (("priorities that are a list", lambda d: d.update(presets=[1])), ("a priority that's a word", lambda d: d["presets"].update({GOAL: "x"})),
                     ("a priority whose settings are a word", lambda d: d["presets"][GOAL].update(files="x")), ("a priority whose settings are one by one", lambda d: d["presets"][GOAL].update(files={"a": 1}))):
        a, p = game(), plugin()
        m._load_profile(a)  # (its original values are kept the first time, as ever)
        change(a, fn)
        before = tree(a)
        ERRORS.clear()
        g = seen(a)
        eq([GOAL in g["profile"]["unsupported"]["goals"], run(p.apply_graphics(a, GOAL))["ok"]], [True, False], name)
        run(play(p, a))
        eq([rows(a)[0]["fps"], tree(a), ERRORS], [60, before, []], name)
    a, p = game(), plugin()
    m.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    f = m.CAPTURES_DIR / f"{a}.json"
    for what in ({GOAL: {}}, {GOAL: {"files": None}}, {GOAL: ["x"]}, {GOAL: {"files": ["x"]}}, {GOAL: "x"}, ["x"], "x"):
        f.write_text(json.dumps(what))
        ERRORS.clear()
        eq(["files" in m._load_profile(a)["presets"][GOAL], run(p.apply_graphics(a, GOAL))["ok"]], [not isinstance(what, dict)] * 2, str(what))
        run(play(p, a))
        eq([json.loads(f.read_text()), ERRORS], [what, []], str(what))
    # captured again: what there was is kept apart
    assert run(p.capture_preset(a, GOAL))["ok"]
    eq([json.loads(x.read_text()) for x in m.CAPTURES_DIR.glob(f"{a}.json.damaged-*")], ["x"])


@test
def captured_by_the_player_where_it_can():
    """In place of a priority that can't be written, or in another file than the one that can't be read: it's the player's, and it can be."""
    a, p = game(), plugin()
    assert run(p.capture_preset(a, GOAL))["ok"]
    change(a, lambda d: d["presets"][GOAL]["files"][0].update(format="other"))
    ERRORS.clear()
    eq(["unsupported" in m._load_profile(a), run(p.apply_graphics(a, GOAL))["ok"]], [False, True])
    a = game()
    other = B.file_of(a).with_name("b.ini")
    other.write_text(INI)
    (m.CAPTURES_DIR / f"{a}.json").write_text(json.dumps({GOAL: {"captured_at": "x", "files": [entry(S, "1", file="{user}/Docs/b.ini")]}}))
    change(a, UNREAD["a format nobody knows"])
    text = B.file_of(a).read_bytes()
    eq([m._load_profile(a)["unsupported"]["goals"], run(p.apply_graphics(a, GOAL))["ok"], m._get_ini(other.read_text(), S), B.file_of(a).read_bytes(), ERRORS], [[LOW], True, "1", text, []])


@test
def what_another_version_wrote_isnt_told_as_changed():
    """The record of what was applied has settings that can't be read back: they aren't said to be other now, and they stay in it."""
    told, a, p = [], game(), plugin()
    assert run(p.apply_graphics(a, LOW))["ok"]
    f, emit = m._applied_file(a), m.decky.emit

    async def hears(_e, kind, _a, data):
        told.append((kind, data))
    good = json.loads(f.read_text())
    for some in (False, True):
        rec = copy.deepcopy(good)
        rec["at"] -= 9999
        for c in rec["changes"][1 if some else 0:]:
            c["format"] = "other"
        f.write_text(json.dumps(rec))
        told.clear()
        ERRORS.clear()
        m.decky.emit = hears
        try:
            run(play(p, a))
        finally:
            m.decky.emit = emit
        said = [json.loads(d) for k, d in told if k == "status"]
        eq([said, m._get_last(a).get("verified")], [[], None], f"{some}: nor to be as it was left, with only part of it looked at")
        eq([json.loads(f.read_text())["changes"], ERRORS], [rec["changes"], []])
    f.write_text("[1]")
    run(play(p, a))
    eq(ERRORS, [])


@test
def one_that_isnt_there_isnt_said_to_be():
    a = game()
    change(a, UNREAD["a format nobody knows"])
    B.file_of(a).unlink()
    g = seen(a)
    eq([g["eval"]["caps"]["graphics"]["exists"], g["known_locations"]["files"], g["gfx_gave_up"]], [False, [], True])


@test
def a_captured_one_is_kept():
    """The player's own, captured by a version that knew more: it isn't written, it isn't lost, and nothing's put in its place."""
    a, p = game(), plugin()
    assert run(p.capture_preset(a, GOAL))["ok"]
    f = m.CAPTURES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    good = f.read_text()
    d[GOAL]["files"][0]["format"] = "not_supported"
    f.write_text(json.dumps(d))
    kept, text = f.read_bytes(), B.file_of(a).read_bytes()
    ERRORS.clear()
    eq([run(p.apply_graphics(a, GOAL))["ok"], B.file_of(a).read_bytes(), "files" in m._load_profile(a)["presets"][GOAL]], [False, text, False])
    run(play(p, a))
    assert run(p.capture_preset(a, LOW))["ok"], "another one can still be captured"
    eq([json.loads(f.read_text())[GOAL], ERRORS], [json.loads(kept)[GOAL], []])
    f.write_text(good)
    assert m._load_profile(a)["presets"][GOAL]["captured_at"] and run(p.apply_graphics(a, GOAL))["ok"]


@test
def what_another_version_found():
    """No profile, and a settings file found by a version that could read it: it's kept as it is, no other is looked for, and it's back when it can be read."""
    a, p = game(), plugin()
    profile_of(a).unlink()
    found = {"file": "{user}/Docs/a.ini", "format": "ini", "keys": [S, R, T], "method": "auto", "rev": m.SPEC_REV}
    f = m.DISCOVERED_DIR / f"{a}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(found))
    good = seen(a)
    eq(good["capture_info"]["format"], "ini")
    for change_ in ({"format": "not_supported"}, {"format": None}):
        f.write_text(json.dumps({**found, **change_}))
        kept = f.read_bytes()
        ERRORS.clear()
        g = seen(a)
        eq([g["eval"]["caps"]["graphics"]["reason"], g["can_apply_graphics"], g["capture_info"]], ["binary", False, None])
        run(play(p, a))
        eq([f.read_bytes(), rows(a)[-1]["fps"], rows(a)[-1]["ctx0"]["where"]["size"], ERRORS], [kept, 60, None, []])
    f.write_text(json.dumps(found))
    back = seen(a)
    eq([back["capture_info"], back["eval"]["caps"], back["proposals"]], [good["capture_info"], good["eval"]["caps"], good["proposals"]])
    # the player asks to search again: that's theirs to decide
    f.write_text(json.dumps({**found, "format": "not_supported"}))
    run(p.forget_detection(a))
    assert "unsupported" not in (m._load_profile(a) or {})
    B.file_of(a).unlink()
    d = {**found, "format": "not_supported"}
    f.write_text(json.dumps(d))
    eq(run(p.get_game(a))["eval"]["caps"]["graphics"]["reason"], "binary")
    run(p.forget_detection(a))
    assert run(p.get_game(a))["eval"]["caps"]["graphics"]["reason"] != "binary", "said at once, and not when an earlier look runs out"


@test
def back_with_a_profile_that_can_be_read():
    for name, fn in UNREAD.items():
        a, p = game(), plugin()
        run(play(p, a))
        good = seen(a)
        was = change(a, fn)
        seen(a)
        run(play(p, a))
        profile_of(a).write_text(was)
        ERRORS.clear()
        back = seen(a)
        for k in ("profile", "can_apply_graphics", "can_capture", "capture_info", "proposals", "diffs", "gfx_gave_up", "known_locations"):
            eq(back[k], good[k], f"{name}: {k}")
        eq(back["eval"]["caps"], good["eval"]["caps"], name)
        run(play(p, a))
        one, two, three = rows(a)
        eq([one["ctx0"]["gfx"], three["ctx0"]["whole"]["print"], two["ctx0"]["gfx"]["state"]], [three["ctx0"]["gfx"], one["ctx0"]["whole"]["print"], "unknown"], f"{name}: its history is whole, and the one from meanwhile says what it knew")
        eq([run(p.apply_graphics(a, LOW))["ok"], m._get_ini(B.file_of(a).read_text(), S), ERRORS], [True, "0", []], name)


@test
def unsupported_as_the_game_runs():
    """The profile changes with the game open, with graphics waiting for it to close: they aren't written, and nothing breaks."""
    a, p = game(), plugin()

    async def go():
        await play(p, a, end=False)
        r = await p.queue_graphics(a, LOW)
        assert r and m._get_last(a)["gfx_pending"] == LOW, r
        text = B.file_of(a).read_bytes()
        change(a, UNREAD["a format nobody knows"])
        ERRORS.clear()
        await p._on_exit(a)
        for _ in range(200):
            if len([x for x in B.asyncio.all_tasks()]) == 1:
                break
            await B.asyncio.sleep(0.02)
        return r, text
    _, text = run(go())
    eq([B.file_of(a).read_bytes(), rows(a)[0]["fps"], ERRORS], [text, 60, []])


@test
def a_profile_that_can_be_read_is_untouched():
    """Every one the plugin ships, and one with no settings file or with nothing in it, comes out as it went in."""
    for f in sorted((Path(m.__file__).parent / "profiles").glob("*.json")):
        d = {**json.loads(f.read_text()), "appid": 1}
        eq(m._only_what_it_can(copy.deepcopy(d)), d, f.name)
    for d in ({}, {"presets": {}}, {"capture": None, "presets": {GOAL: {"files": []}}}, {"presets": {GOAL: {"files": [entry(S, "1")]}}}):
        d["appid"] = 1
        eq(m._only_what_it_can(copy.deepcopy(d)), d)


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
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
