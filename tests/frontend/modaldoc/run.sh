#!/bin/sh
# Separate-document regression of the U3 dialogs (V1 finding, 21-Dec-2026): Steam mounts showModal in the main
# window, where the panel's <style> does not exist. The parent page holds the panel's CSS; each dialog is drawn in an
# iframe's own document at 1280x800, 1920x1080 (ROG Ally X) and 854x508 (the window V1 measured), ES and EN, and
# driven with pad steps, real touch events and direct handler calls in headless Chrome.
# Usage: sh tests/frontend/modaldoc/run.sh [outdir]   CHROME="google-chrome" by default.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
WORK=$(mktemp -d)
OUT=${1:-$WORK/res}
CHROME=${CHROME:-google-chrome}
PORT=${PORT:-9347}
CH=
trap '[ -n "$CH" ] && kill $CH 2>/dev/null; true' EXIT
cp -r "$HERE/stubs" "$HERE/entry.js" "$HERE/drive.mjs" "$HERE/page.html" "$HERE/tsconfig.json" "$WORK/"
cp -r "$REPO/src" "$WORK/src" && echo 'export { CSS };' >> "$WORK/src/index.tsx"
cd "$WORK"
"$REPO/node_modules/.bin/tsc" -p tsconfig.json >/dev/null 2>&1 || true # the stubs are untyped; out/ is what matters
test -f out/researchui.js
node "$HERE/bundle.mjs" entry.js bench.js # rollup resolves from the repo; the stubs from here
$CHROME --headless=new --disable-gpu --hide-scrollbars --no-first-run --allow-file-access-from-files \
  --remote-debugging-port=$PORT --user-data-dir="$WORK/prof" about:blank >/dev/null 2>&1 &
CH=$!
for i in $(seq 1 100); do node -e "fetch('http://127.0.0.1:$PORT/json/version').then(()=>process.exit(0),()=>process.exit(1))" && break; sleep 0.2; done
rc=0
node drive.mjs $PORT "$OUT" || rc=$?
# Chrome first, then its profile: removing it while Chrome still writes fails
kill $CH 2>/dev/null || true
wait $CH 2>/dev/null || true
CH=
rm -rf "$WORK/prof" 2>/dev/null || true
exit $rc
