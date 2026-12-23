"""Device-agnostic sensors: battery, APU power and CPU temperature, read under the device sysroot.

Same results as the original ROG Ally X-only readers on the Ally X (BAT0, amdgpu power1_average, k10temp).
"""
from pathlib import Path

from .device import sysroot


def _txt(p: Path) -> str:
    return p.read_text().strip()


def _hwmons(root):
    base = Path(root or sysroot()) / "sys/class/hwmon"
    return sorted(base.glob("hwmon*")) if base.exists() else []


def _by_name(root) -> dict:
    """hwmon name → list of hwmon dirs, in directory order."""
    out: dict = {}
    for h in _hwmons(root):
        try:
            out.setdefault(_txt(h / "name"), []).append(h)
        except OSError:
            pass
    return out


def battery_dir(root=None):
    """System battery: first power_supply with type Battery whose scope isn't Device (a pad or mouse battery).
    Ally X: BAT0. Steam Deck: BAT1."""
    base = Path(root or sysroot()) / "sys/class/power_supply"
    for ps in sorted(base.glob("*")) if base.exists() else []:
        try:
            if _txt(ps / "type") != "Battery":
                continue
        except OSError:
            continue
        try:
            if _txt(ps / "scope") == "Device":
                continue
        except OSError:
            pass  # no scope file: system battery
        return ps
    return None


PLUG_STATES = ("Discharging", "Charging", "Full", "Not charging")  # battery states that say plugged in or not


def plugged(status: str, root=None) -> bool | None:
    """Plugged in, on battery, or None: it can't be told. status: the battery's. When that doesn't say, the charger's own
    supply does; and a machine with no battery at all is always plugged in."""
    if status in PLUG_STATES:
        return status != "Discharging"
    base = Path(root or sysroot()) / "sys/class/power_supply"
    on = []
    try:
        for ps in sorted(base.iterdir()):
            kind = _txt(ps / "type")  # (one that can't be read may be the battery: not known)
            if kind == "Mains":
                on.append(_txt(ps / "online"))
            elif kind == "Battery":
                try:
                    if _txt(ps / "scope") == "Device":
                        continue  # a pad's or a mouse's
                except FileNotFoundError:
                    pass
                on.append(None)
    except OSError:
        return None
    if "1" in on:
        return True
    if None in on:
        return False if "0" in on else None
    return True


def battery(root=None) -> dict:
    """Real battery: current capacity (not design capacity), charge and instantaneous draw, in Wh / W / %."""
    bat = battery_dir(root)

    def rd(name, div=1e6):
        try:
            return int(_txt(bat / name)) / div
        except Exception:
            return None
    full, now, design = rd("energy_full"), rd("energy_now"), rd("energy_full_design")
    if full is None and now is None:  # batteries that report charge (µAh) instead of energy (µWh)
        volt = rd("voltage_min_design") or rd("voltage_now")
        if volt:
            cf, cn, cd = rd("charge_full"), rd("charge_now"), rd("charge_full_design")
            full, now, design = (x * volt if x is not None else None for x in (cf, cn, cd))
    power = rd("power_now")
    if power is None:  # some devices only report current and voltage
        cur, volt = rd("current_now"), rd("voltage_now")
        power = cur * volt if cur is not None and volt is not None else None
    try:
        status = _txt(bat / "status")
    except Exception:
        status = "Unknown"
    return {"full_wh": full, "now_wh": now, "design_wh": design, "power_w": power,
            "pct": rd("capacity", 1), "status": status}


def apu_watts(root=None):
    """APU power draw in W (amdgpu power1_average, else power1_input); also works while plugged in."""
    for h in _by_name(root).get("amdgpu", []):
        for f in ("power1_average", "power1_input"):
            try:
                if (h / f).exists():
                    return int(_txt(h / f)) / 1e6
            except (OSError, ValueError):
                pass
    return None


def apu_temp(root=None):
    """CPU temperature in °C: k10temp Tctl, else amdgpu (edge), else the Intel coretemp package sensor."""
    names = _by_name(root)
    for name in ("k10temp", "amdgpu"):
        for h in names.get(name, []):
            try:
                return int(_txt(h / "temp1_input")) / 1000
            except (OSError, ValueError):
                pass
    for h in names.get("coretemp", []):
        inputs = sorted(h.glob("temp*_input"))
        pkg = [p for p in inputs if _label(p).startswith("Package")]
        for p in pkg + inputs:
            try:
                return int(_txt(p)) / 1000
            except (OSError, ValueError):
                pass
    return None


def _label(inp: Path) -> str:
    try:
        return _txt(inp.with_name(inp.name.replace("_input", "_label")))
    except OSError:
        return ""


def gpu_busy(root=None):
    """Share of the time the GPU was working, in % (amdgpu gpu_busy_percent of the first card that has it)."""
    base = Path(root or sysroot()) / "sys/class/drm"
    for card in sorted(base.glob("card[0-9]")) if base.exists() else []:
        try:
            return int(_txt(card / "device" / "gpu_busy_percent"))
        except (OSError, ValueError):
            pass
    return None
