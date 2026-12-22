#!/usr/bin/env bash
# Reorganiza la bóveda según plan.json (organizar.py). Uso:
#   organizar.sh            aplica ~/.local/share/vaultwarden_kdbx/plan.json
#   organizar.sh --deshacer deshace con el último deshacer-*.json
# Levanta `bw serve` solo en 127.0.0.1 mientras dura y lo para al acabar.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
source "$DIR/bw_sesion.sh"
DATOS="$HOME/.local/share/vaultwarden_kdbx"
PUERTO=8087
falla() { notify-send -a "Vaultwarden" -i dialog-error "Organizar Vaultwarden: error" "$1" || true; echo "ERROR: $1" >&2; exit 1; }

if [[ "${1:-}" == "--deshacer" ]]; then
    deshacer="$(ls -1t "$DATOS"/deshacer-*.json 2>/dev/null | head -1)"
    [[ -n "$deshacer" ]] || falla "No hay ningún deshacer-*.json"
    texto="<b>Deshacer la reorganización de Vaultwarden</b>\n\n$(basename "$deshacer")\n\nContraseña maestra:"
else
    [[ -s "$DATOS/plan.json" ]] || falla "No hay plan.json: ejecuta antes organizar.py"
    resumen="$(jq -r '"\(.mover|length) movimientos y \(.borrar|length) duplicados a la papelera"' "$DATOS/plan.json")"
    texto="<b>Reorganizar Vaultwarden</b>\n\n$resumen\n(se puede deshacer con organizar.sh --deshacer)\n\nContraseña maestra:"
fi

abrir_bw "$texto" || { echo "Cancelado"; exit 1; }
unset BW_PASSWORD
bw serve --hostname 127.0.0.1 --port "$PUERTO" >/dev/null 2>&1 &
serve=$!
trap 'kill "$serve" 2>/dev/null || true; _cerrar_bw' EXIT

cd "$DIR"
if [[ -n "${deshacer:-}" ]]; then
    .venv/bin/python -I deshacer.py "$deshacer" --puerto "$PUERTO"
else
    .venv/bin/python -I aplicar.py "$DATOS/plan.json" "$DATOS/deshacer-$(date +%Y%m%d-%H%M%S).json" --puerto "$PUERTO"
fi
notify-send -a "Vaultwarden" -i dialog-information "Vaultwarden reorganizado" "Hecho. Abre la app y tira para sincronizar." || true
