"""Who lets Optimize write a priority's graphics (docs/design/u4/README.md, "What lets a priority be written"): a checked profile, what the player captured here, what SweetSpot worked
out from the game's own file, or a proposal of the research. Never a word a profile's file says of itself. Through the backend's own steps, on made-up games.
Usage: python3 tests/test_write_marks.py"""
import copy
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as B  # noqa: E402
from test_session_ids import GOAL, INI, R, S, T, m, play, plugin, rows, run  # noqa: E402

TESTS, ERRORS = [], []
FILE = "{user}/Docs/a.ini"
WORDS = "[Video]\nShadowQuality=High\nReflectionQuality=High\nTextureQuality=High\nEffectsQuality=High\nScreenWidth=1920\nScreenHeight=1080\n"
KEYS = [f"Video/{x}Quality" for x in ("Shadow", "Reflection", "Texture", "Effects")]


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


def entry(key, value, **k):
    return {"file": FILE, "format": "ini", "key": key, "value": value, "label": key, **k}


def game(fn=None, user=False, text=INI) -> int:
    """A made-up game with a profile nobody checked, that says what to write. user: it's in the player's own folder."""
    a = B.game(text=text)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    d["adapter_verified"] = False
    pr_of(d)["files"] = [entry(S, "0"), entry(R, "1")]  # (another than what's in its file)
    if fn:
        fn(d)
    f.unlink()
    to = (m.USER_PROFILES_DIR if user else m.PROFILES_DIR) / f"{a}.json"
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_text(json.dumps(d))
    return a


def bare(text=WORDS, keys=KEYS, **spec) -> int:
    """One with no profile: its file was found by searching."""
    a = B.game(text=text)
    (m.PROFILES_DIR / f"{a}.json").unlink()
    m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({"file": FILE, "format": "ini", "keys": keys, "engine": None, "method": "auto", "source": None, "rev": m.SPEC_REV, **spec}))
    return a


def pr_of(d) -> dict:
    return d["presets"][GOAL]


def tree(a) -> dict:
    """The game's files, its copies and journals, what was captured of it and what's noted as applied."""
    out = {}
    for root in (m.STEAM / f"steamapps/compatdata/{a}", m.BACKUP_DIR / str(a), m.CAPTURES_DIR, m.APPLIED_DIR, m.PROFILES_DIR, m.USER_PROFILES_DIR):
        for p in sorted(root.rglob("*")) if root.exists() else ():
            if p.is_file() and not p.name.endswith(".last.json") and (str(a) in p.name or str(a) in p.parent.parts or f"/{a}/" in str(p)):
                out[str(p)] = p.read_bytes()
    return out


def panel(a) -> dict:
    return run(m.Plugin().get_game(a, True))


async def queued(p, a, goal=GOAL, before_close=None):
    """Optimize with the game open: it's written as it closes."""
    said = {}

    def during(_s):
        said["_"] = True
    p._starts = {a: B.LAUNCH[a]}
    await p._on_start(a)
    said["queued"] = await p.queue_graphics(a, goal)
    if before_close:
        before_close()
    ses = p._sessions[a]
    ses["m0"] -= 720
    ses["boot0"] -= 720
    await p._on_exit(a)
    for _ in range(50):
        if not (m._get_last(a) or {}).get("gfx_pending"):
            break
        await m.asyncio.sleep(.02)
    if (m._get_last(a) or {}).get("gfx_pending"):
        await p._apply_queued(a, goal)
    return said["queued"]


def refused(a, name, others=False):
    """Not offered in the panel, nor written when it's asked for, now or as it closes. others: its other priorities may be."""
    text, before = B.file_of(a).read_bytes(), tree(a)
    ERRORS.clear()
    g = panel(a)
    eq([g["can_apply_graphics"], bool(g["eval"]["caps"]["graphics"]["writable"])], [others, False], f"{name}: the panel")
    eq(bool(m._optimal_table(a, GOAL).get("can_apply")), False, name)
    p = plugin()
    r = run(p.apply_graphics(a, GOAL))
    eq([r["ok"], r.get("error"), tree(a)], [False, m.tr("err.noVerifiedAdapter"), before], f"{name}: asked for directly")
    run(queued(p, a))
    eq([B.file_of(a).read_bytes(), tree(a), (m.BACKUP_DIR / str(a)).exists(), (m._get_last(a) or {}).get("gfx_pending"), ERRORS], [text, before, False, None, []], f"{name}: queued")


def written(a, name, want, before_close=None):
    """Offered and written, by itself and as the game closes, each with its copy."""
    ERRORS.clear()
    g = panel(a)
    eq([g["can_apply_graphics"], g["eval"]["caps"]["graphics"]["writable"]], [True, True], f"{name}: the panel")
    was = B.file_of(a).read_text()
    r = run(plugin().apply_graphics(a, GOAL))
    eq([r["ok"], want in B.file_of(a).read_text(), len(m._stamps(a))], [True, True, 1], f"{name}: {r}")
    B.file_of(a).write_text(was)
    run(queued(plugin(), a))
    eq([want in B.file_of(a).read_text(), ERRORS], [True, []], f"{name}: queued")


SAID = {"captured_at": lambda d: pr_of(d).update(captured_at="2026-01-01 10:00"), "engine_auto": lambda d: pr_of(d).update(engine_auto="Automático"),
        "engine_auto of Unreal": lambda d: pr_of(d).update(engine_auto="Unreal Engine"), "engine_auto of the research": lambda d: pr_of(d).update(engine_auto="IA"),
        "both": lambda d: pr_of(d).update(captured_at=True, engine_auto=True), "with how many": lambda d: pr_of(d).update(captured_at="x", captured_count=2),
        "a list": lambda d: pr_of(d).update(captured_at=[1], engine_auto={"a": 1})}


@test
def what_a_profile_says_of_itself():
    for user in (False, True):
        refused(game(user=user), f"nothing said, {user}")
        for name, fn in SAID.items():
            refused(game(fn, user), f"{name}, {user}")



@test
def the_player_s_own_capture():
    """Captured with SweetSpot's own button, on a profile nobody checked or on none: it's written, whatever the profile says; and once it's gone, it isn't."""
    for name, fn in {"nothing said": None, **SAID}.items():
        a = game(fn)
        eq(run(plugin().capture_preset(a, GOAL))["ok"], True, name)
        eq(panel(a)["profile"]["presets"][GOAL]["captured_at"] == json.loads((m.CAPTURES_DIR / f"{a}.json").read_text())[GOAL]["captured_at"], True, name)
        B.file_of(a).write_text(INI.replace("ShadowQuality=2", "ShadowQuality=1"))
        written(a, name, "ShadowQuality=2")
    a = game(SAID["captured_at"])
    run(plugin().capture_preset(a, GOAL))
    (m.CAPTURES_DIR / f"{a}.json").unlink()
    refused(a, "its capture gone")
    # captured for one priority, it's for that one
    a = game(lambda d: d["presets"].update(bateria={"files": [entry(S, "0")], "captured_at": "x"}))
    run(plugin().capture_preset(a, GOAL))
    before = tree(a)
    eq([run(plugin().apply_graphics(a, "bateria"))["ok"], tree(a)], [False, before])


@test
def what_sweetspot_works_out():
    """From the game's own file: a game with no profile, one whose profile doesn't say what to write, and Unreal's."""
    written(bare(), "found", "ShadowQuality=Low")
    a = game(lambda d: (d["capture"].update(keys=KEYS), d.update(presets={GOAL: {"settings": {"Shadows": "Low"}, "tdp_w": 12, "engine_auto": "x"}})), text=WORDS)
    written(a, "a profile without its settings", "ShadowQuality=Low")
    eq(panel(a)["profile"]["presets"][GOAL]["engine_auto"], "Automático")
    # one that says what to write in one priority: that one isn't, and the ones that are worked out are
    a = game(lambda d: (d["capture"].update(keys=KEYS), pr_of(d).update(files=[entry(KEYS[0], "Epic")], engine_auto="Automático")), text=WORDS)
    before = B.file_of(a).read_bytes()
    eq([run(plugin().apply_graphics(a, GOAL))["ok"], B.file_of(a).read_bytes() == before, run(plugin().apply_graphics(a, "bateria"))["ok"]], [False, True, True])
    import watch_bench as W
    a = W.bare({W.UE_FILE: W.unreal_text()})
    g = panel(a)
    eq([g["can_apply_graphics"], g["profile"]["presets"][GOAL]["engine_auto"], run(plugin().apply_graphics(a, "bateria"))["ok"]], [True, "Unreal Engine", True])


@test
def a_checked_profile():
    """As it was, whatever else it says; and only one that says it's checked with a yes."""
    for name, fn in {"nothing said": None, **SAID}.items():
        for user in (False, True):
            a = game(lambda d: (fn(d) if fn else None, d.update(adapter_verified=True)), user)
            pr = panel(a)["profile"]["presets"][GOAL]
            eq([k for k in ("captured_at", "captured_count", "engine_auto") if k in pr], [], name)
            written(a, f"{name}, {user}", "ShadowQuality=0")
    for said in ("false", "no", "true", 1, [0], {"a": 1}, None, 0):
        refused(game(lambda d: d.update(adapter_verified=said)), f"checked: {said!r}")


def proposal(a, change=None):
    """The research's, made and kept by its own steps."""
    spec = m._load_discovered(a)
    data = {"presets": {GOAL: {"changes": [{"key": KEYS[0], "value": "Low", "label": "Shadows", "text": "Low"}], "tdp_w": 12, "target_fps": 60, "summary": "x"}}}
    prof, dropped = m.research.to_profile(a, "Made up", spec, m._read_values(a, spec), data)
    eq(dropped, 0)
    if change:
        change(prof)
    m._research_store(a, prof)
    return prof


@test
def a_proposal_of_the_research():
    """The player asked for it and it's kept as theirs: it's written as ever. One that says something it never does isn't, nor any that comes with the plugin."""
    a = bare()
    proposal(a)
    eq(panel(a)["profile"]["presets"][GOAL]["engine_auto"], "IA")
    written(a, "a proposal", "ShadowQuality=Low")
    for name, fn in {"no research": lambda d: d.pop("research"), "another word": lambda d: pr_of(d).update(engine_auto="x"), "a setting its file doesn't have": lambda d: pr_of(d)["files"][0].update(key="Video/Other"),
                     "another file": lambda d: pr_of(d)["files"][0].update(file="{user}/Docs/b.ini"), "another format": lambda d: pr_of(d)["files"][0].update(format="kv"),
                     "a file it'd make": lambda d: pr_of(d)["files"][0].update(create=True), "one of them": lambda d: pr_of(d)["files"].append(entry("Video/Other", "1"))}.items():
        a = bare()
        proposal(a, fn)
        refused(a, name, others=True)
    a = bare()
    d = proposal(a)
    (m.USER_PROFILES_DIR / f"{a}.json").unlink()
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps(d))
    refused(a, "with the plugin", others=True)


@test
def nor_that_its_file_was_seen_in_use():
    """A copy that a game keeps of its settings, or of its saves, isn't written unless the game was seen writing it, or the player chose it: that's told by what was found here."""
    for said in ({"method": "manual"}, {"method": "aprendizaje"}, {"observed": True}, {"method": "manual", "observed": 1, "template": False}):
        for name in ("settings_template.ini", "Saves/a.ini"):
            where = f"{{user}}/Documents/Made/{name}"
            a = game(lambda d: (d["capture"].update(file=where, keys=KEYS, **said), d.update(presets={})), text=WORDS)
            f = B.file_of(a).parent.parent / "Documents/Made" / name
            f.parent.mkdir(parents=True)
            f.write_text(WORDS)
            g = panel(a)
            r = run(plugin().apply_graphics(a, GOAL))
            eq([r["ok"], r.get("code"), f.read_text() == WORDS, len(m._stamps(a)), m._seen_in_use(g["profile"]["capture"])], [False, "template", True, 0, False], f"{said} {name}")
            run(queued(plugin(), a))
            eq([f.read_text() == WORDS, len(m._stamps(a))], [True, 0], f"{said} {name}: queued")
            # and seen here, it is
            m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
            (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({"file": where, "format": "ini", "keys": KEYS, "method": "aprendizaje", "rev": m.SPEC_REV}))
            r = run(plugin().apply_graphics(a, GOAL))
            eq([r["ok"], "ShadowQuality=Low" in f.read_text()], [True, True], f"{said} {name}: {r}")


def lists(d, **said):
    """One priority says what to write, with its menu; the other one, nothing."""
    d["capture"].update(keys=KEYS)
    d.update(presets={GOAL: {"tdp_w": 12}, "calidad": {"files": [entry(KEYS[0], "77", options={"77": "Low", "78": "Medium", "79": "High", "80": "Ultra"})]}}, **said)


@test
def nor_by_way_of_another():
    """What a priority that can't be written says doesn't get to the file as the values of one that can."""
    for user in (False, True):
        for said in ({"checked": True}, {"checked": "no"}, {"checked": "menu", "adapter_verified": "true"}, {}):
            for how in ("now", "queued"):
                a = game(lambda d: lists(d, **said), user)
                p = plugin()
                run(p.apply_graphics(a, GOAL) if how == "now" else queued(p, a))
                eq([f"ShadowQuality={n}" in B.file_of(a).read_text() for n in (77, 78, 79, 80)], [False] * 4, f"{said} {user} {how}")
                eq(any(str(sc).count("78") for sc in m._scales(a, m._load_profile(a)["capture"], {KEYS[0]: "2"}, m._load_profile(a)).values()), False, f"{said}")
    a = game(lambda d: lists(d, checked=True, adapter_verified=True))
    eq([run(plugin().apply_graphics(a, GOAL))["ok"], "ShadowQuality=78" in B.file_of(a).read_text()], [True, True], "a checked one's is the game's scale, as ever")
    # nor its file, by way of a learned setting
    real = m._tune_get
    try:
        for ok in (False, True):
            a = game(lambda d: (d["capture"].update(keys=[*KEYS, "Video/MotionBlurQuality"]), d.update(adapter_verified=ok, presets={
                GOAL: {} if not ok else {"files": [entry(KEYS[0], "1")]}, "calidad": {"files": [entry("Video/MotionBlurQuality", "0", create=True) | {"file": "{user}/Docs/other.ini"}]}})), text=WORDS)
            m._tune_get = lambda x, g, *k, **kw: {"gfx": {"Video/MotionBlurQuality": "0"}} if g == GOAL else {}
            files = m._load_profile(a)["presets"][GOAL]["files"]
            eq([{f["file"] for f in files if f["key"] == "Video/MotionBlurQuality"}], [{"{user}/Docs/other.ini"} if ok else {FILE}], f"checked {ok}")
    finally:
        m._tune_get = real


@test
def nor_that_its_file_is_unreal_s():
    """It would add Unreal's keys to a file that isn't one. What was found here says it, or where the file is; and the section is one the file has."""
    for user in (False, True):
        for found in (False, True):
            for more in ({}, {"settings": {label: "Epic" for label in m.engines._CURATED_GROUP} | {"Display Resolution": "7777x6666"}}):
                a = game(lambda d: (d["capture"].update(keys=[*KEYS, "Player/bUseVSync"], engine="Unreal Engine"), d.update(presets={GOAL: {"tdp_w": 12, **more}})), user, WORDS)
                if found:
                    m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
                    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({"file": FILE, "format": "ini", "keys": KEYS, "engine": None, "method": "auto", "rev": m.SPEC_REV}))
                eq(run(plugin().apply_graphics(a, GOAL))["ok"], True)
                text = B.file_of(a).read_text()
                eq([x in text for x in ("Scalability", "sg.", "[Player]", "7777", "ShadowQuality=Low")], [False] * 4 + [True], f"{user} {found} {bool(more)}")
    import watch_bench as W
    said = [f"{W.SEC}/bUseVSync", *(f"ScalabilityGroups/sg.{g}" for g in W.GROUPS)]
    for engine, name in (("Unreal Engine", W.UE_FILE.replace("Windows", "WinGDK")), (None, W.UE_FILE)):
        a = W.bare({name: W.unreal_text()})
        cap = {"file": "{user}/" + name, "format": "ini", "keys": ["Player/bUseVSync", *said], "engine": "x"}
        (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": "Made up", "adapter_verified": False, "capture": cap, "presets": {}}))
        m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
        (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({**cap, "keys": said, "engine": engine, "method": "auto", "rev": m.SPEC_REV}))
        pr = m._load_profile(a)["presets"]["bateria"]
        eq([pr["engine_auto"], {f["key"].rpartition("/")[0] for f in pr["files"]} >= {W.SEC, "ScalabilityGroups"}, any(f["key"].startswith("Player/") for f in pr["files"])], ["Unreal Engine", True, False], name)


@test
def nor_what_an_unreal_game_has():
    """Some have a layer of their own over Unreal's groups. A profile that names it doesn't put it there."""
    import watch_bench as W
    layer = [f"{W.SEC}/OverallScalabilityOption", *(f"{W.SEC}/CustomScalabilityGroupSettings[{i}]" for i in range(12)), f"{W.SEC}/ResolutionScaling", f"{W.SEC}/bIsVSyncEnabled"]
    plain = "\n".join(x for x in W.unreal_text().split("\n") if "OverallScalabilityOption" not in x and "CustomScalability" not in x)
    for text, there in ((plain, False), (W.unreal_text(), True)):
        for folder in ("Windows", "WindowsNoEditor", "WindowsClient", "WinGDK", "Linux", "LinuxNoEditor", "LinuxClient"):
            name = f"AppData/Local/Made/Saved/Config/{folder}/GameUserSettings.ini"
            a = W.bare({name: text})
            cap = {"file": "{user}/" + name, "format": "ini", "keys": [f"{W.SEC}/bUseVSync", *layer]}
            (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": "Made up", "adapter_verified": False, "capture": cap, "presets": {}}))
            eq([m._load_profile(a)["presets"][GOAL]["engine_auto"], run(plugin().apply_graphics(a, GOAL))["ok"]], ["Unreal Engine", True], folder)
            now = m._expand(cap["file"], a).read_text()
            eq([x in now for x in ("CustomScalabilityGroupSettings[0]", "OverallScalabilityOption", "ResolutionScaling", "bIsVSyncEnabled")], [there, there, False, False], f"{folder} {there}")
            eq(["sg.ShadowQuality=" in now, now != text, len(m._stamps(a))], [True, True, 1], f"{folder}: written, with its copy")
            before = now
            B.LAUNCH[a] = a
            m._expand(cap["file"], a).write_text(text)
            run(queued(plugin(), a))
            eq(m._expand(cap["file"], a).read_text(), before, f"{folder}: queued")
            eq(panel(a)["can_apply_graphics"], True)
            # and one a search found, with no profile
            b = W.bare({name: text})
            m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
            (m.DISCOVERED_DIR / f"{b}.json").write_text(json.dumps({**cap, "engine": "Unreal Engine", "method": "auto", "rev": m.SPEC_REV}))
            eq([m._load_profile(b)["presets"][GOAL]["engine_auto"], run(plugin().apply_graphics(b, GOAL))["ok"], "sg.ShadowQuality=" in m._expand(cap["file"], b).read_text()], ["Unreal Engine", True, True], folder)


@test
def nor_a_file_only_named_like_unreal_s():
    """GameUserSettings.ini somewhere under Saved/Config, or in a platform's own folder, with nothing of Unreal in it: it isn't Unreal's for its name. Whatever the profile says."""
    import watch_bench as W
    texts = {"nothing of it": ("[Preferences]\nLanguage=es\n", ["Preferences/Language"]), "only a section": ("[/Script/Made.Notes]\nLanguage=es\n", ["/Script/Made.Notes/Language"]), "a setting somewhere else": ("[/Script/Made.Notes]\nLanguage=es\n[Preferences]\nFullscreenMode=1\nsg.ShadowQuality=3\n", ["/Script/Made.Notes/Language"]),
             "another section, two spaces in": ("[/Script/Made.Notes]\nTitle=abc\n  [Preferences]\nLanguage=es\nFullscreenMode=1\n", ["Preferences/Language"]),
             "another section, a tab in": ("[/Script/Made.Notes]\nTitle=abc\n\t[Preferences]\t\nLanguage=es\nFullscreenMode=1\n", ["Preferences/Language"]),
             "only its words": ("[Preferences]\nLanguage=es\nNote=ScalabilityGroups /Script/Engine\n", ["Preferences/Language"])}
    places = [("Other/Preferences", x) for x in texts] + [("Archive/OldGame", x) for x in texts] + [(f, x) for f in ("Windows", "WindowsNoEditor", "WindowsClient", "WinGDK", "LinuxNoEditor", "Linux", "WindowsArchiveCopy", "WindowsPreferences", "Other") for x in texts]
    places += [(f, None) for f in ("Other/Preferences", "Archive/OldGame", "Archive/WinGDK", "WinGDK/Old", "Windows/Old", "WindowsArchiveCopy", "WindowsPreferences", "Windows_old", "Other", "")]  # an old copy of a real one isn't in its place either
    for folder, what in places:
        for claims, found in ((None, True), ({}, False), ({"engine": "Unreal Engine"}, False), ({}, True), ({"engine": "Unreal Engine"}, True)):  # found: a search did, and it goes by the name
            for user in (False, True):
                text, keys = texts[what] if what else (W.unreal_text(), ["Preferences/Language"])
                name = "/".join(x for x in ("AppData/Local/Made/Saved/Config", folder, "GameUserSettings.ini") if x)
                a = W.bare({name: text})
                to = m.USER_PROFILES_DIR if user else m.PROFILES_DIR
                to.mkdir(parents=True, exist_ok=True)
                (to / f"{a}.json").write_text(json.dumps({"appid": a, "name": "Made up", "adapter_verified": False, "capture": {"file": "{user}/" + name, "format": "ini", "keys": keys, **(claims or {})}, "presets": {}}))
                if claims is None:  # no profile at all: only what the search said
                    (to / f"{a}.json").unlink()
                if found:
                    m.DISCOVERED_DIR.mkdir(parents=True, exist_ok=True)
                    (m.DISCOVERED_DIR / f"{a}.json").write_text(json.dumps({"file": "{user}/" + name, "format": "ini", "keys": keys, "engine": "Unreal Engine", "method": "auto", "rev": m.SPEC_REV}))
                f, B.LAUNCH[a] = m._expand("{user}/" + name, a), a
                ERRORS.clear()
                g, said = panel(a), f"{folder} {what} {claims} {user} {found}"
                eq([g["can_apply_graphics"], bool(g["eval"]["caps"]["graphics"]["writable"]), g["proposals"]], [False, False, {}], f"{said}: the panel")
                r = run(plugin().apply_graphics(a, GOAL))
                run(queued(plugin(), a))
                eq([r["ok"], f.read_bytes(), (m.BACKUP_DIR / str(a)).exists(), ERRORS], [False, text.encode(), False, []], f"{said}: {r}")


@test
def unreal_s_file_in_its_other_shapes():
    """What a real one may look like, and what isn't one."""
    keys = "ResolutionSizeX=1920\nbUseVSync=True\n"
    for text, is_ in ((f"[/Script/Engine.GameUserSettings]\n{keys}", True), (f"[/Script/Made.MadeSettings]\n\n; a note\nLanguage=es\n{keys}", True), (f"[/Game/Core/BP_Settings.BP_Settings_C]\n{keys}", True),
                      ("[/Script/Made.MadeSettings]\nLastUserConfirmedResolutionSizeX=1920\n", True), ("[/Script/Made.MadeSettings]\nLastConfirmedFullscreenMode=1\n", True), ("[ScalabilityGroups]\nsg.ShadowQuality=3", True),
                      (f"[Empty]\n[/Script/Made.MadeSettings]\n{keys}", True), ("", False), (keys, False), (f"[/home/x]\n{keys}", False), (f"[Preferences]\n{keys}", False), ("[/Script/Made.Notes]\nLanguage=es\n", False),
                      ("[/Script/Made.Notes]\nLanguage=es\n[Video]\nbUseVSync=True\n", False), ("; [ScalabilityGroups]\n; sg.ShadowQuality=3\n", False),
                      # sections are told as the file's read: with spaces and tabs around
                      *((f"[/Script/Made.Notes]\nTitle=abc\n{x}[Preferences]{y}\nLanguage=es\n{keys}sg.ShadowQuality=3\n", False) for x in ("", "  ", "\t", " \t ") for y in ("", "  ", "\t")),
                      *((f"[Preferences]\nLanguage=es\n{x}[/Script/Made.MadeSettings]{y}\n{x}ResolutionSizeX{y}={y}1920\n", True) for x in ("", "  ", "\t", " \t ") for y in ("", "  ", "\t")),
                      *((f"[Preferences]\nLanguage=es\n{x}[ScalabilityGroups]{y}\n{x}sg.ShadowQuality{y}=3\n", True) for x in ("", "  ", "\t") for y in ("", "  ", "\t")),
                      (f"[/Script/Made.Notes]\nTitle=abc\n[Preferences] ; mine\n{keys}", False), (f"[/Script/Made.Notes]\n[Preferences\n{keys}", False), ("[/Script/Made.Notes]\n[]\nbUseVSync=True\n", False),
                      ("[/Script/Made.Notes]\nMyFullscreenMode=1\nTitle=bUseVSync=1\n;bUseVSync=1\n", False), ("[ScalabilityGroups]\nbUseVSync=True\n", False), ("[/Script/Made.Notes]\nsg.ShadowQuality=3\n", False)):
        for form in (text, text.replace("\n", "\r\n"), "\ufeff" + text):
            eq(m.engines.unreal_inside(form), is_, repr(form))
            if is_ and form == text:  # told as they're read
                at = [k for s in re.findall(r"\[([^\]\n]+)\]", text) for k in (f"{s}/ResolutionSizeX", f"{s}/sg.ShadowQuality", f"{s}/LastUserConfirmedResolutionSizeX", f"{s}/LastConfirmedFullscreenMode")]
                assert any(m._get_ini(text, k) is not None for k in at), text


@test
def an_indented_file_of_unreal_s_is_written_in_place():
    """With its sections and settings two spaces or a tab in: it's Unreal's, and nothing's said twice."""
    import watch_bench as W
    for by in ("  ", "\t"):
        a = W.bare({W.UE_FILE: "".join(f"{by}{x}\n" if x else "\n" for x in W.unreal_text().split("\n"))})
        B.LAUNCH[a] = a
        eq([panel(a)["can_apply_graphics"], run(plugin().apply_graphics(a, GOAL))["ok"]], [True, True])
        text = m._expand("{user}/" + W.UE_FILE, a).read_text()
        eq([text.count("[ScalabilityGroups]"), text.count(f"[{W.SEC}]"), text.count("sg.ShadowQuality=")], [1, 1, 1], repr(by))


@test
def another_engine_it_says_goes_on_holding_it_back():
    """Of Unity it isn't known what its resolution and its textures mean: a profile that says it's one has them left alone."""
    text, keys = "[Video]\nScreenWidth=1920\nScreenHeight=1080\nTextureQuality=3\n", ["Video/ScreenWidth", "Video/ScreenHeight", "Video/TextureQuality"]
    a = game(lambda d: (d["capture"].update(keys=keys, engine="Unity"), d.update(presets={})), text=text)
    refused(a, "Unity")
    eq([run(plugin().apply_graphics(a, x))["ok"] for x in m.PRESETS], [False] * 4)
    eq(B.file_of(a).read_text(), text)


@test
def nor_that_two_settings_are_one():
    """What goes together is learned and written together."""
    for ok in (False, True):
        a = game(lambda d: (d["capture"].update(keys=KEYS), d.update(adapter_verified=ok, menu_names={"Shadow": "Uno", "Effects": "Uno"}, presets={
            "calidad": {"files": [entry(k, "High") | {"label": "Same"} for k in KEYS[1:3]]}, GOAL: {"tdp_w": 12}})), text=WORDS)
        rows_ = m._optimal_table(a, GOAL)["rows"]
        eq([sorted(r.get("also") or [] for r in rows_ if r["key"] in KEYS[1:3])], [[[KEYS[2]]] if ok else [[], []]], f"checked {ok}")


@test
def unreal_s_levels():
    """A profile that says a level for each group, and no settings: they're worked out as Unreal's own keys."""
    import watch_bench as W
    words = {label: "Low" for label in m.engines._CURATED_GROUP}
    a = W.bare({W.UE_FILE: W.unreal_text()})
    (m.PROFILES_DIR / f"{a}.json").write_text(json.dumps({"appid": a, "name": "Made up", "adapter_verified": False, "presets": {GOAL: {"settings": words, "engine_auto": "x", "tdp_w": 12}}}))
    pr = panel(a)["profile"]["presets"][GOAL]
    eq([pr["engine_auto"], run(plugin().apply_graphics(a, GOAL))["ok"], "sg.ShadowQuality=0" in m._expand(m._load_profile(a)["capture"]["file"], a).read_text()], [m.tr("engine.unrealCurated"), True, True])


@test
def what_let_it_be_written_has_to_be_there_still():
    """The capture is taken out as it waits for the game to close, and the profile says the very same values: they're the ones accepted, and nobody lets them be written any more."""
    for early in (True, False):
        a = game(lambda d: (pr_of(d).update(files=[entry(S, "2"), entry(R, "3")]), d["capture"].update(keys=[S, R]), SAID["captured_at"](d)))
        run(plugin().capture_preset(a, GOAL))
        B.file_of(a).write_text(INI.replace("ShadowQuality=2", "ShadowQuality=1"))
        text, p = B.file_of(a).read_bytes(), plugin()
        gone = lambda: (m.CAPTURES_DIR / f"{a}.json").unlink(missing_ok=True)  # noqa: E731
        if early:
            async def closed(_a, *x, **k):
                gone()
                return True
            p._wait_closed = closed
            r = run(p.apply_graphics(a, GOAL))
        else:  # and at the last moment, with the copy made
            snap = m._snapshot
            try:
                m._snapshot = lambda *x, **k: (snap(*x, **k), gone())[0]
                r = run(p.apply_graphics(a, GOAL))
            finally:
                m._snapshot = snap
        eq([r["ok"], r["error"], B.file_of(a).read_bytes() == text, len(m._stamps(a))], [False, m.tr("err.noVerifiedAdapter"), True, 0], f"{early}")
    a = game(SAID["captured_at"])
    run(plugin().capture_preset(a, GOAL))
    B.file_of(a).write_text(INI.replace("ShadowQuality=2", "ShadowQuality=1"))
    text = B.file_of(a).read_bytes()
    run(queued(plugin(), a, before_close=lambda: (m.CAPTURES_DIR / f"{a}.json").unlink()))
    eq([B.file_of(a).read_bytes() == text, len(m._stamps(a))], [True, 0], "queued")


@test
def what_else_is_worked_out_here():
    """What the panel tells of a priority (learned, changed by the player, started from another) isn't believed from its file either."""
    marks = {"captured_count": 3, "like": "bateria", "like_why": "measured", "overridden": 2, "target_user": True, "tdp_profile": 5, "tdp_tuned": True, "tdp_new": True, "tdp_estimate": "context",
             "tdp_first": {"from": "x"}, "tdp_before": 9, "fitted": ["ShadowQuality"]}
    a, b = game(lambda d: d.update(adapter_verified=True)), game(lambda d: (d.update(adapter_verified=True), pr_of(d).update(marks)))
    one, two = (panel(x)["profile"]["presets"][GOAL] for x in (a, b))
    eq(two, one)
    a = game(lambda d: (d.update(adapter_verified=True), pr_of(d)["files"][0].update(tuned_new=True)))
    eq(any(r.get("tuned") for r in panel(a)["diffs"][GOAL]), False)
    # with it, a value changed after it was accepted wouldn't be told
    eq(m._proposal(m._load_profile(b), GOAL), m._proposal(m._load_profile(a), GOAL))
    for bad in ("x", 5, [1], None):
        a = game(lambda d: d["presets"].update(bateria=copy.deepcopy(bad)))
        d = {**json.loads((m.PROFILES_DIR / f"{a}.json").read_text()), "_source": "incluido"}
        m._its_own_word(d, None)
        eq(d["presets"]["bateria"], bad, "another shape is left as it is")


@test
def and_the_session_is_measured():
    for name, fn in SAID.items():
        a = game(fn)
        ERRORS.clear()
        run(play(plugin(), a))
        eq([rows(a)[0]["fps"], ERRORS, len(m._stamps(a))], [60, [], 0], name)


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
