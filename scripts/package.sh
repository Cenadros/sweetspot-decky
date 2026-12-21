#!/usr/bin/env bash
# Packages SweetSpot into out/sweetspot.zip (installable from Decky: Settings → Developer → Install Plugin from ZIP).
# SWEETSPOT_OUT=<folder> writes it elsewhere (audits and tests: never over a zip a pending install dialog may read).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
pnpm build >/dev/null
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
D="$STAGE/sweetspot"; mkdir -p "$D"
cp -r dist main.py plugin.json package.json LICENSE profiles py_modules "$D/"; find "$D" -name __pycache__ -prune -exec rm -rf {} +
# Refuse to ship a zip without what the plugin needs (ludusavi.json.gz is generated, not in git: tools/build_ludusavi.py)
for f in dist/index.js main.py plugin.json package.json LICENSE py_modules/advisor/data/ludusavi.json.gz \
         py_modules/advisor/data/ludusavi-manifest.LICENSE; do  # the index travels with its licence
  [ -s "$D/$f" ] || { echo "missing in the package: $f" >&2; exit 1; }
done
[ -n "$(ls "$D/profiles")" ] || { echo "missing in the package: profiles/" >&2; exit 1; }
OUT=$(realpath -m "${SWEETSPOT_OUT:-out}")
mkdir -p "$OUT"; rm -f "$OUT/sweetspot.zip"
python3 -I -c 'import shutil,sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], "sweetspot")' "$OUT/sweetspot" "$STAGE"
# Nothing private or developer-only, provenance in every profile, safe entries (docs/AUDITORIA_INSTALACION_LIMPIA.es.md)
python3 -I tools/audit_package.py "$OUT/sweetspot.zip" >/dev/null || {
  python3 -I tools/audit_package.py "$OUT/sweetspot.zip" >&2; rm -f "$OUT/sweetspot.zip"; exit 1; }
echo "OK: $OUT/sweetspot.zip"
