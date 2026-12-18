"""Prints the CHANGELOG.md section of one version (the release notes). Fails if it is missing or empty.

Usage: python3 scripts/release_notes.py 0.2.0
"""
import re
import sys
from pathlib import Path

version = sys.argv[1]
text = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text(encoding="utf-8")
m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
body = m.group(1).strip() if m else ""
if not body:
    sys.exit(f"CHANGELOG.md has no notes for {version}")
print(body)
