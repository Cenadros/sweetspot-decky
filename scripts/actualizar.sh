#!/bin/bash
# Compila Ally Advisor y lo instala en Decky con un solo comando (modo juego o escritorio con Steam abierto).
# Uso: ally-actualizar            (compila desde el proyecto e instala)
#      ally-actualizar --sin-compilar
# Funciona igual que «Instalar desde zip» de Decky: sirve el zip en 127.0.0.1, pide la instalación
# y confirma el diálogo. No necesita contraseña.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
CDP="$DIR/tools/cdp/eval.mjs"
BP="$(printf 'Modo Big\xc2\xa0Picture de Steam')"

curl -s --max-time 3 http://localhost:8080/json >/dev/null || { echo "Steam no está abierto con depuración (CEF) en :8080"; exit 1; }

if [[ "${1:-}" != "--sin-compilar" ]]; then
  echo "· Compilando…"
  (cd "$DIR" && pnpm run build >/dev/null 2>&1 && bash scripts/package.sh >/dev/null 2>&1)
fi
ZIP="$DIR/out/ally-advisor.zip"
[[ -f "$ZIP" ]] || { echo "No existe $ZIP"; exit 1; }

SRV="$(mktemp -d)"
cp "$ZIP" "$SRV/ally-advisor.zip"
PORT=$(( 20000 + RANDOM % 20000 ))
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$SRV" >/dev/null 2>&1 &
HTTP=$!
trap 'kill $HTTP 2>/dev/null; rm -rf "$SRV"' EXIT
sleep 1

H=$(sha256sum "$SRV/ally-advisor.zip" | cut -d' ' -f1)
LOG="$HOME/homebrew/logs/ally-advisor"
BEFORE=$(ls -td "$LOG"/* 2>/dev/null | head -1 || true)
INSTALLED=$(node "$CDP" SharedJSContext 'DeckyPluginLoader.deckyState.publicState().plugins.some(p=>p.name==="Ally Advisor")')
TYPE=0; [[ "$INSTALLED" == "true" ]] && TYPE=2
echo "· Pidiendo a Decky que $([[ $TYPE == 2 ]] && echo actualice || echo instale) Ally Advisor…"
node "$CDP" SharedJSContext "DeckyBackend.call('utilities/install_plugin','http://127.0.0.1:$PORT/ally-advisor.zip','Ally Advisor','dev','$H',$TYPE).then(()=>'ok').catch(e=>'error '+e)" >/dev/null &

# Confirmar el diálogo de Decky (mismo efecto que pulsar el botón)
for i in $(seq 20); do
  sleep 1
  n=$(node "$CDP" "$BP" '(()=>{const b=[...document.querySelectorAll("button, .DialogButton, [role=button]")].filter(e=>["Actualizar","Instalar","Update","Install"].includes(e.innerText.trim())); b.forEach(x=>x.click()); return b.length})()' 2>/dev/null || echo 0)
  [[ "$n" != "0" ]] && break
done
[[ "$n" == "0" ]] && { echo "No apareció el diálogo de Decky"; exit 1; }

# Esperar a que Decky lo cargue (no regenerar el zip mientras tanto: Decky comprueba el SHA)
for i in $(seq 40); do
  sleep 1
  L=$(ls -td "$LOG"/* 2>/dev/null | head -1 || true)
  if [[ -n "$L" && "$L" != "$BEFORE" ]] && grep -q "Ally Advisor cargado" "$L"; then
    echo "✓ Ally Advisor instalado y cargado"; exit 0
  fi
done
echo "Instalación enviada; Decky aún no ha confirmado la carga (mira el menú de Decky)."
