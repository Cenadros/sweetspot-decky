#!/usr/bin/env bash
# Packages SweetSpot into out/sweetspot.zip (installable from Decky: Settings → Developer → Install Plugin from ZIP)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
pnpm build >/dev/null
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
D="$STAGE/sweetspot"; mkdir -p "$D"
cp -r dist main.py plugin.json package.json LICENSE profiles py_modules "$D/"; find "$D" -name __pycache__ -prune -exec rm -rf {} +
mkdir -p out; rm -f out/sweetspot.zip
python3 -I -c 'import shutil,sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], "sweetspot")' "$PWD/out/sweetspot" "$STAGE"
echo "OK: $PWD/out/sweetspot.zip"
