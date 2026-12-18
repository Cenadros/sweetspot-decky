#!/usr/bin/env bash
# Packages SweetSpot into out/sweetspot.zip (installable from Decky: Settings → Developer → Install Plugin from ZIP)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
pnpm build >/dev/null
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
D="$STAGE/sweetspot"; mkdir -p "$D"
cp -r dist main.py plugin.json package.json LICENSE profiles py_modules "$D/"; find "$D" -name __pycache__ -prune -exec rm -rf {} +
# Refuse to ship a zip without what the plugin needs (ludusavi.json.gz is generated, not in git: tools/build_ludusavi.py)
for f in dist/index.js main.py plugin.json package.json LICENSE py_modules/advisor/data/ludusavi.json.gz; do
  [ -s "$D/$f" ] || { echo "missing in the package: $f" >&2; exit 1; }
done
[ -n "$(ls "$D/profiles")" ] || { echo "missing in the package: profiles/" >&2; exit 1; }
mkdir -p out; rm -f out/sweetspot.zip
python3 -I -c 'import shutil,sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], "sweetspot")' "$PWD/out/sweetspot" "$STAGE"
echo "OK: $PWD/out/sweetspot.zip"
