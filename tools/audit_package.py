"""Audit a SweetSpot package before it is published (U3): what a new player installs must match what the docs promise.

    python3 -I tools/audit_package.py out/sweetspot.zip      # or a staging folder holding sweetspot/

Checks, and prints a JSON report (exit 1 on any error):
- what the plugin needs is there (frontend, backend, metadata, LICENSE, bundled profiles);
- the Ludusavi index, when bundled, travels with its licence; without it the plugin still starts (less coverage);
- nothing private or developer-only: the old `ia_local` switch, consent or player data, backups, caches, drafts, tests;
- no personal paths, e-mail addresses, SteamIDs or userdata ids in text files;
- bundled profiles carry their provenance and never claim a measurement on "your" console;
- safe archive entries: all under sweetspot/, no absolute or parent paths, no links, no setuid or world-writable files.
"""
from __future__ import annotations

import json
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = "sweetspot"
REQUIRED = ["dist/index.js", "main.py", "plugin.json", "package.json", "LICENSE"]
INDEX = "py_modules/advisor/data/ludusavi.json.gz"
INDEX_LICENSE = "py_modules/advisor/data/ludusavi-manifest.LICENSE"
# Names that only exist on a developer's or a player's device
FORBIDDEN_NAME = re.compile(r"(^|/)(ia_local|research\.json|\.env|\.git|node_modules|__pycache__|profiles-draft|tests|"
                            r"settings|applied|captures|discovered|backups?|sessions(\.json)?|power_log\.json|out)(/|$)"
                            r"|\.(bak|pyc|log|tmp|swp|zip)$|\.\d{8}-\d{6}\.bak$")
PRIVATE_TEXT = {
    "home_path": re.compile(r"/home/(?!deck/)[a-z_][a-z0-9_-]*/|/Users/[A-Za-z][\w.-]*/"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[a-z]{2,}\b"),
    "steamid": re.compile(r"\b7656119\d{10}\b"),
    "userdata_id": re.compile(r"userdata/\d{3,}"),
}
OWNER_CLAIM = re.compile(r"\b(tu|mi) (ally|deck|consola|equipo)\b|\byour (ally|deck|console|device|handheld)\b|"
                         r"\beste equipo\b|\bthis device\b", re.I)
TEXT_SUFFIX = {".py", ".json", ".js", ".md", ".txt", ".ts", ".css", ".html", ".LICENSE", ""}
# Emails allowed in shipped text: none known today (licences of bundled third-party code may add some)
ALLOWED_EMAIL = re.compile(r"noreply@|@users\.noreply\.github\.com")


def _entries(target: Path) -> dict[str, tuple[bytes, int]]:
    """{path inside the package: (bytes, unix mode)} for a zip or a staging folder."""
    out = {}
    if target.is_dir():
        for p in sorted(target.rglob("*")):
            if p.is_symlink():
                out[str(p.relative_to(target))] = (b"", stat.S_IFLNK | 0o777)
            elif p.is_file():
                out[str(p.relative_to(target))] = (p.read_bytes(), p.stat().st_mode)
        return out
    with zipfile.ZipFile(target) as z:
        for i in z.infolist():
            if i.is_dir():
                continue
            out[i.filename] = (z.read(i), i.external_attr >> 16)
    return out


def audit(target: Path) -> dict:
    errors, warnings = [], []
    files = _entries(Path(target))
    inside = {}
    for name, (data, mode) in files.items():
        pp = PurePosixPath(name)
        if pp.is_absolute() or ".." in pp.parts or not name.startswith(ROOT + "/"):
            errors.append(f"unsafe entry: {name}")
            continue
        rel = name[len(ROOT) + 1:]
        inside[rel] = (data, mode)
        if mode and stat.S_ISLNK(mode):
            errors.append(f"link: {rel}")
        if mode and mode & (stat.S_ISUID | stat.S_ISGID | stat.S_IWOTH):
            errors.append(f"permissions {oct(mode & 0o7777)}: {rel}")
        if FORBIDDEN_NAME.search(rel):
            errors.append(f"not for players: {rel}")
    for r in REQUIRED:
        if not inside.get(r, (b"",))[0]:
            errors.append(f"missing: {r}")
    profiles = sorted(r for r in inside if r.startswith("profiles/") and r.endswith(".json"))
    if not profiles:
        errors.append("missing: profiles/")
    index = bool(inside.get(INDEX, (b"",))[0])
    if index and not inside.get(INDEX_LICENSE, (b"",))[0]:
        errors.append(f"the Ludusavi index ships without its licence ({INDEX_LICENSE})")
    if not index:
        warnings.append("no Ludusavi index: the plugin starts, but finds the settings file of fewer games")

    for rel, (data, _) in inside.items():
        if Path(rel).suffix not in TEXT_SUFFIX and not rel.endswith("LICENSE"):
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for kind, rx in PRIVATE_TEXT.items():
            for mt in rx.finditer(text):
                if kind == "email" and ALLOWED_EMAIL.search(mt.group(0)):
                    continue
                errors.append(f"{kind} in {rel}: {mt.group(0)[:40]}")
                break
    for rel in profiles:
        try:
            prof = json.loads(inside[rel][0])
        except ValueError:
            errors.append(f"invalid JSON: {rel}")
            continue
        prov = prof.get("provenance") or {}
        if prov.get("source") != "bundled" or not prov.get("scope"):
            errors.append(f"no provenance: {rel}")
        if prof.get("research"):
            errors.append(f"an AI proposal shipped as a bundled profile: {rel}")
        claim = OWNER_CLAIM.search(json.dumps(prof, ensure_ascii=False))
        if claim:
            errors.append(f"claims a measurement on the player's console in {rel}: {claim.group(0)}")
    return {"ok": not errors, "files": len(inside), "profiles": len(profiles), "ludusavi_index": index,
            "errors": errors, "warnings": warnings}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -I tools/audit_package.py <sweetspot.zip | staging folder>")
    rep = audit(Path(sys.argv[1]))
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    sys.exit(0 if rep["ok"] else 1)
