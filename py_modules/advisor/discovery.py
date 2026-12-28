"""Detects where a game stores its graphics settings.

Supported formats (keys):
  ini       "Section/Key"              Unreal (GameUserSettings.ini) and generic .ini/.cfg
  kv        "Key"                      "Key value" or "Key = value" lines
  json      "a.b.c"                    dotted path
  xml_elem  "Tag"                      <Tag>value</Tag> (first match)
  vdf       "setting.x"                Valve's "Key" "Value" lines inside { } (CS2, Dota 2, Apex, Portal 2)
  options   "/group|Name"              JSON where each setting is an entry with its value and, often, the list of
                                       values it takes (REDengine: Cyberpunk 2077)
  reg       "Software\\\\X\\\\Y|Value"     Wine registry (user.reg), Unity games
"""
import html
import json
import os
import re
from pathlib import Path

from . import installs, names
from .i18n import tr

GFX = re.compile(
    r"(quality|shadow|textur|resol|fps|framerate|frame_?rate|frame_?limit|vsync|v_sync|antialias|anti_?alias|"
    r"(^|[^a-z])(aa|msaa|fxaa|taa|smaa|tsr|dof|gi|ssr|ao)([^a-z]|$)|fsr|dlss|xess|upscal|sharpen|reflect|lod|detail|"
    r"effect|raytrac|ray_?trac|rtx|hwrt|bloom|blur|occlusion|ssao|gtao|hbao|fov|width|height|window|fullscreen|"
    r"display_?mode|graphic|render|scale|preset|tessel|fog|particle|foliage|grass|vegetation|water|view_?dist|"
    r"draw_?dist|anisotr|filter|post_?process|depth_?of|lens|chromatic|grain|hdr|refresh|screenmanager|volumetric|"
    r"cloud|terrain|geometry|mesh|physics|crowd|density|lighting|illumination|scalability|^sg\.|frame_?gen|"
    r"dynamic_?res|vrr|latency|reflex|antilag|anti_?lag|sync|low_?spec|low_?power|potato|battery_?sav)",
    re.I,
)
NOT_GFX = re.compile(
    r"(volume(?!tric)|audio|sound|music|voice|subtitle|language|locale|keybind|binding|sensitiv|invert|vibration|rumble|"
    r"account|telemetry|crossplay|tutorial|controller|steering|narration|colou?r_?blind|gamma|brightness|"
    r"session|installation|newzoo|analytics|position_?[xy]|window_?position|last_?camera|chat|tts|"
    r"screen_?reader|camera_?shake|hud|crosshair|center_?dot|font|cursor|mute|filter_?flags|win_?left|win_?top|"
    r"ui_?opt|chroma_?effect|safe_?zone|debug|profiler|"
    r"^st_(particles|physics|sounds|tracks|net_props|motions_hud)$)",  # 4A Engine (Metro): statistics on screen
    re.I,
)

SKIP_DIRS = re.compile(
    r"/(microsoft|temp|cache|caches|crash\w*|logs?|sentry\S*|\.sentry-native|dxvk|vkd3d|nvidia|webcache|"
    r"shadercache|epic games|epic online services|battle\.net|ea desktop|electronic arts|origin|ubisoft|"
    r"ubisoft game launcher|steam|unrealengine/common|gog\.com|galaxy|discord|chromium|cef\w*|"
    r"d3dscache|amd|intel|mesa_shader_cache)(/|$)",
    re.I,
)
TEXT_EXT = {".ini", ".cfg", ".txt", ".json", ".xml", ".conf", ".config", ".prefs", ".settings", ""}
NAME_HINT = re.compile(r"(setting|config|pref|option|graphic|video|display|user\.cfg|engine|gameusersettings|"
                       r"localprefs|options)", re.I)
REG_SYSTEM = re.compile(
    r"^Software\\\\(Wine|Microsoft|Classes|Valve|Policies|Chromium|Google|Epic Games|Electronic Arts|EA Games|"
    r"Origin|Blizzard Entertainment|Battle\.net|Ubisoft|Thrustmaster|Khronos|AMD|ATI|NVIDIA|Intel|Mozilla|"
    r"Apple|GOG\.com|Rockstar Games|System|Fonts|Codeweavers|Mesa)", re.I)

MAX_SIZE = 512 * 1024


def hinted(name: str) -> bool:
    """A file named as settings, in English or in the player's language (names.py)."""
    return bool(NAME_HINT.search(name)) or names.settings(name)

# A copy the game ships or keeps aside, not the file it reads and writes: defaults, templates, examples, backups.
# Matched as whole words of the file's name (DefaultSettings, settings_template, config.example). A folder counts only
# when its whole name says so (Templates/, Backup/, Defaults/): words inside a folder name are too often the game's or
# studio's own ("Divinity Original Sin 2", "Old World") or a profile ("Profiles/Default").
TEMPLATE_WORDS = {"default", "defaults", "template", "templates", "example", "examples", "sample", "samples",
                  "stock", "factory", "orig", "original", "backup", "backups", "bak", "old", "copy", "dist"}
TEMPLATE_DIRS = {"template", "templates", "example", "examples", "sample", "samples", "backup", "backups",
                 "defaults", "default settings", "default config"}
# A saved game, not the settings: a folder kept for them (Unreal's "Saved" and Windows'
# "Saved Games", which holds settings too, aren't) or a file named as one
SAVE_DIRS = {"save", "saves", "savegame", "savegames", "savedata", "autosave", "autosaves", "saveslots"}
SAVE_WORDS = {"save", "saves", "savegame", "autosave", "quicksave", "savedata"}
SAME_TIME_S = 60  # two files written within a minute of each other: their times say nothing about which one is used


def _words(name: str) -> set:
    return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)}


def looks_template(path, root=None, skip: int = 0) -> bool:
    """A default, template, example or backup copy: by its name or, given the search root, by a folder between the
    root and the file named only that (skip: folders right under the root that don't count)."""
    p = Path(path)
    if _words(p.stem) & TEMPLATE_WORDS or names.template_file(p.stem, bool(NAME_HINT.search(p.name))):
        return True
    if root is None:
        return False
    try:
        parts = p.relative_to(root).parts[skip:-1]
    except ValueError:
        return False
    return any(_template_dir(x) for x in parts)


def looks_save(path, root=None, install_dir=None) -> bool:
    """A saved game's file, by its name or by a folder between the search root and it. The game's own folders (its install
    folder, and the first one in the user's) tell a title with a number from a slot."""
    p = Path(path)
    try:
        parts = p.relative_to(root).parts[:-1] if root is not None else ()
    except ValueError:
        parts = ()
    users = root is not None and Path(root).name in ("Documents", "Local", "LocalLow", "Roaming", "Saved Games")
    own = 1 if users and parts and parts[0].lower() == "my games" else 0  # (Windows' own folder for them)
    titles = [Path(install_dir).name] if install_dir else []
    titles += (list(parts[own:own + 1]) if users else [Path(root).name]) if root is not None else []
    english = bool(NAME_HINT.search(p.name))
    if _words(p.stem) & SAVE_WORDS or names.save_file(p.stem, english, titles):
        return True
    return any(re.sub(r"[^a-z]", "", x.lower()) in SAVE_DIRS or names.save_dir(x, english, users and i <= own, titles)
               for i, x in enumerate(parts))


def template_at(path, prefix: Path, install_dir, native=()) -> bool:
    """looks_template() with the folders between the game's search root and the file: the same check a search makes
    (a file kept from an earlier version, or about to be written, is judged as a new search would judge it)."""
    root, skip, _ = _root_of(Path(path), Path(prefix), install_dir, native)
    return looks_template(path, root, skip)


def save_at(path, prefix: Path, install_dir, native=()) -> bool:
    """looks_save() with the folders between the game's search root and the file."""
    return looks_save(path, _root_of(Path(path), Path(prefix), install_dir, native)[0], install_dir)


def in_scope(path, prefix: Path, install_dir, native=()) -> bool:
    """The file is in this install's own folders (its prefix, its install folder, its native folders), also once
    every link is followed: never written otherwise."""
    p = Path(path)
    for base in [Path(prefix)] + ([Path(install_dir)] if install_dir else []) + [Path(d) for d in native]:
        if p.is_relative_to(base):
            return ".." not in p.parts and installs.inside(p, base)
    return False


def _template_dir(name: str) -> bool:
    """A folder named as a copy: its whole name (Templates, Backup, Defaults), a copy word with a number or date
    (Backup_2023, Backup (1)), or a name ending in one (Config.bak, settings_backup)."""
    n = re.sub(r"[\s_\-.()]+", " ", name).strip().lower()
    if n in TEMPLATE_DIRS or names.template_dir(name):
        return True
    w = re.findall(r"[a-z]+|\d+", n)
    if not w:
        return False
    if w[-1] in ("bak", "backup", "backups"):
        return True
    return w[0] in TEMPLATE_DIRS and all(x.isdigit() for x in w[1:])


def is_gfx(key: str) -> bool:
    k = key.replace(" ", "_")
    return bool(GFX.search(k)) and not NOT_GFX.search(k)


# --------------------------------------------------------------- reading

def read_text(path: Path) -> str:
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read().replace("\r\n", "\n")


_VDF_LINE = re.compile(r'^([ \t]*"([^"\n]+)"[ \t]+")([^"\n]*)(")', re.M)


def get_vdf(text: str, key: str):
    return next((m.group(3) for m in _VDF_LINE.finditer(text) if m.group(2) == key), None)


def set_vdf(text: str, key: str, value) -> str:
    m = next((m for m in _VDF_LINE.finditer(text) if m.group(2) == key), None)
    if not m:
        raise ValueError(tr("err.keyNotFound", key=key))
    return text[:m.start(3)] + str(value).strip('"') + text[m.end(3):]


def _is_options(data) -> bool:
    groups = data.get("data") if isinstance(data, dict) else None
    return isinstance(groups, list) and bool(groups) and all(
        isinstance(g, dict) and "group_name" in g and isinstance(g.get("options"), list) for g in groups)


def _options(text: str) -> dict:
    """{"/group|Name": entry} of the graphics and display groups."""
    return {f"{g['group_name']}|{o['name']}": o for g in json.loads(text.lstrip("\ufeff"))["data"]
            if re.match(r"/?(graphics|video)\b", g["group_name"], re.I)
            for o in g["options"] if isinstance(o, dict) and "name" in o and "value" in o}


def get_option(text: str, key: str):
    return (_options(text).get(key) or {}).get("value")


def set_option(text: str, key: str, value) -> str:
    """Change one entry in place, its position in the list included: the rest of the file stays as the game wrote it."""
    cur = _options(text).get(key)
    if cur is None:
        raise ValueError(tr("err.keyNotFound", key=key))
    if type(value) is type(cur["value"]) and value == cur["value"]:
        return text
    new = {"value": value}
    if "index" in cur:
        values = cur.get("values") or []
        if value in values:
            new["index"] = values.index(value)
        elif key.endswith("|QuickPresets") and value == "Custom":  # its list isn't in the file; Custom is the first
            new["index"] = 0
        else:
            raise ValueError(tr("err.keyNotFound", key=f"{key}={value}"))
    group, _, name = key.partition("|")
    start = re.search(rf'"group_name"\s*:\s*{re.escape(json.dumps(group))}', text).end()
    obj = re.compile(rf'\{{[^{{}}]*"name"\s*:\s*{re.escape(json.dumps(name))}[^{{}}]*\}}').search(text, start)
    body = obj.group(0)
    for k, v in new.items():
        body = re.sub(rf'("{k}"\s*:\s*)("(?:[^"\\]|\\.)*"|[^,\s}}]+)',
                      lambda m, v=v: m.group(1) + json.dumps(v, ensure_ascii=False), body, count=1)
    out = text[:obj.start()] + body + text[obj.end():]
    if _options(out) != {**_options(text), key: {**cur, **new}}:
        raise ValueError(tr("err.keyNotFound", key=key))
    return out


def settable(text: str, key: str) -> bool:
    """False for an entry that has a position in a list the file doesn't give (resolution, upscaler mode)."""
    o = _options(text).get(key) or {}
    return "index" not in o or o["value"] in (o.get("values") or [])


def option_lists(text: str) -> dict:
    """{key: [values, in the game's order]} the file itself gives."""
    return {k: o["values"] for k, o in _options(text).items()
            if isinstance(o.get("values"), list) and len(o["values"]) > 1 and o["value"] in o["values"]}


def detect_format(path: Path, text: str):
    s = text.lstrip("﻿").strip()
    ext = path.suffix.lower()
    if ext == ".json" or (s.startswith("{") and s.endswith("}")):
        try:
            return "options" if _is_options(json.loads(s)) else "json"
        except ValueError:
            pass
    if ext in (".xml", ".config") or s.startswith("<"):
        elem = bool(re.search(r"<(\w+)>[^<>\n]{0,64}</\1>", s))
        attr = bool(re.search(r'<\w+\b[^>]*\b(value|dynamicValue)\s*=\s*"', s))
        if elem and attr:  # both in one file: Red Dead Redemption 2 has its qualities as elements, GTA V none
            n = {f: len(gfx_keys(f, parse_keys(f, s))) for f in ("xml_elem", "xml_attr")}
            return "xml_elem" if n["xml_elem"] >= min(3, n["xml_attr"]) else "xml_attr"
        return "xml_elem" if elem else "xml_attr" if attr else None
    if re.match(r'(\s*//.*\n)*\s*"[^"\n]+"\s*\{', s) and _VDF_LINE.search(s):
        return "vdf"
    if re.search(r"^\s*\[[^\]]+\]\s*$", s, re.M) and re.search(r"^\s*[^;#\s][^=\n]*=", s, re.M):
        return "ini"
    if re.search(r"^\s*[A-Za-z_][\w.\- ]*(\s*=\s*|\s+)\S", s, re.M):
        return "kv"
    return None


def parse_keys(fmt: str, text: str) -> dict:
    """All keys → (raw) value of a file."""
    out = {}
    if fmt == "ini":
        sec = ""
        for line in text.splitlines():
            st = line.strip()
            if not st or st[0] in ";#":
                continue
            if st.startswith("[") and st.endswith("]"):
                sec = st[1:-1]
                continue
            if "=" in st:
                k, _, v = st.partition("=")
                out.setdefault(f"{sec}/{k.strip()}", v.strip())
    elif fmt == "kv":
        for line in text.splitlines():
            m = re.match(r"^\s*([A-Za-z_][\w.\-]*)(?:\s*=\s*|\s+)(.*)$", line)
            if m and not line.lstrip().startswith(("#", ";", "//")):
                out.setdefault(m.group(1), m.group(2).strip())
    elif fmt == "json":
        def walk(node, prefix):
            if isinstance(node, dict):
                for k, v in node.items():
                    if "." in str(k):
                        continue
                    walk(v, f"{prefix}.{k}" if prefix else str(k))
            elif not isinstance(node, list):
                out[prefix] = node
        walk(json.loads(text.lstrip("﻿")), "")
    elif fmt == "vdf":
        for m in _VDF_LINE.finditer(text):
            out.setdefault(m.group(2), m.group(3))
    elif fmt == "options":
        out = {k: o["value"] for k, o in _options(text).items()}
    elif fmt == "xml_elem":
        for m in re.finditer(r"<(\w+)>([^<>\n]{0,64})</\1>", text):
            out.setdefault(m.group(1), m.group(2))
    elif fmt == "xml_attr":
        # <option id="X" value="1"/> → option[id=X]@value ;  <Tag value="1"/> → Tag@value
        for m in re.finditer(r"<(\w+)\b([^<>]*?)/?>", text):
            tag, attrs = m.group(1), dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', m.group(2)))
            base = f'{tag}[id={attrs["id"]}]' if "id" in attrs else tag
            for a in ("value", "dynamicValue"):
                if a in attrs and (a == "value" or attrs.get("isDynamic") == "1"):
                    out.setdefault(f"{base}@{a}", attrs[a])
    return out


def every_pair(fmt: str, text: str) -> list:
    """[(key, value)] of a file as parse_keys names them, each time they're there: which one the game goes by when it's written
    twice isn't known. Only to look at what a file hints: what's read and written goes on being parse_keys' and the getters'."""
    if fmt in ("json", "options"):
        out = []

        def walk(node, prefix):
            if isinstance(node, tuple):  # an object, with its repeated names
                named, says = dict(node[0]), None
                if "value" in named and (n := next((named[k] for k in ("name", "id", "key") if isinstance(named.get(k), str)), None)):
                    says = ("name", "id", "key", "value")  # a setting that says its own name: that name is no other's value
                    out.extend((n, v) for k, v in node[0] if k == "value" and not isinstance(v, (tuple, list)))
                for k, v in node[0]:
                    if says and k in says and not isinstance(v, (tuple, list)):
                        continue
                    walk(v, f"{prefix}.{k}" if prefix else str(k))
            elif isinstance(node, list):
                for v in node:
                    walk(v, prefix)
            elif prefix:
                out.append((prefix, node))
        walk(json.loads(text.lstrip("\ufeff"), object_pairs_hook=lambda pairs: (pairs,)), "")
        return out
    out, sec = [], ""
    if fmt == "ini":
        for line in text.splitlines():
            st = line.strip()
            if st.startswith("[") and st.endswith("]"):
                sec = st[1:-1]
            elif st and st[0] not in ";#" and "=" in st:
                k, _, v = st.partition("=")
                out.append((f"{sec}/{k.strip()}", v.strip()))
    elif fmt == "kv":
        for line in text.splitlines():
            m = re.match(r"^\s*([A-Za-z_][\w.\-]*)(?:\s*=\s*|\s+)(.*)$", line)
            if m and not line.lstrip().startswith(("#", ";", "//")):
                out.append((m.group(1), m.group(2).strip()))
    elif fmt == "vdf":
        out = [(m.group(2), m.group(3)) for m in _VDF_LINE.finditer(text)]
    elif fmt == "xml_elem":
        out = [(m.group(1), m.group(2)) for m in re.finditer(r"<(\w+)>([^<>\n]{0,64})</\1>", text)]
    elif fmt == "xml_attr":
        for m in re.finditer(r"<(\w+)\b([^<>]*?)/?>", text):
            attrs = dict(re.findall(r'(\w+)\s*=\s*"([^"]*)"', m.group(2)))
            base = f'{m.group(1)}[id={attrs["id"]}]' if "id" in attrs else m.group(1)
            out += [(f"{base}@{a}", attrs[a]) for a in ("value", "dynamicValue") if a in attrs and (a == "value" or attrs.get("isDynamic") == "1")]
    return out


_XML_TAG = re.compile(r"""<([^\s<>/="'&!?]+)((?:\s+[^\s<>/="'&]+\s*=\s*(?:"[^"<]*"|'[^'<]*'))*)\s*(/?)>""")
_XML_ATTR = re.compile(r"""([^\s<>/="'&]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_XML_END = re.compile(r"</([^\s<>/]+)\s*>")


def xml_elements(text: str) -> list:
    """[(tag, [(attribute, value)], what it says itself)] of a whole XML file, in one go: comments say nothing, CDATA does, and values are as written (no entity is ever resolved,
    from the file or from outside). ValueError if it isn't well formed, or declares a DOCTYPE, whose entities and defaults could say otherwise. Only to know what's really there: reading and writing are the getters'."""
    text = text.lstrip("\ufeff")
    out, open_, at, roots = [], [], 0, 0
    while at < len(text):
        lt = text.find("<", at)
        said, at = text[at:lt if lt >= 0 else len(text)], lt if lt >= 0 else len(text)
        if text.startswith("<![CDATA[", at) and open_:
            end = text.index("]]>", at)
            said, at = said + text[at + 9:end], end + 3
        elif text.startswith("<!--", at):
            at = text.index("-->", at + 4) + 3
        elif text.startswith("<?", at):
            at = text.index("?>", at) + 2
        elif m := _XML_END.match(text, at):
            if not open_ or out[open_[-1]][0] != m.group(1):
                raise ValueError("a tag that closes another")
            out[open_.pop()][2].append(said)
            said, at = "", m.end()
        elif m := _XML_TAG.match(text, at):
            if open_:
                out[open_[-1]][2].append(said)
            elif said.strip():
                raise ValueError("something said outside")
            else:
                roots += 1
            said = ""
            attrs = [(a, v or w) for a, v, w in _XML_ATTR.findall(m.group(2))]
            if len({a for a, _ in attrs}) != len(attrs):
                raise ValueError("an attribute said twice")
            out.append((m.group(1), attrs, []))
            if not m.group(3):
                open_.append(len(out) - 1)
            at = m.end()
        elif at < len(text):
            raise ValueError("no XML, or one with a DOCTYPE")
        if open_:
            out[open_[-1]][2].append(said)
        elif said.strip():
            raise ValueError("something said outside")
    if open_ or roots != 1:
        raise ValueError("not one whole element")
    return [(tag, attrs, "".join(says)) for tag, attrs, says in out]


def _only_xml(fmt: str, text: str, key: str):
    name = lambda x: x.rpartition(":")[2].lower()  # noqa: E731  (whatever its namespace)
    every = xml_elements(text)
    if fmt == "xml_elem":
        its = [says for tag, _, says in every if name(tag) == name(key)]
        return its[0] if len(its) == 1 else None
    tag, _, attr = key.rpartition("@")
    m = re.fullmatch(r"([^\[]+)\[([^=\]]+)=([^\]]*)\]", tag)
    its = []
    for t, attrs, _ in every:
        if name(t) != name(m.group(1) if m else tag):
            continue  # (without a filter, any tag of that name: the getter takes the first one)
        if m and not any(name(a) == name(m.group(2)) and html.unescape(v).strip().lower() == html.unescape(m.group(3)).strip().lower() for a, v in attrs):
            continue
        says = {name(a): v for a, v in attrs}
        dynamic = "dynamicvalue" in says and {None: False, "0": False, "1": True}.get(says.get("isdynamic"))  # then that's the one the game goes by; said another way, it isn't known
        its += [v if len(says) == len(attrs) and dynamic is (name(attr) == "dynamicvalue") else None for a, v in attrs if name(a) == name(attr)]
    return its[0] if len(its) == 1 else None


def _only_named(node, name: str):
    """What an object, as its pairs, says of a name, whatever its case. KeyError: nothing, or more than once."""
    its = [v for k, v in node[0] if k.lower() == name] if isinstance(node, tuple) else []
    if len(its) != 1:
        raise KeyError(name)
    return its[0]


def only(fmt: str, text: str, key: str):
    """The value of a key as its format really says it, if there's one way to it and one value: None if it's there more than once, whatever its case or in a parent that's repeated, if it's only in a comment, or it can't be told.
    An error if the file isn't in the shape it should be. What a getter gives is looked for with less care: only if it's this too is it known. Each file is gone through once, whatever its size."""
    want = key.lower()
    if fmt in ("json", "options"):
        node = json.loads(text.lstrip("\ufeff"), object_pairs_hook=lambda pairs: (pairs,))
        if fmt == "json":
            for part in want.split("."):
                node = _only_named(node, part)
            return None if isinstance(node, (tuple, list)) else node
        its = []
        for g in _only_named(node, "data"):
            group = str(_only_named(g, "group_name")).lower()
            its += [o for o in _only_named(g, "options") if isinstance(o, tuple) and any(k.lower() == "name" for k, _ in o[0]) and f"{group}|{_only_named(o, 'name')}".lower() == want]
        value = _only_named(its[0], "value") if len(its) == 1 else None
        return None if isinstance(value, (tuple, list)) else value
    if fmt in ("xml_elem", "xml_attr"):
        return _only_xml(fmt, text, key)
    if fmt == "reg":
        its, cur, goes_on = [], None, False
        for line in text.split("\n"):
            if not goes_on and line.startswith("["):
                m = re.match(r"^\[(.+?)\](?:\s+\d+)?\s*$", line)
                if not m:
                    return None  # which section is what follows of isn't known
                cur = m.group(1).lower()
            elif not goes_on and (m := re.match(r'^"((?:[^"\\]|\\.)*)"=(.*)$', line)) and f"{cur}|{m.group(1).lower()}" == want:
                its.append(m.group(2))
            goes_on = line.endswith("\\")
        return its[0] if len(its) == 1 else None
    text = text.lstrip("\ufeff")
    if re.search(r"(?m)^[ \t]*/\*", text) or 0 <= text.find("/*") < text.rfind("*/"):
        return None  # a comment of several lines: what's in it isn't told apart
    if fmt == "ini":
        named = lambda k: re.sub(r"\s*/\s*", "/", k.strip().lower())  # noqa: E731
        odd = re.search(r"(?m)^[ \t]*\[[^\]\n]*\][ \t]*[^\s]", text)  # a header with something after it: it isn't seen, nor which section is what follows of
        if odd and re.search(rf"(?mi)^[ \t]*{re.escape(key.rpartition('/')[2])}[ \t]*=", text[odd.start():]):
            return None
    else:
        named = str.lower
        lines = [x for x in text.split("\n") if re.search(rf"(?i)(?<![\w.\-]){re.escape(key)}(?![\w.\-])", x) and not x.lstrip().startswith(("#", ";", "//"))]
        if len(lines) != 1 or fmt == "vdf" and not re.fullmatch(r'\s*"[^"]+"[ \t]+"[^"]*"\s*(?://.*)?', lines[0]):
            return None  # it's named in another line, as a command or without quotes, or only holds with a condition
    its = [v for k, v in every_pair(fmt, text) if named(k) == named(key)]
    return its[0] if len(its) == 1 else None


def key_name(fmt: str, key: str) -> str:
    """Readable key name (no section or syntax) for classifying it."""
    if fmt == "ini":
        return key.rpartition("/")[2]
    if fmt == "xml_attr":
        m = re.match(r"\w+\[id=([^\]]+)\]@", key)
        return m.group(1) if m else key.partition("@")[0]
    if fmt == "vdf":
        return re.sub(r"^setting\.", "", key)
    if fmt == "options":
        return key.partition("|")[2]
    return key


def gfx_keys(fmt: str, keys: dict) -> list:
    sel = []
    for k in keys:
        sec, _, name = k.rpartition("/") if fmt == "ini" else ("", "", k)
        if fmt == "ini" and sec == "ScalabilityGroups":
            sel.append(k)
        elif is_gfx(key_name(fmt, k)):
            sel.append(k)
    return sel


# ------------------------------------------------------------ Wine registry

def reg_sections(text: str) -> dict:
    """{section: {value: raw_data}} from user.reg (joins continued lines)."""
    out, cur = {}, None
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^\[(.+?)\](?:\s+\d+)?\s*$", line)
        if m:
            cur = m.group(1)
            out.setdefault(cur, {})
        elif cur is not None and line.startswith('"'):
            full = line
            while full.endswith("\\") and i + 1 < len(lines):
                i += 1
                full = full[:-1] + lines[i].strip()
            mm = re.match(r'^"((?:[^"\\]|\\.)*)"=(.*)$', full)
            if mm:
                out[cur][mm.group(1)] = mm.group(2)
        i += 1
    return out


def reg_game_sections(text: str) -> dict:
    return {s: v for s, v in reg_sections(text).items()
            if s.startswith("Software\\\\") and not REG_SYSTEM.match(s) and v}


def get_reg(text: str, key: str):
    sec, _, name = key.partition("|")
    return reg_sections(text).get(sec, {}).get(name)


def set_reg(text: str, key: str, value) -> str:
    sec, _, name = key.partition("|")
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(rf"^\[{re.escape(sec)}\](\s+\d+)?\s*$", l)), None)
    if start is None:
        raise ValueError(tr("err.sectionMissing", section=sec))
    i = start + 1
    qname = '"' + name + '"='
    while i < len(lines) and not lines[i].startswith("["):
        if lines[i].startswith(qname):
            j = i
            while lines[j].endswith("\\") and j + 1 < len(lines):
                j += 1
            lines[i:j + 1] = [f"{qname}{value}"]
            return "\n".join(lines)
        i += 1
    # new value: insert at the end of the section (before the blank line)
    k = i
    while k > start + 1 and lines[k - 1].strip() == "":
        k -= 1
    lines.insert(k, f"{qname}{value}")
    return "\n".join(lines)


# -------------------------------------------------------------- search

def _iter_files(root: Path, max_depth: int):
    if not root.is_dir():
        return
    base = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        if len(d.parts) - base >= max_depth:
            dirnames[:] = []
        dirnames[:] = [x for x in dirnames if not SKIP_DIRS.search("/" + x + "/")]
        for fn in filenames:
            p = d / fn
            if p.suffix.lower() in TEXT_EXT:
                try:
                    if p.is_symlink() and not installs.inside(p, root):
                        continue  # a link out of the folder: not this game's file
                    if 0 < p.stat().st_size <= MAX_SIZE:
                        yield p
                except OSError:
                    pass


def _root_of(p: Path, prefix: Path, install_dir, native=()):
    """(root, folders to skip, "user" | "install" | None) of a file found in a search root."""
    for root, _ in _roots(prefix, install_dir, native):
        try:
            Path(p).relative_to(root)
        except ValueError:
            continue
        if install_dir and Path(root) == Path(install_dir):
            return root, 0, "install"
        return root, 0, "user"
    return None, 0, None


NATIVE_DEPTH = 5


def search_roots(prefix: Path, install_dir, native=()):
    """[(folder, depth)] looked into. native: a native game's own folders in the home folder (installs.native_dirs)."""
    return [(r, d) for r, d in _roots(prefix, install_dir, native)
            if not r.is_relative_to(prefix) or installs.inside(r, prefix)]  # a user folder linked out of the prefix


def _roots(prefix: Path, install_dir, native=()):
    prefix = Path(prefix)
    user = prefix / "drive_c/users/steamuser"
    roots = [(user / "Documents", 6), (user / "AppData/Local", 7), (user / "AppData/LocalLow", 6),
             (user / "AppData/Roaming", 6), (user / "Saved Games", 5)]
    if install_dir:
        roots.append((Path(install_dir), 4))
    return roots + [(Path(d), NATIVE_DEPTH) for d in native]


def is_weak(c: dict) -> bool:
    """Fewer than three graphics settings: may not be the game's graphics file at all (Cyberpunk's
    bumpersSettings.json has a single "RTX", for the intro logos)."""
    return not c.get("engine") and len(c["keys"]) < 3


def settings_like(p: Path) -> bool:
    """By its name, a settings file: not the caches and saves that games keep in the same folder."""
    return hinted(p.name) and p.suffix.lower() not in (".cache", ".log", ".dmp", ".bak")


def pick_observed(results: list, why: dict | None = None, passive: bool = True):
    """The file a session shows the game uses, from learn()'s results (the files that changed), with the same rules
    as choose(): rival copies or files that rank the same are told apart by evidence, else None (why["reason"] =
    "ambiguous").
    passive (a normal play session, at close): only files with enough graphics settings, never a template or backup
    copy (a game may refresh one on its own). Learn (passive False), where the player changes the graphics on
    purpose, may show that such a file is the one in use."""
    pool = [c for c in results if not passive or (not is_weak(c) and not c.get("template") and not c.get("save"))]
    # a saved game changes on its own while playing: Learn takes one only when nothing else changed and its name
    # says settings
    pool = [c for c in pool if not c.get("save")] or [c for c in pool if settings_like(Path(c["path"]))]
    if not pool:
        return None
    return in_use(pool[0], pool, why)


def passive_pick(results: list, why: dict | None = None):
    return pick_observed(results, why, passive=True)


WAIT_CLOSES = 2  # times the game is played and closed before settling for a file that isn't the known one


def rivals(a: dict, b: dict) -> bool:
    """Two candidates holding the same settings (same format, at least half of the smaller one's keys shared): two
    copies of one file, of which the game uses one."""
    if a.get("format") != b.get("format") or a.get("path") == b.get("path"):
        return False
    ka, kb = set(a.get("keys") or []), set(b.get("keys") or [])
    return bool(ka and kb) and len(ka & kb) >= 0.5 * min(len(ka), len(kb))


def _evidence(c: dict) -> tuple:
    """What says the game uses a file: the place the index knows, the user's folders (not the install folder, where
    games ship their defaults) and the latest write. Higher is more."""
    return (c.get("source") == "ludusavi", c.get("where") != "install", c.get("mtime") or 0)


def in_use(best: dict, cands: list, why: dict | None = None):
    """best, unless a rival copy of it exists, or another file ranks exactly as high (same score): then the one
    evidence shows the game uses, or None when nothing tells them apart (writing to the wrong one would change
    nothing in the game, or change a file it never reads). The order files are listed in, or their names, never
    decide."""
    # (one known only by a name in another language counts against one found by its English name only as its copy)
    apart = [c for c in cands if not c.get("local") or best.get("local") or rivals(best, c)]
    group = [best] + [c for c in apart if c is not best and c.get("path") != best.get("path")
                      and (rivals(best, c) or (c.get("score") is not None and c.get("score") == best.get("score")))]
    if len(group) == 1:
        return best
    group.sort(key=_evidence, reverse=True)
    a, b = _evidence(group[0]), _evidence(group[1])
    if a[:2] != b[:2] or a[2] - b[2] > SAME_TIME_S:
        return group[0]
    if why is not None:
        why["reason"] = "ambiguous"
        why["files"] = sorted(c["file"] for c in group)
    return None


def choose(cands: list, hints: dict | None, closes: int = 0, why: dict | None = None):
    """(candidate or None, waiting). A game creates its settings file when it first runs, often after its launcher:
    until the place the index knows has one, another file is only taken if it's clearly the engine's. Templates,
    defaults and backups are never taken; between two copies of the same settings, the one in use (in_use()).
    why, if given, gets the reason when nothing is taken although there were candidates."""
    templates = [c for c in cands if c.get("template")]
    # a saved game that holds the settings too is only believed when the index names that file
    cands = [c for c in cands if not c.get("template") and not (c.get("save") and not c.get("exact"))]
    if why is not None and templates and not cands:
        why["reason"] = "template"
        why["files"] = sorted(c["file"] for c in templates)
    known = [c for c in cands if c.get("source") == "ludusavi"]
    strong = [c for c in cands if not is_weak(c)]
    best = next((c for c in strong if c.get("engine") or c in known), None) or next(iter(known), None)
    if best:
        return in_use(best, cands, why), False
    hints = hints or {}
    there = any(settings_like(p) for p in hints.get("files") or [])  # it's there but can't be read: no use waiting
    if cands and (hints.get("patterns") or hints.get("registry")) and not there and closes < WAIT_CLOSES:
        return None, True
    best = next(iter(strong), None)
    return (in_use(best, cands, why) if best else None), False


def to_token(path: Path, prefix: Path, install_dir) -> str:
    s = str(path)
    for token, base in (("{user}", prefix / "drive_c/users/steamuser"), ("{prefix}", prefix),
                        ("{install}", install_dir), ("{home}", Path.home())):
        if base and s.startswith(str(base).rstrip("/") + "/"):  # whole folders: "Saga 2" isn't in "Saga"
            return token + s[len(str(base).rstrip("/")):]
    return s


def _candidate(p: Path, prefix: Path, install_dir, hinted: bool, native=()):
    rel = str(p)
    unreal = p.name == "GameUserSettings.ini" and "/Saved/Config/" in rel
    try:
        text = read_text(p)
        fmt = detect_format(p, text)
        if not fmt:
            return None
        keys = parse_keys(fmt, text)
    except Exception:
        return None
    sel = gfx_keys(fmt, keys)
    if len(sel) < (1 if hinted else 3):
        return None
    score = len(sel) + (100 if unreal else 0) + (20 if p.name.lower() in ("localprefs.txt",) else 0) \
        + (60 if hinted else 0)
    root, skip, where = _root_of(p, prefix, install_dir, native)
    try:
        mtime = p.stat().st_mtime
    except OSError:
        mtime = 0
    return {"file": to_token(p, prefix, install_dir), "format": fmt,
            "engine": "Unreal Engine" if unreal else None, "keys": sel, "score": score,
            "path": rel, "source": "ludusavi" if hinted else "búsqueda",
            "template": looks_template(p, root, skip), "save": looks_save(p, root, install_dir), "where": where, "mtime": mtime}


def discover(prefix: Path, install_dir, hints=None, native=()) -> list:
    """Candidates sorted by likelihood: [{file, format, engine, keys, score}].
    hints: result of ludusavi.resolve() — known settings paths (PCGamingWiki).
    native: a native game's own folders in the home folder."""
    cands = []
    seen = set()
    for i, p in enumerate((hints or {}).get("files", [])):  # already sorted newest first
        seen.add(str(p))
        if not in_scope(p, prefix, install_dir, [*native, *(hints.get("homes") or [])]):
            continue  # another program's folder, or a link that leaves this game's
        c = _candidate(p, prefix, install_dir, True, native)
        if c:
            c["score"] += max(0, 30 - 10 * i)
            c["exact"] = p in (hints.get("exact") or ())
            cands.append(c)
    for root, depth in search_roots(prefix, install_dir, native):
        for p in _iter_files(root, depth):
            rel = str(p)
            if rel in seen or SKIP_DIRS.search(rel.replace(str(root), "")):
                continue
            unreal = p.name == "GameUserSettings.ini" and "/Saved/Config/" in rel
            if not unreal and not hinted(p.name):
                continue
            c = _candidate(p, prefix, install_dir, False, native)
            if c:
                c["local"] = not unreal and not NAME_HINT.search(p.name)
                cands.append(c)
    # Wine registry (Unity and others)
    reg = prefix / "user.reg"
    if reg.exists():
        try:
            secs = reg_game_sections(read_text(reg))
        except Exception:
            secs = {}
        for sec, vals in secs.items():
            sel = [f"{sec}|{n}" for n in vals if is_gfx(re.sub(r"_h\d+$", "", n))]
            known = any(sec.lower() == h.lower() for h in (hints or {}).get("registry", []))
            if len(sel) >= (1 if known else 3):
                unity = any(n.startswith("Screenmanager") for n in vals)
                cands.append({"file": "{prefix}/user.reg", "format": "reg",
                              "engine": "Unity" if unity else None, "keys": sel,
                              "score": len(sel) + (80 if unity else 0) + (60 if known else 0), "path": str(reg),
                              "source": "ludusavi" if known else "búsqueda",
                              "section": sec})
    # a name in another language only adds files: it never goes before one that was already found
    cands.sort(key=lambda c: (bool(c.get("local")), -c["score"], -(c.get("mtime") or 0), c["path"]))  # never the directory's order
    return cands


# -------------------------------------------------------- learning mode

def snapshot(prefix: Path, install_dir, native=()) -> dict:
    """Snapshot of all candidate text files and of the games registry."""
    files = {}
    for root, depth in search_roots(prefix, install_dir, native):
        for p in _iter_files(root, depth):
            try:
                st = p.stat()
                files[str(p)] = f"{st.st_mtime_ns}:{st.st_size}"
            except OSError:
                pass
    reg = {}
    regp = prefix / "user.reg"
    if regp.exists():
        try:
            for sec, vals in reg_game_sections(read_text(regp)).items():
                reg[sec] = vals
        except Exception:
            pass
    return {"files": files, "reg": reg}


def learn(before: dict, prefix: Path, install_dir, strict: bool = False, native=()):
    """Compare with the previous snapshot and infer the graphics settings file."""
    after = snapshot(prefix, install_dir, native)
    results = []
    for path, h in after["files"].items():
        if before["files"].get(path) == h:
            continue
        p = Path(path)
        try:
            text = read_text(p)
            fmt = detect_format(p, text)
            if not fmt:
                continue
            keys = parse_keys(fmt, text)
        except Exception:
            continue
        # changed keys: we don't know the file's previous contents, so we use the file's
        # graphics keys; if there are none, all of the file's keys (small file)
        sel = gfx_keys(fmt, keys)
        if strict:
            # passive mode: only files that are clearly graphics settings
            if len(sel) < 3 and not (hinted(p.name) and sel):
                continue
        elif not sel and len(keys) <= 80:
            sel = list(keys)
        if sel:
            root, skip, where = _root_of(p, prefix, install_dir, native)
            tpl = looks_template(p, root, skip)
            try:
                mtime = p.stat().st_mtime
            except OSError:
                mtime = 0
            results.append({"file": to_token(p, prefix, install_dir), "format": fmt, "engine": None,
                            "local": hinted(p.name) and not NAME_HINT.search(p.name),
                            "keys": sel, "score": len(sel) + (50 if hinted(p.name) else 0) - (40 if tpl else 0),
                            "path": path, "template": tpl, "save": looks_save(p, root, install_dir), "where": where, "observed": True, "mtime": mtime})
    for sec, vals in after["reg"].items():
        old = before["reg"].get(sec, {})
        changed = [n for n, v in vals.items() if old.get(n) != v]
        if strict:
            changed = [n for n in changed if is_gfx(re.sub(r"_h\d+$", "", n))]
        if changed:
            sel = sorted(set(changed) | {n for n in vals if is_gfx(re.sub(r"_h\d+$", "", n))})
            results.append({"file": "{prefix}/user.reg", "format": "reg", "engine": None,
                            "keys": [f"{sec}|{n}" for n in sel], "score": len(changed) + 10,
                            "path": str(prefix / "user.reg"), "section": sec, "observed": True})
    # as in discover(): a name in another language never goes before one its English words already told
    known = any(NAME_HINT.search(Path(r["path"]).name) for r in results if r["format"] != "reg")
    results.sort(key=lambda c: (known and bool(c.get("local")), -c["score"], c["path"]))
    return results
