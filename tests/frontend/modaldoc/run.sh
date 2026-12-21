#!/bin/sh
# Separate-document regression of the U3 dialogs (V1 finding, 21-Dec-2026): Steam mounts showModal in the main
# window, where the panel's <style> does not exist. The parent page holds the panel's CSS; each dialog is drawn in an
# iframe's own document at 1280x800, 1920x1080 (ROG Ally X) and 854x508 (the window V1 measured), ES and EN, and
# driven with pad steps, real touch events and direct handler calls in headless Chrome.
# Usage: sh tests/frontend/modaldoc/run.sh [outdir]   CHROME="google-chrome" by default (a launcher such as
# "flatpak run --filesystem=/tmp com.google.Chrome" works too).
#
# The browser is this run's own: a new temporary profile, a port Chrome picks itself (DevToolsActivePort), and on exit
# every process started with that profile is stopped and waited for — the launcher's children too, which survive the
# launcher's own PID under Flatpak. Nothing else is touched: other browsers do not use this profile.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
WORK=$(mktemp -d)
PROF="$WORK/prof"
OUT=${1:-$WORK/res}
CHROME=${CHROME:-google-chrome}
CH=

# PIDs of this run's browser: any process whose command line names this run's profile
ours() {
  for p in /proc/[0-9]*; do
    [ -r "$p/cmdline" ] || continue
    c=$( (tr '\0' ' ' < "$p/cmdline") 2>/dev/null) || continue
    # matched by the shell itself: a grep would carry the pattern in its own command line and find itself
    case "$c" in *"--user-data-dir=$PROF "*|*"$PROF/"*) echo "${p#/proc/}" ;; esac
  done
  # and every descendant of the launcher (helpers that do not name the profile)
  [ -n "$CH" ] && kids "$CH"
}
kids() {
  for p in /proc/[0-9]*; do
    pp=$( (sed -n 's/^PPid:[[:space:]]*//p' "$p/status") 2>/dev/null) || continue
    if [ "$pp" = "$1" ]; then echo "${p#/proc/}"; kids "${p#/proc/}"; fi
  done
}
stop_browser() {
  [ -n "$CH" ] && kill "$CH" 2>/dev/null || true
  for sig in TERM TERM TERM KILL; do
    P=$(ours)
    [ -z "$P" ] && break
    kill -s $sig $P 2>/dev/null || true
    for i in 1 2 3 4 5 6 7 8 9 10; do [ -z "$(ours)" ] && break; sleep 0.2; done
  done
  [ -n "$CH" ] && wait "$CH" 2>/dev/null || true
  CH=
  LEFT=$(ours)
  if [ -n "$LEFT" ]; then echo "modaldoc: browser processes still running: $LEFT" >&2; return 1; fi
  rm -rf "$PROF" 2>/dev/null || true
}
trap 'stop_browser || true' EXIT
trap 'exit 130' INT TERM

cp -r "$HERE/stubs" "$HERE/entry.js" "$HERE/drive.mjs" "$HERE/page.html" "$HERE/tsconfig.json" "$WORK/"
cp -r "$REPO/src" "$WORK/src" && echo 'export { CSS };' >> "$WORK/src/index.tsx"
cd "$WORK"
"$REPO/node_modules/.bin/tsc" -p tsconfig.json >/dev/null 2>&1 || true # the stubs are untyped; out/ is what matters
test -f out/researchui.js
node "$HERE/bundle.mjs" entry.js bench.js # rollup resolves from the repo; the stubs from here
mkdir -p "$PROF"
$CHROME --headless=new --disable-gpu --hide-scrollbars --no-first-run --no-default-browser-check \
  --allow-file-access-from-files --remote-debugging-port=0 --user-data-dir="$PROF" about:blank >/dev/null 2>&1 &
CH=$!
PORT=
for i in $(seq 1 150); do
  [ -s "$PROF/DevToolsActivePort" ] && PORT=$(head -n 1 "$PROF/DevToolsActivePort")
  [ -n "$PORT" ] && node -e "fetch('http://127.0.0.1:$PORT/json/version').then(()=>process.exit(0),()=>process.exit(1))" && break
  sleep 0.2
done
[ -n "$PORT" ] || { echo "modaldoc: the browser did not start" >&2; exit 1; }
rc=0
node drive.mjs "$PORT" "$OUT" || rc=$?
# the browser and all its processes first, then its profile
stop_browser || rc=1
exit $rc
