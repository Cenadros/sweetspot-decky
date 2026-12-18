"""Release notes from CHANGELOG.md. Every version section has exactly two parts, English (### What's new) and
Spanish (### Novedades), each a list of "- " items, the same number in both.

Usage:
  python3 scripts/release_notes.py 0.2.0     checks that version's section and prints it (the release body)
  python3 scripts/release_notes.py --check   checks every section; an empty Unreleased is fine
"""
import re
import sys
from pathlib import Path

LANGS = ("### What's new", "### Novedades")
CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def sections(text: str) -> dict[str, str]:
    """{version: body} for every "## [version]" heading."""
    parts = re.split(r"^## \[([^\]]+)\][^\n]*\n", text, flags=re.M)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def problems(version: str, body: str) -> list[str]:
    if not body:
        return [f"{version}: no notes"]
    heads = re.findall(r"^###.*$", body, re.M)
    if sorted(heads) != sorted(LANGS):
        return [f"{version}: the headings must be exactly {' and '.join(repr(h) for h in LANGS)} "
                f"(straight apostrophe), found {heads}"]
    counts = {}
    for h in LANGS:
        part = re.search(rf"^{re.escape(h)}\s*\n(.*?)(?=^### |\Z)", body, re.M | re.S).group(1)
        counts[h] = len(re.findall(r"^- ", part, re.M))
    if 0 in counts.values():
        return [f"{version}: a language has no '- ' items {counts}"]
    if len(set(counts.values())) > 1:
        return [f"{version}: the languages have different numbers of items {counts}"]
    return []


def main() -> int:
    args = sys.argv[1:]
    secs = sections(CHANGELOG.read_text(encoding="utf-8"))
    if "Unreleased" not in secs:
        print("CHANGELOG.md has no '## [Unreleased]' heading", file=sys.stderr)
        return 1
    if args == ["--check"]:
        errs = [e for v, b in secs.items() if not (v == "Unreleased" and not b) for e in problems(v, b)]
    elif len(args) == 1:
        v = args[0]
        errs = problems(v, secs[v]) if v in secs else [f"CHANGELOG.md has no section for {v}"]
    else:
        print(__doc__, file=sys.stderr)
        return 2
    for e in errs:
        print(e, file=sys.stderr)
    if errs:
        return 1
    if args != ["--check"]:
        print(secs[args[0]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
