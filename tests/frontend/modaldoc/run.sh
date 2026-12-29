#!/bin/sh
# Separate-document regression of the U3 dialogs (V1 finding, 21-Dec-2026): Steam mounts showModal in the main
# window, where the panel's <style> does not exist. The parent page holds the panel's CSS; each dialog is drawn in an
# iframe's own document at 1280x800, 1920x1080 (ROG Ally X) and 854x508 (the window V1 measured), ES and EN, and
# driven with pad steps, real touch events and direct handler calls in headless Chrome.
# Usage: sh tests/frontend/modaldoc/run.sh [outdir]   CHROME="google-chrome" by default (a launcher such as
# "flatpak run --filesystem=/tmp com.google.Chrome" works too).
# DRIVE=diagnosis.mjs runs, in the same way, the diagnosis' preview (its button and its dialog) instead of the U3 dialogs.
#
# The browser is this run's own, started, tracked and stopped by browser.mjs: its own session and process group, a new
# temporary profile, a port Chrome picks (DevToolsActivePort). Every process of the run (the launcher's descendants,
# its group, and the exact profile argument where Flatpak's portal starts Chrome's sandbox outside that tree) is tracked
# from the start and verified gone before the profile is deleted; otherwise the run fails and says so.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
WORK=$(mktemp -d)
OUT=${1:-$WORK/res}
CHROME=${CHROME:-google-chrome}
DRIVE=${DRIVE:-drive.mjs} # or diagnosis.mjs, the diagnosis' preview

cp -r "$HERE/stubs" "$HERE/entry.js" "$HERE/drive.mjs" "$HERE/diagnosis.mjs" "$REPO/tests/frontend/fixtures/diagnosis.json" "$HERE/page.html" "$HERE/tsconfig.json" "$WORK/"
cp -r "$REPO/src" "$WORK/src" && echo 'export { CSS };' >> "$WORK/src/index.tsx"
cd "$WORK"
"$REPO/node_modules/.bin/tsc" -p tsconfig.json >/dev/null 2>&1 || true # the stubs are untyped; out/ is what matters
test -f out/researchui.js
node "$HERE/bundle.mjs" entry.js bench.js # rollup resolves from the repo; the stubs from here
# drive.mjs's port comes from the supervisor (@PORT); its exit status is the run's, or 1 if cleanup is not verified
exec node "$HERE/browser.mjs" --profile "$WORK/prof" --launch "$CHROME" -- node "$DRIVE" @PORT "$OUT"
