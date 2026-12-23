"""How a game draws its image, from what its settings say (plan block 05, docs/design/b05). Pure, and only read: three things that are
often taken for one another.

  internal resolution   how many pixels are drawn: the game's resolution times its render scale
  upscaling             who turns those into the screen's (FSR, DLSS, XeSS...) and at what mode; while it's on, its mode says how many
                        are drawn, whatever the render scale says
  frame generation      frames shown that nobody drew: they never count as rendered FPS

Names are read by whole words ("LightsRange" has no TSR in it). What the settings don't say isn't assumed: None, and why."""
import functools
import re
import unicodedata

from . import optimal

# How much smaller each side is drawn, as published for FSR and DLSS. XeSS changed its own from one version to another: not known
SHARE = {"nativeaa": 1.0, "ultraquality": 1 / 1.3, "quality": 1 / 1.5, "balanced": 1 / 1.7, "performance": 1 / 2, "ultraperformance": 1 / 3}
_KNOWN_RATIOS = ("fsr", "dlss")

_MODES_ES = {"nativo": "nativeaa", "nativa": "nativeaa", "ultra calidad": "ultraquality", "calidad": "quality", "equilibrado": "balanced",
             "rendimiento": "performance", "ultra rendimiento": "ultraperformance"}
_OFF = (*optimal.OFF_TEXTS, "false", "native")
_FAMILIES = ("fsr", "dlss", "xess", "tsr")
_GENERIC = {"upscaler", "upscaling", "upscale", "upsampling", "upsampler", "upscalers"}
_SWITCH = {"enable", "enabled", "use", "b", "on", "is", "active", "toggle"}
_PLAIN = {"b", "r", "sg", "s", "m", "is", "use", "enable", "enabled", "mode", "state", "on", "quality", "type", "setting", "settings", "option", "level",
          "preset", "active", "current", "value", "game", "user", "video", "graphics", "display", "streamline", "ffx", "fidelity", "fidelityfx", "fx", "nv",
          "nvidia", "amd", "intel", "super", "resolution", *_FAMILIES, *_GENERIC}
_SCALE = {"scale", "scaling", "percentage", "percent"}
_OF_IMAGE = {"resolution", "render", "rendering", "screen", "internal", "viewport", "main", "d"}  # "3D scale" → "d"
_GEN = re.compile(r"^(gen|generation|generator|generated)$")
_INTERP = re.compile(r"^(interpolation|interp)$")
_HOW_MANY = {"count", "multiplier", "factor", "ratio", "num", "number", "max"}  # how many, and not whether
_WHICH = {"mode", "quality", "type", "level", "preset", "option"}  # which one, not whether: its 1 may be any of them
_CAN = {"support", "supported", "supports", "available", "availability", "capable", "capability", "allowed", "can", "has"}
_ASIDE = re.compile(r"^(sharp|version|warn|shown|seen|notif|tooltip|popup|exposure)")


# What a name written all together may be made of. All of it has to be: "physicsframeinterpolation" stays one word nobody knows
_PARTS = ("enable", "enabled", "use", "is", "b", "on", "active", "toggle", "state", "mode", "quality", "type", "level", "preset", "setting", "option", "multiplier",
          "count", "supported", "available", "frame", "frames", "gen", "generation", "generator", "interpolation", "multi", "fluid", "motion", "fg", "mfg", "afmf", "lsfg",
          "dlssg", "xefg", "dlss", "fsr", "xess", "tsr", "upscaler", "upscaling", "upscale", "super", "render", "resolution", "screen", "scale", "scaling", "percentage",
          "percent", "internal", "dynamic", "graphics", "video", "fidelityfx", "ffx")
_LAST = {"on", "is", "b"}  # too short to be found in the middle: only where they go ("b" and "is" first, "on" last)


@functools.lru_cache(maxsize=4096)
def _apart(w: str) -> list:
    """The known words a name written all together is made of, or itself."""
    if w in _GENERIC or w in _PARTS and w not in ("dlssg", "xefg"):
        return [w]

    def cut(rest, first):
        if not rest:
            return []
        for part in sorted(_PARTS, key=len, reverse=True):
            if part == "b" and rest.startswith("bfg"):
                continue  # a weapon, before a switch of FG's
            if rest.startswith(part) and (part not in _LAST or (part == rest if part == "on" else first)):
                tail = cut(rest[len(part):], False)
                if tail is not None:
                    return [part, *tail]
        return None
    got = cut(w, True)
    whole = {"dlssg": ("dlss", "fg"), "xefg": ("xess", "fg")}
    return [x for p in got for x in whole.get(p, (p,))] if got and (len(got) > 1 or w in whole) else [w]


def words(name) -> list:
    """A setting's name in whole words, lower case, numbers aside: XeSSFGMode → xess fg mode; r.Streamline.DLSSG.Enable → r
    streamline dlss fg enable."""
    s = "".join(c for c in unicodedata.normalize("NFD", str(name)) if not unicodedata.combining(c))
    s = re.sub(r"XeSS|Xe(?=M?FG)", "Xess", s)
    s = re.sub(r"(?i:(dlss|fsr\d*|xess))_?(M?FG|G|m?fg|g)(?![a-z])", r"\1_FG_", s)
    out = [w.lower() for w in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+", s)]
    return [x for w in out for x in _apart(w)]


def mode(text) -> str | None:
    s = re.sub(r"\s+", " ", str(text)).strip().strip('"').lower()
    if s in _MODES_ES:
        return _MODES_ES[s]
    s = re.sub(r"[\s_\-]", "", s)
    return s if s in SHARE else None


def is_off(text) -> bool:
    return str(text).strip().strip('"').lower() in _OFF


def _switch(value, text) -> bool | None:
    """On or off, as its own words say it. A bare number says neither (1 is Quality in one game and Performance in another)."""
    for s in (text, value):
        if s is None:
            continue
        if is_off(s):
            return False
        if str(s).strip().strip('"').lower() in (*optimal.ON_TEXTS, "true"):
            return True
    return None


def family(ws: list) -> str | None:
    return next((f for f in _FAMILIES if f in ws), None)


def is_upscaler(name) -> bool:
    ws = words(name)
    return bool(family(ws) or _GENERIC & set(ws) or "super" in ws and "resolution" in ws) and not generates(ws)


def generates(ws: list) -> bool:
    """These words name frame generation: "frame generation", or FG next to an upscaler's name or where nothing else is being talked
    about (it may be a foreground's)."""
    if any(a == "frame" and _GEN.match(b) for a, b in zip(ws, ws[1:])) or any(w in ("afmf", "lsfg", "dlssg", "mfg") for w in ws):
        return True
    if any(a == "frame" and _INTERP.match(b) for a, b in zip(ws, ws[1:])):  # (physics and the network interpolate frames too)
        return bool(family(ws) or set(ws) & {"graphics", "video", "render", "rendering", "display", "ffx", "fidelityfx", "fidelity", "generated"})
    if "fg" in ws and family(ws):
        return True
    if "generacion" in ws and {"fotogramas", "frames", "cuadros"} & set(ws):
        return True
    if "fluid" in ws and ("motion" in ws or "frames" in ws):
        return True
    rest = set(ws) - _PLAIN - _CAN
    return "fg" in ws and rest <= {"fg"} or "fi" in ws and rest <= {"fi"} and bool({"fidelityfx", "fidelity", "ffx", "fsr"} & set(ws))


def about(name) -> tuple:
    """(the words that say what a setting is about, whether it's frame generation). name: with its section, "Section/Name". The
    section only speaks for a name that says nothing by itself ("Enabled", "Mode")."""
    section, _, own = str(name).rpartition("/")
    ws = words(own)
    if generates(ws):
        return ws, True
    head = words(re.split(r"[/.\\]", section)[-1]) if section else []
    if head and not set(ws) - _PLAIN - _CAN - _HOW_MANY and not family(ws):
        return [*head, *ws], generates(head)
    if head and any(a == "frame" and _INTERP.match(b) for a, b in zip(ws, ws[1:])):
        return ws, generates([*head, *ws])
    return ws, False


_NOT_BEFORE = {"no", "not", "without", "sin", "disable", "disabled"}
_NOT_AFTER = {"off", "disabled", "no", "desactivado", "desactivada"}


def _span(ws: list, whole: list) -> tuple | None:
    """Where frame generation is named in a part of a text, in its words: (first, last). whole: the text's, that say what it's about."""
    fam, fx = bool(family(whole)), bool({"fidelityfx", "fidelity", "ffx", "fsr"} & set(whole))
    for i, w in enumerate(ws):
        nxt = ws[i + 1] if i + 1 < len(ws) else ""
        if w == "frame" and (_GEN.match(nxt) or _INTERP.match(nxt) and generates(whole)):
            return i, i + 1
        if w == "generacion":
            k = next((n for n in range(i + 1, min(i + 3, len(ws))) if ws[n] in ("fotogramas", "frames", "cuadros")), None)
            if k:
                return i, k
        if w == "fluid" and nxt in ("motion", "frames"):
            return i, i + 2 if ws[i + 2:i + 3] == ["frames"] else i + 1
        if w in ("afmf", "lsfg", "mfg") or w == "fi" and fx or w == "fg" and (fam or set(ws) <= {"fg", *_PLAIN, *_NOT_BEFORE, *_NOT_AFTER}):
            return i, i
    return None


def picks(*said) -> str | None:
    """What a setting's value, or its name in the menu, says of frame generation: "on", it comes with it ("FSR 3 + Frame Generation");
    "off", it says so of it and of nothing else ("without frame generation", "FG: Off"); "ambiguous", there's a "no" that may be about
    something else; None, it doesn't name it."""
    for x in said:
        if x is None:
            continue
        whole, found = words(x), []
        for part in re.split(r"[+&,;/|()\[\]]|\s[-–—]\s|\.\s", str(x)):
            ws = words(part)
            at = _span(ws, whole)
            if at:
                before, after = ws[at[0] - 1:at[0]] if at[0] else [], ws[at[1] + 1:]
                if before and before[0] in _NOT_BEFORE or len(after) == 1 and after[0] in _NOT_AFTER:
                    found.append("off")
                else:
                    found.append("ambiguous" if (_NOT_BEFORE | _NOT_AFTER) & set(ws) else "on")
        if found:
            return found[0] if len(set(found)) == 1 else "ambiguous"
        if generates(whole):
            return "ambiguous"  # it's named, and how isn't clear
    return None


def hint(name, *said) -> bool:
    """A setting frames() may have something to read in."""
    ws, named = about(name)
    return named or bool(family(ws) or _GENERIC & set(ws)) and picks(*said) is not None


def frames(rows: list) -> dict | None:
    """Frame generation, from every setting a game's file has (rows as describe's): {"state": "on" | "off" | "ambiguous", "keys"}.
    None: nothing in it hints at any. That's not knowing of one, never proof that it's off (it may be set elsewhere)."""
    said, can = [], []
    for r in rows:
        (ws, named), value, text = about(r["name"]), r.get("value"), r.get("text")
        if value is None or any(_ASIDE.match(w) for w in ws):
            continue
        if not named:
            # another setting whose value names it: it's what's picked
            # (as the profile's menu calls it; the value alone, only an upscaler's: any other may just be a text that mentions it)
            if (s := picks(text, value if family(ws) or _GENERIC & set(ws) else None)) is not None:
                said.append((r["key"], {"on": True, "off": False}.get(s), " ".join(ws), False, False, " ".join(ws)))
            continue
        s, n = _switch(value, text), optimal._num(value)
        which = bool(_WHICH & set(ws)) and not {"enable", "enabled", "use", "active", "toggle"} & set(ws)
        if s is None and text is None and (n == 0 or n == 1 and not which):
            s = bool(n)  # its own switch: nothing generates frames at 0
        if (_CAN | _HOW_MANY) & set(ws):
            if s is not False:
                can.append(r["key"])  # the game has it: not that it's on
            continue
        s = not s if s is not None and optimal.is_reversed(str(r["name"]).rpartition("/")[2]) else s
        said.append((r["key"], s, family(ws), not which, "mode" in ws, " ".join(ws)))
    if not said and not can:
        return None
    # the same setting said twice, and not the same: which one the game goes by isn't known, and no other switch settles it
    twice = {}
    for x in said:
        twice.setdefault(x[5], set()).add(x[1])
    if any(len(s) > 1 for s in twice.values()):
        return {"state": "ambiguous", "keys": list(dict.fromkeys(x[0] for x in said))}
    # its switch off says it for its mode too; one with no family, for all that don't say otherwise themselves. (One of them on is
    # on, though the general one says off: taking it for off would verify what may not be so)
    off = {f for _, s, f, switch, _m, _n in said if switch and s is False}
    none = {f for _, s, f, _w, by_mode, _n in said if by_mode and s is False}  # its mode at none says it for how it would be, of its own only
    states = {False if s is None and (f in off or None in off or f in none and not by_mode) else s for _, s, f, _w, by_mode, _n in said}
    return {"state": "on" if True in states else "off" if states == {False} else "ambiguous", "keys": list(dict.fromkeys(x[0] for x in said)) or can}


def _upscaler(rows: list) -> dict | None:
    """Which upscaler is used and at what mode: {"on", "mode", "family", "keys"}; on None: it can't be told."""
    keys, fams, picks, generic, master = [], {}, [], [], []
    for r in rows:
        ws, value, text = words(r["name"]), r.get("value"), r.get("text")
        said = text if text is not None else value
        if value is None or any(_ASIDE.match(w) for w in ws) or _CAN & set(ws) or generates(ws):
            continue
        named = family(ws)
        picked = family(words(said))
        if not (named or _GENERIC & set(ws) or picked and set(ws) & (_SCALE | {"resolution", "antialiasing", "aa"}) or "super" in ws and "resolution" in ws):
            continue
        keys.append(r["key"])
        s, md, n = _switch(value, text), mode(said), optimal._num(value)
        if s is None and md is None and text is None and n in (0, 1) and _SWITCH & (set(ws) - {"on"}):
            s = bool(n)
        if named:
            fams.setdefault(named, []).append((s, md))
        elif md:
            generic.append(md)
        elif picked:
            picks.append(picked)
        else:
            master.append(s)  # a switch for all of them, or which one is used in words nobody knows (None)
    if not keys:
        return None
    out = {"on": None, "mode": None, "family": None, "keys": keys}
    if False in master and not picks:
        return {**out, "on": False}
    if None in master or len(set(picks)) > 1:
        return out
    alive = [f for f, v in fams.items() if not any(s is False for s, _ in v)]
    if picks:
        f = picks[0]
        if f in fams and f not in alive:
            return out  # picked, and switched off
        used = [f]
    elif not alive and fams and not generic:
        return {**out, "on": False}
    else:
        used = alive
    if len(used) > 1:
        return out
    f = used[0] if used else None
    modes = {md for _, md in fams.get(f, []) if md} or set(generic)
    if not (picks or modes or True in master or any(s for s, _ in fams.get(f, []))):
        return out
    return {**out, "on": True, "family": f, "mode": next(iter(modes)) if len(modes) == 1 else None}


def describe(rows: list, size=None) -> dict:
    """rows: [{"key", "name", "value", "text" (what the game's menu calls that value, if it's known)}]. size: the game's resolution.
    → {"size", "share": how much of each side is drawn (None: not known), "internal": [w, h] | None, "upscaler": {"on", "mode",
    "family", "keys"} | None (none in its settings), "percent": {"value", "keys"} | None, "framegen": frames() | None, "why": [...]}"""
    up, pct, why, dynamic = _upscaler(rows), [], [], False
    for r in rows:
        ws, n = set(words(r["name"])), optimal._num(r.get("value"))
        if r.get("value") is None or up and r["key"] in up["keys"]:
            continue
        if "dynamic" in ws and "resolution" in ws or "drs" in ws:
            s = _switch(r["value"], r.get("text"))
            dynamic = dynamic or not (s is False or s is None and n == 0)
            continue
        if n is None or not (ws & _SCALE and ws & _OF_IMAGE or {"resolution", "quality"} <= ws) or ws - _SCALE - _OF_IMAGE - _PLAIN:
            continue
        if 10 <= n <= 200:
            pct.append((r["key"], n / 100))
        elif 0.1 <= n < 1:
            pct.append((r["key"], float(n)))
        else:
            why.append("percent_unclear")  # 0 is "not set" in Unreal; 1, 2 or 3 may be a full size or a menu's position
    out = {"size": size, "share": None, "internal": None, "why": why, "upscaler": up, "percent": None, "framegen": frames(rows)}
    if pct:
        same = max(v for _, v in pct) - min(v for _, v in pct) < 0.005
        out["percent"] = {"value": round(pct[0][1], 3) if same else None, "keys": [k for k, _ in pct]}
        if not same:
            why.append("percent_conflict")  # the same thing written twice, and they don't agree
    p = out["percent"]
    if dynamic:
        why.append("dynamic")  # it changes as it's played
    elif up and up["on"]:
        if up["mode"] and (up["family"] in _KNOWN_RATIOS or up["mode"] == "nativeaa"):
            out["share"] = SHARE[up["mode"]]
        else:
            why.append("ratio_unknown" if up["mode"] else "upscaler_unknown")
    elif up and up["on"] is None:
        why.append("upscaler_unknown")
    elif p and p["value"] and "percent_unclear" not in why:
        out["share"] = p["value"]
    elif not p:
        why.append("unsaid")  # nothing in its settings says how much it draws
    if size and out["share"]:
        out["internal"] = [round(x * out["share"]) for x in size]
    return out


def rendered(fps, state: str | None, own=None):
    """The FPS the game drew, of the ones shown. state: frames()'s, or None with no hint of any. own: what a reader of rendered frames
    said, if there ever is one (none today). With frame generation on, or hinted at and not known, the ones shown aren't it."""
    return own if own is not None else fps if state in (None, "off") else None
