"""How a game draws its image, from what its settings say (plan block 05, docs/design/b05). Pure, and only read: three things that are
often taken for one another.

  internal resolution   how many pixels are drawn: the game's resolution times its render scale
  upscaling             who turns those into the screen's (FSR, DLSS, XeSS...) and at what mode; while it's on, its mode says how many
                        are drawn, whatever the render scale says
  frame generation      frames shown that nobody drew: they never count as rendered FPS

What the settings don't say isn't assumed: None, and why."""
import re

from . import optimal

# How much smaller each side is drawn: the same for FSR 2 and later, DLSS and XeSS up to a couple of points
SHARE = {"nativeaa": 1.0, "ultraquality": 1 / 1.3, "quality": 1 / 1.5, "balanced": 1 / 1.7, "performance": 1 / 2, "ultraperformance": 1 / 3}

_FAMILY = r"fsr|dlss|xess|tsr|upscal|superres|super_?resolution"
FRAMEGEN = re.compile(r"frame_?gen|frame_?interpol|dlss_?g(?![a-z])|dlss_?fg|fsr_?3?_?fg|fluid_?(motion|frames)|afmf|multi_?frame", re.I)
UPSCALER = re.compile(_FAMILY, re.I)
PERCENT = re.compile(r"render_?scal|resolution_?scal|screen_?percent|resolution_?quality|internal_?res|scal(e|ing)_?(3d|percent)", re.I)
NOT_IT = re.compile(r"sharp|preset|shadow|texture|reflect|dynamic|min|max|target|ui|hud|version|available|support", re.I)
_MODES_ES = {"nativo": "nativeaa", "nativa": "nativeaa", "ultra calidad": "ultraquality", "calidad": "quality", "equilibrado": "balanced",
             "rendimiento": "performance", "ultra rendimiento": "ultraperformance"}
_OFF = (*optimal.OFF_TEXTS, "false", "native")


def mode(text) -> str | None:
    s = re.sub(r"\s+", " ", str(text)).strip().strip('"').lower()
    if s in _MODES_ES:
        return _MODES_ES[s]
    s = re.sub(r"[\s_\-]", "", s)
    return s if s in SHARE else None


def is_off(text) -> bool:
    return str(text).strip().strip('"').lower() in _OFF


def _family(text) -> str | None:
    m = re.search(r"fsr|dlss|xess|tsr", str(text), re.I)
    return m.group(0).lower() if m else None


def _switch(value, text) -> bool | None:
    """On or off, as its own words say it. A bare number says neither (1 is Quality in one game and Performance in another), but 0
    with nothing else to go by is off nowhere for sure either."""
    for s in (text, value):
        if s is None:
            continue
        w = str(s).strip().strip('"').lower()
        if w in _OFF:
            return False
        if w in (*optimal.ON_TEXTS, "true"):
            return True
    return None


def describe(rows: list, size=None) -> dict:
    """rows: [{"key", "name", "value", "text" (what the game's menu calls that value, if it's known)}]. size: the game's resolution.
    → {"size", "share": how much of each side is drawn (None: not known), "internal": [w, h] | None, "upscaler": {"on", "mode",
    "keys"} | None (none in its settings), "percent": {"value", "keys"} | None, "framegen": {"on", "keys"} | None, "why": [...]}"""
    ups, pct, gen, why = [], [], [], []
    for r in rows:
        name, text = str(r["name"]), r.get("text")
        flat = re.sub(r"[\s\-.]", "", name)
        if r.get("value") is None or NOT_IT.search(re.sub(r"super_?resolution|ultra", "", flat, flags=re.I)) and not FRAMEGEN.search(flat):
            continue
        n = optimal._num(r["value"])
        if FRAMEGEN.search(flat):
            gen.append((r["key"], _switch(r["value"], text)))
        elif UPSCALER.search(flat) or _family(text or "") or mode(text or "") and PERCENT.search(flat):
            # its mode, its switch, or which one is used: one setting may be all three
            ups.append({"key": r["key"], "mode": mode(text) if text is not None else mode(r["value"]), "on": _switch(r["value"], text),
                        "family": _family(flat), "picks": _family(text or r["value"])})
        elif PERCENT.search(flat) and n is not None:
            if 10 <= n <= 200:
                pct.append((r["key"], n / 100))
            elif 0.1 <= n < 1:
                pct.append((r["key"], float(n)))
            else:
                why.append("percent_unclear")  # 0 is "not set" in Unreal; 1, 2 or 3 may be a full size or a menu's position
    out = {"size": size, "share": None, "internal": None, "why": why,
           "upscaler": None, "percent": None, "framegen": None}
    if gen:
        states = {s for _, s in gen}
        out["framegen"] = {"on": True if True in states else False if states == {False} else None, "keys": [k for k, _ in gen]}
    if pct:
        same = max(v for _, v in pct) - min(v for _, v in pct) < 0.005
        out["percent"] = {"value": round(pct[0][1], 3) if same else None, "keys": [k for k, _ in pct]}
        if not same:
            why.append("percent_conflict")  # the same thing written twice, and they don't agree
    if ups:
        picked = {u["picks"] for u in ups if u["picks"] and not u["mode"]}
        used = [u for u in ups if u["mode"] and (not picked or u["family"] in (None, *picked))]
        off = any(u["on"] is False and not u["family"] for u in ups) or all(u["on"] is False for u in ups)
        modes = {u["mode"] for u in used}
        on = False if off else True if modes or picked or any(u["on"] for u in ups) else None
        used_mode = next(iter(modes)) if on and len(modes) == 1 else None
        out["upscaler"] = {"on": on, "mode": used_mode, "keys": [u["key"] for u in ups]}
        if on is None or on and not used_mode:
            why.append("upscaler_unknown")
    up, p = out["upscaler"], out["percent"]
    if up and up["on"]:
        out["share"] = SHARE.get(up["mode"])
    elif up is None or up["on"] is False:
        out["share"] = p["value"] if p else None
        if not p:
            why.append("unsaid")  # nothing in its settings says how much it draws
    if size and out["share"]:
        out["internal"] = [round(x * out["share"]) for x in size]
    return out


def rendered(fps, drawn: dict):
    """The FPS the game drew, of the ones shown. With frame generation on, or not known to be off where there is one, they aren't
    known: a generated frame looks as smooth and doesn't answer any sooner."""
    g = drawn.get("framegen")
    return None if g and g["on"] is not False else fps
