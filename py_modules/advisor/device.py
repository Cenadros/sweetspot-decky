"""Which handheld this is (from DMI) and what it means for the plugin: screen, refresh rate, resolutions, TDP backend.

detect() is cached. Everything is read under a "sysroot" (default "/", or $SWEETSPOT_SYSROOT) so tests can
point it at a fake tree. Standard library only and no package-relative imports: main.py loads this file by
path while it is still root, before py_modules is on sys.path.

tdp_backend is a label of who can change the power limits:
  "asus-armoury"  the kernel's asus-armoury firmware attributes (the only backend SweetSpot writes, via tdp_helper)
  "steam"         Steam's own performance overlay (Steam Deck)
  "lenovo"        Lenovo's firmware/WMI interface (label only for now: nothing writes it)
  None            unknown / not supported

tdp_range is the span profiles may ask for (W) and tdp_defaults the per-preset watts used when a profile has none.
"""
import os
from pathlib import Path

# desc_es / short_es feed the research prompt (kept in Spanish: it steers the language of the answer).
# The ROG Ally X text must stay byte-identical to the prompt written before multi-device support.
_PROTON = "los juegos de Windows van con Proton"
TDP_RANGE = (8, 30)
TDP_DEFAULTS = {"bateria": 12, "equilibrado": 18, "rendimiento": 25, "calidad": 22}
_DECK_TDP = {"tdp_range": (3, 15), "tdp_defaults": {"bateria": 6, "equilibrado": 9, "rendimiento": 15, "calidad": 12}}
KNOWN = {
    "rog_ally_x": {
        "name": "ROG Ally X", "vendor": "ASUS", "screen": (1920, 1080), "max_hz": 120,
        "res_low": (1280, 720), "tdp_backend": "asus-armoury", "apu": "amd",
        "desc_es": "consola portátil ASUS ROG Ally X con SteamOS\n(APU AMD Z1 Extreme, GPU RDNA3 de 12 CU, 24 GB de"
                   f" RAM, pantalla 1920x1080 a 120 Hz, TDP de 7 a 30 W; {_PROTON})",
        "short_es": "la Ally X",
    },
    "rog_ally": {
        "name": "ROG Ally", "vendor": "ASUS", "screen": (1920, 1080), "max_hz": 120,
        "res_low": (1280, 720), "tdp_backend": "asus-armoury", "apu": "amd",
        "desc_es": "consola portátil ASUS ROG Ally con SteamOS\n(APU AMD Z1 Extreme o Z1, GPU RDNA3, 16 GB de"
                   f" RAM, pantalla 1920x1080 a 120 Hz, TDP de 7 a 30 W; {_PROTON})",
        "short_es": "la Ally",
    },
    "steam_deck_lcd": {
        "name": "Steam Deck LCD", "vendor": "Valve", "screen": (1280, 800), "max_hz": 60,
        "res_low": (1280, 800), "tdp_backend": "steam", "apu": "amd",
        "desc_es": "consola portátil Valve Steam Deck LCD con SteamOS\n(APU AMD Van Gogh, GPU RDNA2 de 8 CU, 16 GB de"
                   f" RAM, pantalla 1280x800 a 60 Hz, TDP de 3 a 15 W; {_PROTON})",
        "short_es": "la Steam Deck",
        "refresh_min": 40,  # no variable refresh rate: Steam can set the screen between 40 and 60 Hz
        **_DECK_TDP,
    },
    "steam_deck_oled": {
        "name": "Steam Deck OLED", "vendor": "Valve", "screen": (1280, 800), "max_hz": 90,
        "res_low": (1280, 800), "tdp_backend": "steam", "apu": "amd",
        "desc_es": "consola portátil Valve Steam Deck OLED con SteamOS\n(APU AMD Sephiroth, GPU RDNA2 de 8 CU, 16 GB de"
                   f" RAM, pantalla 1280x800 a 90 Hz, TDP de 3 a 15 W; {_PROTON})",
        "short_es": "la Steam Deck",
        "refresh_min": 45,  # no variable refresh rate: Steam can set the screen between 45 and 90 Hz
        **_DECK_TDP,
    },
    "legion_go": {
        "name": "Legion Go", "vendor": "Lenovo", "screen": (2560, 1600), "max_hz": 144,
        "res_low": (1920, 1200), "tdp_backend": "lenovo", "apu": "amd",
        "desc_es": "consola portátil Lenovo Legion Go con SteamOS\n(APU AMD Z1 Extreme, GPU RDNA3 de 12 CU, 16 GB de"
                   f" RAM, pantalla 2560x1600 a 144 Hz, TDP de 8 a 30 W; {_PROTON})",
        "short_es": "la Legion Go",
    },
    "legion_go_s": {
        "name": "Legion Go S", "vendor": "Lenovo", "screen": (1920, 1200), "max_hz": 120,
        "res_low": (1280, 800), "tdp_backend": "lenovo", "apu": "amd",
        "desc_es": "consola portátil Lenovo Legion Go S con SteamOS\n(APU AMD Z2 Go o Z1 Extreme, GPU RDNA,"
                   f" pantalla 1920x1200 a 120 Hz; {_PROTON})",
        "short_es": "la Legion Go S",
    },
    "msi_claw": {
        "name": "MSI Claw", "vendor": "MSI", "screen": (1920, 1080), "max_hz": 120,
        "res_low": (1280, 720), "tdp_backend": None, "apu": "intel",
        "desc_es": "consola portátil MSI Claw con Linux\n(procesador Intel Core Ultra con gráficos Intel Arc,"
                   f" pantalla 1920x1080 a 120 Hz; {_PROTON})",
        "short_es": "la Claw",
    },
}

LEGION_GO_PRODUCTS = {"83E1"}
LEGION_GO_S_PRODUCTS = {"83L3", "83N6", "83Q2", "83Q3"}

_DMI_FIELDS = ("sys_vendor", "board_vendor", "product_name", "product_family", "product_version", "board_name")
_JUNK = {"", "default string", "to be filled by o.e.m.", "system product name", "not applicable", "none"}
_cache: dict = {}


def sysroot() -> str:
    return os.environ.get("SWEETSPOT_SYSROOT") or "/"


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace").strip()
    except OSError:
        return ""


def read_dmi(root=None) -> dict:
    base = Path(root or sysroot()) / "sys/class/dmi/id"
    return {f: _read(base / f) for f in _DMI_FIELDS}


def match(dmi: dict):
    """Id of a known device for these DMI strings, or None."""
    vendor = f"{dmi.get('sys_vendor', '')} {dmi.get('board_vendor', '')}".lower()
    product = dmi.get("product_name", "")
    board = dmi.get("board_name", "")
    family = dmi.get("product_family", "")
    version = dmi.get("product_version", "")
    if "asustek" in vendor or "asus" in vendor:
        if board.upper().startswith("RC72L") or "RC72L" in product.upper():
            return "rog_ally_x"
        if board.upper().startswith("RC71L") or "RC71L" in product.upper():
            return "rog_ally"
    if "valve" in vendor:
        p = (product or board).strip().lower()
        if p == "jupiter":
            return "steam_deck_lcd"
        if p == "galileo":
            return "steam_deck_oled"
    if "lenovo" in vendor:
        p = product.strip().upper()
        if p in LEGION_GO_S_PRODUCTS or "legion go s" in version.lower():
            return "legion_go_s"
        if p in LEGION_GO_PRODUCTS or "legion go" in version.lower():
            return "legion_go"
    if ("micro-star" in vendor or "msi" in vendor.split()) and "claw" in f"{product} {family}".lower():
        return "msi_claw"
    return None


def _panel_mode(root) -> tuple:
    """Native size of the internal panel (first eDP mode), landscape. Fallback 1920x1080."""
    drm = Path(root) / "sys/class/drm"
    for c in sorted(drm.glob("card*-eDP-*")) if drm.exists() else []:
        first = _read(c / "modes").splitlines()[:1]
        if first:
            try:
                w, h = (int(x) for x in first[0].split("x")[:2])
                if w > 0 and h > 0:
                    return (max(w, h), min(w, h))  # some panels report portrait (800x1280)
            except ValueError:
                pass
    return (1920, 1080)


def low_res(native: tuple) -> tuple:
    """About 2/3 of the native height, as an even 16:9 or 16:10 size (1920x1080 → 1280x720, 1920x1200 → 1280x800)."""
    w, h = native
    unit = 10 if abs(w / h - 1.6) < abs(w / h - 16 / 9) else 9  # 16:10 or 16:9
    n = max(2, int(round(h * 2 / 3 / unit / 2)) * 2)  # even multiplier → even width and height
    return (16 * n, unit * n)


def _apu(root) -> str:
    return "intel" if "GenuineIntel" in _read(Path(root) / "proc/cpuinfo") else "amd"


def build(dmi: dict, root="/") -> dict:
    did = match(dmi)
    if did:
        k = KNOWN[did]
        return {"id": did, "name": k["name"], "vendor": k["vendor"], "screen": list(k["screen"]),
                "max_hz": k["max_hz"], "res_low": list(k["res_low"]), "res_native": list(k["screen"]),
                "tdp_backend": k["tdp_backend"], "apu": k["apu"], "known": True,
                "desc_es": k["desc_es"], "short_es": k["short_es"],
                "tdp_range": list(k.get("tdp_range", TDP_RANGE)), "tdp_defaults": dict(k.get("tdp_defaults", TDP_DEFAULTS)),
                "refresh_min": k.get("refresh_min")}
    screen = _panel_mode(root)
    vendor = dmi.get("sys_vendor", "")
    vendor = "" if vendor.lower() in _JUNK else vendor
    name = next((v for v in (dmi.get("product_family"), dmi.get("product_name"))
                 if v and v.lower() not in _JUNK), "") or "PC"
    return {"id": "generic", "name": name, "vendor": vendor, "screen": list(screen), "max_hz": 60,
            "res_low": list(low_res(screen)), "res_native": list(screen), "tdp_backend": None,
            "apu": _apu(root), "known": False,
            "desc_es": f"consola portátil con Linux\n(pantalla {screen[0]}x{screen[1]}; {_PROTON})",
            "short_es": "esta consola",
            "tdp_range": list(TDP_RANGE), "tdp_defaults": dict(TDP_DEFAULTS), "refresh_min": None}


def detect(root=None) -> dict:
    """The device under root (default $SWEETSPOT_SYSROOT or "/"). Cached per root; returns a copy."""
    root = str(root or sysroot())
    if root not in _cache:
        _cache[root] = build(read_dmi(root), root)
    d = _cache[root]
    return {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in d.items()}


def clear_cache():
    _cache.clear()


def fps_choices(choices, dev=None) -> list:
    """FPS targets the screen can show."""
    hz = (dev or detect())["max_hz"]
    return [f for f in choices if f <= hz]


def clamp_tdp(w, dev=None):
    """Watts kept inside the device's tdp_range (None stays None)."""
    if w is None:
        return None
    lo, hi = (dev or detect())["tdp_range"]
    return max(lo, min(hi, int(w)))
