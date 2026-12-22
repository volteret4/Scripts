#!/usr/bin/env bash
# Copia mensual de Vaultwarden a un .kdbx (contraseña maestra + Database.keyx),
# guardada en la carpeta de Syncthing "keepassxc", que llega al móvil.
#
# Lo lanza a diario un timer de systemd: si ya hay copia de este mes no hace
# nada; si no, pide la contraseña maestra con pedir-secreto. Si cancelas, lo
# vuelve a pedir al día siguiente. `--forzar` hace la copia aunque ya exista.
#
# La primera vez pide también el client_id y el client_secret de la clave de
# API de la cuenta (web de Vaultwarden → Configuración → Seguridad → Claves →
# Ver clave API) y los guarda en el llavero (gnome-keyring).
set -euo pipefail

DESTINO="/mnt/windows/FTP/keepassxc/vaultwarden"
KEYFILE="$HOME/Documentos/keepassxc/Database.keyx"
CONSERVAR=12
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
source "$DIR/bw_sesion.sh"

mes="$(date +%Y-%m)"
salida="$DESTINO/vaultwarden-$mes.kdbx"

aviso() { notify-send -a "Vaultwarden" -i "${3:-dialog-password}" "$1" "$2" || true; }
falla() { aviso "Copia de Vaultwarden: error" "$1" dialog-error; echo "ERROR: $1" >&2; exit 1; }

if [[ "${1:-}" != "--forzar" && -e "$salida" ]]; then
    exit 0
fi
[[ -r "$KEYFILE" ]] || falla "No encuentro la key $KEYFILE"
[[ -d "$DESTINO" ]] || mkdir -p "$DESTINO" || falla "No puedo crear $DESTINO"

abrir_bw "<b>Copia mensual de Vaultwarden → KeePass</b>\n\nContraseña maestra de Vaultwarden.\nEl .kdbx usará esta misma contraseña y Database.keyx.\n\n(Si cancelas, te lo vuelvo a pedir mañana.)" || exit 0

resumen="$(KDBX_PASSWORD="$BW_PASSWORD" "$DIR/.venv/bin/python" -I "$DIR/vw_a_kdbx.py" "$salida" "$KEYFILE")" \
    || falla "Falló la conversión a kdbx"
unset BW_PASSWORD BW_SESSION

# Rotación: conservar las últimas $CONSERVAR copias.
ls -1 "$DESTINO"/vaultwarden-????-??.kdbx 2>/dev/null | sort | head -n -"$CONSERVAR" | xargs -r rm -f --

entradas="$(jq -r .entradas <<<"$resumen")"
adjuntos="$(jq -r .adjuntos <<<"$resumen")"
passkeys="$(jq -r '.sin_passkey | length' <<<"$resumen")"
extra=""
[[ "$passkeys" != 0 ]] && extra=" $passkeys tenían passkey (no exportable)."
aviso "Copia de Vaultwarden hecha" "$(basename "$salida"): $entradas entradas, $adjuntos adjuntos.$extra" dialog-information
echo "OK $salida $resumen"
