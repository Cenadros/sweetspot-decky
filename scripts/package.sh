#!/usr/bin/env bash
# Empaqueta Ally Advisor en out/ally-advisor.zip (instalable desde Decky: Ajustes → Desarrollador → Instalar desde ZIP)
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
pnpm build >/dev/null
STAGE=$(mktemp -d); trap 'rm -rf "$STAGE"' EXIT
D="$STAGE/ally-advisor"; mkdir -p "$D"
cp -r dist main.py plugin.json package.json LICENSE profiles py_modules "$D/"; find "$D" -name __pycache__ -prune -exec rm -rf {} +
mkdir -p out; rm -f out/ally-advisor.zip
python3 -I -c 'import shutil,sys; shutil.make_archive(sys.argv[1], "zip", sys.argv[2], "ally-advisor")' "$PWD/out/ally-advisor" "$STAGE"
echo "OK: $PWD/out/ally-advisor.zip"
