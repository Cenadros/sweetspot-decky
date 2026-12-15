#!/bin/bash
# Builds SweetSpot and installs it into Decky with a single command (Game Mode, or Desktop with Steam running).
# Usage: sweetspot-actualizar                    (build from the project and install)
#        sweetspot-actualizar --sin-compilar     (alias: --no-build; install the existing out/sweetspot.zip)
# Works the same as Decky's "Install from ZIP": serves the zip on 127.0.0.1, requests the install
# and confirms the dialog. No password needed.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
CDP="$DIR/tools/cdp/eval.mjs"
# CEF tab title of the Big Picture UI (Spanish Steam client; matched at runtime, do not translate)
BP="$(printf 'Modo Big\xc2\xa0Picture de Steam')"

curl -s --max-time 3 http://localhost:8080/json >/dev/null || { echo "Steam is not running with CEF debugging on :8080"; exit 1; }

if [[ "${1:-}" != "--sin-compilar" && "${1:-}" != "--no-build" ]]; then
  echo "· Building…"
  (cd "$DIR" && pnpm run build >/dev/null 2>&1 && bash scripts/package.sh >/dev/null 2>&1)
fi
ZIP="$DIR/out/sweetspot.zip"
[[ -f "$ZIP" ]] || { echo "$ZIP does not exist"; exit 1; }

SRV="$(mktemp -d)"
cp "$ZIP" "$SRV/sweetspot.zip"
PORT=$(( 20000 + RANDOM % 20000 ))
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$SRV" >/dev/null 2>&1 &
HTTP=$!
trap 'kill $HTTP 2>/dev/null; rm -rf "$SRV"' EXIT
sleep 1

H=$(sha256sum "$SRV/sweetspot.zip" | cut -d' ' -f1)
LOG="$HOME/homebrew/logs/sweetspot"
BEFORE=$(ls -td "$LOG"/* 2>/dev/null | head -1 || true)
INSTALLED=$(node "$CDP" SharedJSContext 'DeckyPluginLoader.deckyState.publicState().plugins.some(p=>p.name==="SweetSpot")')
TYPE=0; [[ "$INSTALLED" == "true" ]] && TYPE=2
echo "· Asking Decky to $([[ $TYPE == 2 ]] && echo update || echo install) SweetSpot…"
node "$CDP" SharedJSContext "DeckyBackend.call('utilities/install_plugin','http://127.0.0.1:$PORT/sweetspot.zip','SweetSpot','dev','$H',$TYPE).then(()=>'ok').catch(e=>'error '+e)" >/dev/null &

# Confirm Decky's dialog (same effect as pressing the button; labels cover Spanish and English UIs)
for i in $(seq 20); do
  sleep 1
  n=$(node "$CDP" "$BP" '(()=>{const b=[...document.querySelectorAll("button, .DialogButton, [role=button]")].filter(e=>["Actualizar","Instalar","Update","Install"].includes(e.innerText.trim())); b.forEach(x=>x.click()); return b.length})()' 2>/dev/null || echo 0)
  [[ "$n" != "0" ]] && break
done
[[ "$n" == "0" ]] && { echo "Decky's confirmation dialog did not appear"; exit 1; }

# Wait for Decky to load it (do not rebuild the zip meanwhile: Decky checks the SHA)
# Matches the backend's load log line in main.py, in its Spanish or English wording
for i in $(seq 40); do
  sleep 1
  L=$(ls -td "$LOG"/* 2>/dev/null | head -1 || true)
  if [[ -n "$L" && "$L" != "$BEFORE" ]] && grep -qE "SweetSpot (cargado|loaded)" "$L"; then
    echo "✓ SweetSpot installed and loaded"; exit 0
  fi
done
echo "Install sent; Decky has not confirmed loading yet (check the Decky menu)."
