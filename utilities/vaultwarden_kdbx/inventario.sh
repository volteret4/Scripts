#!/usr/bin/env bash
# Inventario de Vaultwarden sin contraseñas ni notas, para ordenarlo (ver inventario.py).
# Uso: inventario.sh [salida.json]   (por defecto ~/.local/share/vaultwarden_kdbx/inventario.json)
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
source "$DIR/bw_sesion.sh"
salida="${1:-$HOME/.local/share/vaultwarden_kdbx/inventario.json}"
install -d -m 0700 "$(dirname "$salida")"

falla() { notify-send -a "Vaultwarden" -i dialog-error "Inventario de Vaultwarden: error" "$1" || true; echo "ERROR: $1" >&2; exit 1; }

abrir_bw "<b>Inventario de Vaultwarden</b>\n\nSaca la lista de entradas <b>sin contraseñas ni notas</b>\npara que Claude te ayude a ordenarlas.\n\nContraseña maestra:" || { echo "Cancelado"; exit 1; }
unset BW_PASSWORD
"$DIR/.venv/bin/python" -I "$DIR/inventario.py" "$salida" || falla "Falló el inventario"
