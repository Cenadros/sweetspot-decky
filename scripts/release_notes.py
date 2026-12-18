"""Release notes from CHANGELOG.md. Every version has the same notes in English (### What's new) and Spanish
(### Novedades), with the same number of items.

Usage:
  python3 scripts/release_notes.py 0.2.0           prints that version's notes (the release body)
  python3 scripts/release_notes.py --check [VER]   only checks them (default: Unreleased); exit 1 if wrong
"""
import re
import sys
from pathlib import Path

LANGS = ("### What's new", "### Novedades")


def section(text: str, version: str) -> str:
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else ""


def problems(body: str, version: str) -> list[str]:
    if not body:
        return [f"CHANGELOG.md has no notes for {version}"]
    out = []
    parts = {}
    for i, h in enumerate(LANGS):
        m = re.search(rf"^{re.escape(h)}\s*\n(.*?)(?=^### |\Z)", body, re.M | re.S)
        items = re.findall(r"^- ", m.group(1), re.M) if m else []
        if not items:
            out.append(f"{version}: missing or empty '{h}'")
        parts[h] = len(items)
    if not out and len(set(parts.values())) > 1:
        out.append(f"{version}: the languages have different numbers of items {parts}")
    return out


def main() -> int:
    args = sys.argv[1:]
    check = "--check" in args
    args = [a for a in args if a != "--check"]
    version = args[0] if args else "Unreleased"
    text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
    body = section(text, version)
    if check and version == "Unreleased" and not body:
        return 0  # right after a release, nothing new yet
    errs = problems(body, version)
    for e in errs:
        print(e, file=sys.stderr)
    if errs:
        return 1
    if not check:
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
