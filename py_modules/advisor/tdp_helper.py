#!/usr/bin/env python3
"""Ayudante de TDP de Ally Advisor: el único código del plugin que funciona como root.

Solo sabe leer y escribir los tres límites de potencia de la ROG Ally (interfaz asus-armoury del kernel),
siempre con un número entero de vatios y dentro del mínimo y máximo que da el propio sistema. Los tres se
escriben con el mismo valor, cada uno ajustado a su rango (igual que Panel de Control).

Protocolo por stdin/stdout, una línea por orden:
  get        -> {"ok": true, "pl1": 13, "pl2": 15, "pl3": 15, "min": 7, "max": 25}
  set <W>    -> {"ok": true, "pl1": W, ...}   o  {"ok": false, "error": "..."}
Al cerrarse stdin (el plugin se ha descargado) termina.
"""

import json
import sys

BASE = "/sys/class/firmware-attributes/asus-armoury/attributes/"
RAILS = ("ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt")


def _read(rail: str, what: str) -> int:
    with open(BASE + rail + "/" + what) as f:
        return int(f.read().strip())


def state() -> dict:
    out = {"ok": True}
    for i, rail in enumerate(RAILS, 1):
        out[f"pl{i}"] = _read(rail, "current_value")
    out["min"] = _read(RAILS[0], "min_value")
    out["max"] = _read(RAILS[0], "max_value")
    return out


def set_watts(watts: int) -> dict:
    lo, hi = _read(RAILS[0], "min_value"), _read(RAILS[0], "max_value")
    if not lo <= watts <= hi:
        return {"ok": False, "error": f"{watts} W fuera de rango ({lo}-{hi} W)"}
    for rail in RAILS:
        v = max(_read(rail, "min_value"), min(watts, _read(rail, "max_value")))
        with open(BASE + rail + "/current_value", "w") as f:
            f.write(str(v))
    return state()


def main() -> None:
    for line in sys.stdin:
        cmd = line.split()
        try:
            if cmd == ["get"]:
                r = state()
            elif len(cmd) == 2 and cmd[0] == "set" and cmd[1].isdigit():
                r = set_watts(int(cmd[1]))
            else:
                r = {"ok": False, "error": "orden no válida"}
        except OSError as e:
            r = {"ok": False, "error": str(e)}
        sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
