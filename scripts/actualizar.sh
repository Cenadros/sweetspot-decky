#!/bin/bash
# Builds SweetSpot and installs it into Decky with a single command (Game Mode, or Desktop with Steam running).
# Usage: sweetspot-actualizar                    (build from the project and install here)
#        sweetspot-actualizar --sin-compilar     (alias: --no-build; repackage without building the frontend)
#        sweetspot-actualizar --zip PATH         (install that zip as it is, e.g. a beta build from CI)
#        sweetspot-actualizar --host NAME        (install on another handheld over SSH; NAME is an ssh host,
#                                                 e.g. one from ~/.ssh/config. Needs key auth and, there,
#                                                 Decky's "Allow remote CEF debugging")
# Works the same as Decky's "Install from ZIP": serves the zip on that machine's 127.0.0.1, requests the
# install and confirms the dialog. No password needed.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
CDP="$DIR/tools/cdp/eval.mjs"

BUILD=1
HOST=""
GIVEN_ZIP=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --sin-compilar|--no-build) BUILD=0 ;;
    --host) HOST="${2:?--host needs an ssh host}"; shift ;;
    --zip) GIVEN_ZIP="$(readlink -f "${2:?--zip needs a path}")"; BUILD=0; shift ;;
    *) echo "unknown option: $1"; exit 1 ;;
  esac
  shift
done

# Remote: one multiplexed SSH connection carries the CEF tunnel and every
# shell step, so sshd's per-source penalties never see a burst of logins.
TUN=""; SOCK=""
cleanup() {
  [[ -n "$SOCK" ]] && ssh -S "$SOCK" -O exit "$HOST" 2>/dev/null
  [[ -n "$TUN" ]] && kill "$TUN" 2>/dev/null
  [[ -n "$SOCK" ]] && rm -rf "$(dirname "$SOCK")"
  true
}
trap cleanup EXIT
if [[ -n "$HOST" ]]; then
  export CDP_PORT=$(( 40000 + RANDOM % 10000 ))
  SOCK="$(mktemp -d)/ctl"
  ssh -M -S "$SOCK" -o ControlPersist=no -o ExitOnForwardFailure=yes -o ConnectTimeout=8 \
    -N -L "$CDP_PORT:127.0.0.1:8080" "$HOST" &
  TUN=$!
  for _ in $(seq 20); do [[ -S "$SOCK" ]] && break; sleep 0.5; done
  [[ -S "$SOCK" ]] || { echo "Cannot connect to $HOST over SSH"; exit 1; }
  run() { ssh -S "$SOCK" "$HOST" "$@"; }
else
  export CDP_PORT=8080
  run() { bash -c "$*"; }
fi

curl -s --max-time 3 "http://localhost:$CDP_PORT/json" >/dev/null \
  || { echo "Steam is not running with CEF debugging on ${HOST:-this machine}:8080"; exit 1; }

if [[ -n "$GIVEN_ZIP" ]]; then
  ZIP="$GIVEN_ZIP"  # installed as it is: nothing is built or repackaged
else
  if [[ $BUILD == 1 ]]; then
    echo "· Building…"
    (cd "$DIR" && pnpm run build >/dev/null 2>&1) || { echo "Build failed"; exit 1; }
  fi
  # Always repackage: with --no-build the zip must still hold the current dist/
  (cd "$DIR" && bash scripts/package.sh >/dev/null 2>&1) || { echo "Packaging failed"; exit 1; }
  ZIP="$DIR/out/sweetspot.zip"
fi
[[ -f "$ZIP" ]] || { echo "$ZIP does not exist"; exit 1; }
H=$(sha256sum "$ZIP" | cut -d' ' -f1)
PORT=$(( 20000 + RANDOM % 20000 ))

# Serve the zip on the target's loopback for at most 2 minutes
SRV=$(run 'mktemp -d')
if [[ -n "$HOST" ]]; then
  scp -q -o ControlPath="$SOCK" "$ZIP" "$HOST:$SRV/sweetspot.zip"
else
  cp "$ZIP" "$SRV/sweetspot.zip"
fi
# setsid: over SSH the server must outlive the session that starts it
run "cd '$SRV' && setsid -f sh -c 'timeout 120 python3 -I -m http.server $PORT --bind 127.0.0.1; rm -rf $SRV' </dev/null >/dev/null 2>&1"
sleep 1

LOG='$HOME/homebrew/logs/sweetspot'
BEFORE=$(run "ls -td $LOG/* 2>/dev/null | head -1" || true)
INSTALLED=$(node "$CDP" SharedJSContext 'DeckyPluginLoader.deckyState.publicState().plugins.some(p=>p.name==="SweetSpot")')
TYPE=0; [[ "$INSTALLED" == "true" ]] && TYPE=2
echo "· Asking Decky${HOST:+ on $HOST} to $([[ $TYPE == 2 ]] && echo update || echo install) SweetSpot…"
node "$CDP" SharedJSContext "DeckyBackend.call('utilities/install_plugin','http://127.0.0.1:$PORT/sweetspot.zip','SweetSpot','dev','$H',$TYPE).then(()=>'ok').catch(e=>'error '+e)" >/dev/null &

# Confirm Decky's dialog (same effect as pressing the button; labels cover Spanish and English UIs)
n=0
for i in $(seq 20); do
  sleep 1
  n=$(node "$CDP" BigPicture '(()=>{const b=[...document.querySelectorAll("button, .DialogButton, [role=button]")].filter(e=>["Actualizar","Instalar","Update","Install"].includes(e.innerText.trim())&&!e.closest(".aa-upd-m")); b.forEach(x=>x.click()); return b.length})()' 2>/dev/null || echo 0)
  [[ "$n" != "0" ]] && break
done
[[ "$n" == "0" ]] && { echo "Decky's confirmation dialog did not appear"; exit 1; }

# Wait for Decky to load it (do not rebuild the zip meanwhile: Decky checks the SHA)
# Matches the backend's load log line in main.py, in its Spanish or English wording
for i in $(seq 40); do
  sleep 1
  L=$(run "ls -td $LOG/* 2>/dev/null | head -1" || true)
  if [[ -n "$L" && "$L" != "$BEFORE" ]] && run "grep -qE 'SweetSpot (cargado|loaded)' '$L'"; then
    echo "✓ SweetSpot installed and loaded${HOST:+ on $HOST}"; exit 0
  fi
done
echo "Install sent; Decky has not confirmed loading yet (check the Decky menu)."
