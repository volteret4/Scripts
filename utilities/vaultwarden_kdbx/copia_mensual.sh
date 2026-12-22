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

SERVIDOR="https://vaultwarden.pollete.duckdns.org"
DESTINO="/mnt/windows/FTP/keepassxc/vaultwarden"
KEYFILE="$HOME/Documentos/keepassxc/Database.keyx"
CONSERVAR=12
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PEDIR="$HOME/.local/bin/pedir-secreto"
export PATH="$HOME/.local/bin:$PATH"
# bw con su propio directorio, para no mezclarlo con otros usos del cliente.
export BITWARDENCLI_APPDATA_DIR="$HOME/.local/share/vaultwarden_kdbx/bw"

mes="$(date +%Y-%m)"
salida="$DESTINO/vaultwarden-$mes.kdbx"

aviso() { notify-send -a "Vaultwarden" -i "${3:-dialog-password}" "$1" "$2" || true; }
falla() { aviso "Copia de Vaultwarden: error" "$1" dialog-error; echo "ERROR: $1" >&2; exit 1; }

if [[ "${1:-}" != "--forzar" && -e "$salida" ]]; then
    exit 0
fi
[[ -r "$KEYFILE" ]] || falla "No encuentro la key $KEYFILE"
[[ -d "$DESTINO" ]] || mkdir -p "$DESTINO" || falla "No puedo crear $DESTINO"

secreto() { secret-tool lookup servicio vaultwarden_kdbx campo "$1" 2>/dev/null || true; }
guardar() { secret-tool store --label="vaultwarden_kdbx $1" servicio vaultwarden_kdbx campo "$1"; }

BW_CLIENTID="$(secreto client_id)"
BW_CLIENTSECRET="$(secreto client_secret)"
if [[ -z "$BW_CLIENTID" || -z "$BW_CLIENTSECRET" ]]; then
    BW_CLIENTID="$(PEDIR_SECRETO_TITULO="Vaultwarden: primera vez" PEDIR_SECRETO_TEXTO="Clave de API de tu cuenta\n(Configuración → Seguridad → Claves → Ver clave API)\n\n<b>client_id</b> (user.xxxx):" "$PEDIR")" || exit 0
    BW_CLIENTSECRET="$(PEDIR_SECRETO_TITULO="Vaultwarden: primera vez" PEDIR_SECRETO_TEXTO="<b>client_secret</b> de la misma clave de API:" "$PEDIR")" || exit 0
    printf '%s' "$BW_CLIENTID" | guardar client_id
    printf '%s' "$BW_CLIENTSECRET" | guardar client_secret
fi
export BW_CLIENTID BW_CLIENTSECRET

BW_PASSWORD="$(PEDIR_SECRETO_TITULO="Copia mensual de Vaultwarden" PEDIR_SECRETO_TEXTO="<b>Copia mensual de Vaultwarden → KeePass</b>\n\nContraseña maestra de Vaultwarden.\nEl .kdbx usará esta misma contraseña y Database.keyx.\n\n(Si cancelas, te lo vuelvo a pedir mañana.)" "$PEDIR")" || exit 0
[[ -n "$BW_PASSWORD" ]] || exit 0
export BW_PASSWORD

cerrar() { bw logout >/dev/null 2>&1 || true; }
trap cerrar EXIT

bw logout >/dev/null 2>&1 || true
bw config server "$SERVIDOR" >/dev/null
bw login --apikey >/dev/null 2>&1 || {
    falla "No se pudo iniciar sesión con la clave de API (¿la cambiaste? bórrala con: secret-tool clear servicio vaultwarden_kdbx campo client_secret)"
}
BW_SESSION="$(bw unlock --passwordenv BW_PASSWORD --raw 2>/dev/null)" || falla "Contraseña maestra incorrecta"
export BW_SESSION
bw sync >/dev/null || falla "bw sync falló"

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
