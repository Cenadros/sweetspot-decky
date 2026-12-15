"""Fake sysroots (DMI, power_supply, hwmon, DRM modes, cpuinfo) for the device and sensor tests.

build(name, dest) writes the tree for one device under dest and returns dest. The ROG Ally X values
are copied from a real ROG Ally X (RC72LA) running SteamOS; the others follow those devices' sysfs layout.
"""
from pathlib import Path

AMD_CPU = "processor\t: 0\nvendor_id\t: AuthenticAMD\n"
INTEL_CPU = "processor\t: 0\nvendor_id\t: GenuineIntel\n"

DEVICES = {
    "rog_ally_x": {
        "dmi": {"sys_vendor": "ASUSTeK COMPUTER INC.", "board_vendor": "ASUSTeK COMPUTER INC.",
                "product_name": "ROG Ally X RC72LA_RC72LA", "product_family": "ROG Ally X",
                "product_version": "1.0       ", "board_name": "RC72LA"},
        "power_supply": {
            "AC0": {"type": "Mains", "online": "1"},
            "BAT0": {"type": "Battery", "energy_full": "68064000", "energy_now": "68064000",
                     "energy_full_design": "80000000", "power_now": "0", "capacity": "100", "status": "Full",
                     "voltage_now": "17136000", "voltage_min_design": "15480000"},
            "ucsi-source-psy-USBC000:001": {"type": "USB", "scope": "System"},
            "ucsi-source-psy-USBC000:002": {"type": "USB", "scope": "System"},
        },
        "hwmon": [
            {"name": "AC0"},
            {"name": "acpi_fan", "fan1_input": "0"},
            {"name": "acpitz", "temp1_input": "36000", "temp2_input": "35000", "temp3_input": "35000"},
            {"name": "BAT0", "in0_input": "17136", "power1_input": "0"},
            {"name": "nvme", "temp1_input": "34850", "temp1_label": "Composite"},
            {"name": "k10temp", "temp1_input": "38375", "temp1_label": "Tctl"},
            {"name": "ucsi_source_psy_USBC000:001"},
            {"name": "ucsi_source_psy_USBC000:002"},
            {"name": "asus", "fan1_input": "0", "fan1_label": "cpu_fan"},
            {"name": "asus_custom_fan_curve"},
            {"name": "mt7921_phy0", "temp1_input": "41000"},
            {"name": "amdgpu", "power1_average": "5818000", "power1_input": "15445000", "power1_label": "PPT",
             "temp1_input": "36000", "temp1_label": "edge"},
        ],
        "edp": {"card0-eDP-1": "1920x1080\n1920x1080\n"},
        "cpuinfo": AMD_CPU,
        "armoury": True,
    },
    "steam_deck_lcd": {
        "dmi": {"sys_vendor": "Valve", "board_vendor": "Valve", "product_name": "Jupiter",
                "product_family": "Aerith", "product_version": "1", "board_name": "Jupiter"},
        "power_supply": {
            "ACAD": {"type": "Mains", "online": "0"},
            "BAT1": {"type": "Battery", "charge_full": "5000000", "charge_now": "2500000",
                     "charge_full_design": "5313000", "current_now": "1000000", "voltage_now": "8000000",
                     "voltage_min_design": "7700000", "capacity": "50", "status": "Discharging"},
            # A Bluetooth pad's battery: must be skipped (scope Device)
            "hid-0005:054C:0CE6.0001-battery": {"type": "Battery", "scope": "Device", "capacity": "80",
                                                "status": "Discharging"},
        },
        "hwmon": [
            {"name": "jupiter", "fan1_input": "2500"},
            {"name": "amdgpu", "power1_average": "9000000", "temp1_input": "55000", "temp1_label": "edge"},
            {"name": "BAT1"},
        ],
        "edp": {"card0-eDP-1": "800x1280\n"},
        "cpuinfo": AMD_CPU,
    },
    "steam_deck_oled": {
        "dmi": {"sys_vendor": "Valve", "board_vendor": "Valve", "product_name": "Galileo",
                "product_family": "Sephiroth", "product_version": "1", "board_name": "Galileo"},
        "power_supply": {
            "ACAD": {"type": "Mains", "online": "1"},
            "BAT1": {"type": "Battery", "charge_full": "6000000", "charge_now": "6000000",
                     "charge_full_design": "6470000", "current_now": "0", "voltage_now": "8500000",
                     "voltage_min_design": "7700000", "capacity": "100", "status": "Full"},
        },
        "hwmon": [
            {"name": "amdgpu", "power1_input": "7500000", "temp1_input": "48000"},
            {"name": "k10temp", "temp1_input": "51000", "temp1_label": "Tctl"},
        ],
        "edp": {"card0-eDP-1": "800x1280\n"},
        "cpuinfo": AMD_CPU,
    },
    "legion_go": {
        "dmi": {"sys_vendor": "LENOVO", "board_vendor": "LENOVO", "product_name": "83E1",
                "product_family": "Legion Go 8APU1", "product_version": "Legion Go 8APU1",
                "board_name": "LNVNB161216"},
        "power_supply": {
            "ADP0": {"type": "Mains", "online": "0"},
            "BAT0": {"type": "Battery", "energy_full": "47000000", "energy_now": "23500000",
                     "energy_full_design": "49200000", "power_now": "15000000", "capacity": "50",
                     "status": "Discharging"},
        },
        "hwmon": [
            {"name": "amdgpu", "power1_input": "14000000", "temp1_input": "60000"},
            {"name": "k10temp", "temp1_input": "70125"},
        ],
        "edp": {"card0-eDP-1": "1600x2560\n"},
        "cpuinfo": AMD_CPU,
    },
    "msi_claw": {
        "dmi": {"sys_vendor": "Micro-Star International Co., Ltd.", "board_vendor": "Micro-Star International Co., Ltd.",
                "product_name": "Claw A1M", "product_family": "Claw", "product_version": "REV:1.0",
                "board_name": "MS-1T41"},
        "power_supply": {
            "ADP1": {"type": "Mains", "online": "0"},
            "BAT1": {"type": "Battery", "energy_full": "51000000", "energy_now": "40000000",
                     "energy_full_design": "53000000", "power_now": "20000000", "capacity": "78",
                     "status": "Discharging"},
        },
        "hwmon": [
            {"name": "acpitz", "temp1_input": "50000"},
            {"name": "coretemp", "temp1_input": "66000", "temp1_label": "Package id 0",
             "temp2_input": "61000", "temp2_label": "Core 0"},
        ],
        "edp": {"card1-eDP-1": "1920x1080\n"},
        "cpuinfo": INTEL_CPU,
    },
    "unknown": {
        "dmi": {"sys_vendor": "AYANEO", "board_vendor": "AYANEO", "product_name": "AYANEO 2S",
                "product_family": "Default string", "product_version": "Default string", "board_name": "AB05-AMD"},
        "power_supply": {
            "ADP1": {"type": "Mains", "online": "0"},
            "hid-0003:045E:0B13.0002-battery": {"type": "Battery", "scope": "Device", "capacity": "90"},
            "sbs-battery": {"type": "Battery", "energy_full": "50000000", "energy_now": "25000000",
                            "power_now": "10000000", "capacity": "50", "status": "Discharging"},
        },
        "hwmon": [
            {"name": "amdgpu", "power1_average": "12000000", "temp1_input": "57000"},
        ],
        "edp": {"card0-eDP-1": "1200x1920\n"},
        "cpuinfo": AMD_CPU,
    },
}


def build(name: str, dest) -> Path:
    spec = DEVICES[name]
    root = Path(dest)
    dmi = root / "sys/class/dmi/id"
    dmi.mkdir(parents=True, exist_ok=True)
    for k, v in spec["dmi"].items():
        (dmi / k).write_text(v + "\n")
    for ps, files in spec["power_supply"].items():
        d = root / "sys/class/power_supply" / ps
        d.mkdir(parents=True, exist_ok=True)
        for k, v in files.items():
            (d / k).write_text(v + "\n")
    for i, files in enumerate(spec["hwmon"]):
        d = root / "sys/class/hwmon" / f"hwmon{i}"
        d.mkdir(parents=True, exist_ok=True)
        for k, v in files.items():
            (d / k).write_text(v + "\n")
    for conn, modes in spec["edp"].items():
        d = root / "sys/class/drm" / conn
        d.mkdir(parents=True, exist_ok=True)
        (d / "modes").write_text(modes)
        (d / "status").write_text("connected\n")
    (root / "proc").mkdir(parents=True, exist_ok=True)
    (root / "proc/cpuinfo").write_text(spec["cpuinfo"])
    if spec.get("armoury"):
        d = root / "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl"
        d.mkdir(parents=True, exist_ok=True)
        (d / "current_value").write_text("17\n")
    return root
