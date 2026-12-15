#!/usr/bin/env python3
"""Genera py_modules/advisor/data/ludusavi.json.gz a partir del manifiesto de Ludusavi.

Uso:  tools/build_ludusavi.py [manifest.yaml] [--out ruta.json.gz]
Sin argumento descarga https://raw.githubusercontent.com/mtkennerly/ludusavi-manifest/master/data/manifest.yaml

Solo guarda las rutas marcadas como «config» (ajustes, no partidas) que sirvan con Proton:
Windows o sin sistema concreto. Formato:
  {"v": fecha, "steam": {"<appid>": [[tipo, ruta], ...]}, "names": {"<nombre normalizado>": [...]}}
  tipo: "f" archivo o carpeta (Windows/Proton), "fl" (Linux nativo), "r" clave de registro.
Licencia del manifiesto: MIT (mtkennerly/ludusavi-manifest), datos derivados de PCGamingWiki.
"""
import gzip
import json
import re
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import yaml

URL = "https://raw.githubusercontent.com/mtkennerly/ludusavi-manifest/master/data/manifest.yaml"
OUT = Path(__file__).resolve().parent.parent / "py_modules/advisor/data/ludusavi.json.gz"


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def usable(spec, os_name="windows") -> bool:
    spec = spec or {}
    if "config" not in (spec.get("tags") or []):
        return False
    whens = spec.get("when") or []
    if not whens:
        return os_name == "windows"
    return any(w.get("os") in ((None, "windows") if os_name == "windows" else ("linux",))
               and w.get("store") in (None, "steam") for w in whens)


def main():
    args = sys.argv[1:]
    out_path = OUT
    if "--out" in args:
        i = args.index("--out")
        out_path = Path(args[i + 1]).expanduser()
        del args[i:i + 2]
    if args:
        src = Path(args[0])
    else:
        src = Path(tempfile.mkdtemp(prefix="ally-ludusavi-")) / "manifest.yaml"
        req = urllib.request.Request(URL, headers={"User-Agent": "ally-advisor"})
        with urllib.request.urlopen(req, timeout=120) as r, open(src, "wb") as f:
            f.write(r.read())
    data = yaml.load(src.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    steam, names = {}, {}
    for name, g in data.items():
        entries = [["f", p] for p, s in (g.get("files") or {}).items() if usable(s)]
        entries += [["r", p] for p, s in (g.get("registry") or {}).items() if usable(s)]
        entries += [["fl", p] for p, s in (g.get("files") or {}).items() if usable(s, "linux")]
        if not entries:
            continue
        sid = (g.get("steam") or {}).get("id")
        if sid:
            steam[str(sid)] = entries
        names.setdefault(norm(name), entries)
    if len(steam) < 3000:  # manifiesto roto o incompleto: no sustituir el índice bueno
        sys.exit(f"Manifiesto sospechoso ({len(steam)} juegos): no se actualiza")
    out = {"v": time.strftime("%Y-%m-%d"), "steam": steam, "names": names}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(out, f, separators=(",", ":"))
    tmp.replace(out_path)
    if not args:
        src.unlink(missing_ok=True)
        src.parent.rmdir()
    print(f"{out_path}: {len(steam)} juegos de Steam, {len(names)} nombres, {out_path.stat().st_size // 1024} KiB")


if __name__ == "__main__":
    main()
