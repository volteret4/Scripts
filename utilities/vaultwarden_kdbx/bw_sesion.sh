# Se carga con `source`. abrir_bw "<texto del diálogo>" deja exportados
# BW_SESSION y BW_PASSWORD (bóveda desbloqueada y sincronizada) y cierra la
# sesión de bw al salir. Devuelve 2 si el usuario cancela el diálogo.
# Necesita definida la función falla "<mensaje>".
#
# La clave de API (web de Vaultwarden → Configuración → Seguridad → Claves →
# Ver clave API) se pide la primera vez y se guarda en gnome-keyring.

SERVIDOR="https://vaultwarden.pollete.duckdns.org"
PEDIR="$HOME/.local/bin/pedir-secreto"
export PATH="$HOME/.local/bin:$PATH"
# bw con su propio directorio, para no mezclarlo con otros usos del cliente.
export BITWARDENCLI_APPDATA_DIR="$HOME/.local/share/vaultwarden_kdbx/bw"

_secreto() { secret-tool lookup servicio vaultwarden_kdbx campo "$1" 2>/dev/null || true; }
_guardar() { secret-tool store --label="vaultwarden_kdbx $1" servicio vaultwarden_kdbx campo "$1"; }
_cerrar_bw() { bw logout >/dev/null 2>&1 || true; }

abrir_bw() {
    BW_CLIENTID="$(_secreto client_id)"
    BW_CLIENTSECRET="$(_secreto client_secret)"
    if [[ -z "$BW_CLIENTID" || -z "$BW_CLIENTSECRET" ]]; then
        BW_CLIENTID="$(PEDIR_SECRETO_TITULO="Vaultwarden: primera vez" PEDIR_SECRETO_TEXTO="Clave de API de tu cuenta\n(Configuración → Seguridad → Claves → Ver clave API)\n\n<b>client_id</b> (user.xxxx):" "$PEDIR")" || return 2
        BW_CLIENTSECRET="$(PEDIR_SECRETO_TITULO="Vaultwarden: primera vez" PEDIR_SECRETO_TEXTO="<b>client_secret</b> de la misma clave de API:" "$PEDIR")" || return 2
        printf '%s' "$BW_CLIENTID" | _guardar client_id
        printf '%s' "$BW_CLIENTSECRET" | _guardar client_secret
    fi
    export BW_CLIENTID BW_CLIENTSECRET

    BW_PASSWORD="$(PEDIR_SECRETO_TITULO="Vaultwarden" PEDIR_SECRETO_TEXTO="$1" "$PEDIR")" || return 2
    [[ -n "$BW_PASSWORD" ]] || return 2
    export BW_PASSWORD

    trap _cerrar_bw EXIT
    _cerrar_bw
    bw config server "$SERVIDOR" >/dev/null
    bw login --apikey >/dev/null 2>&1 \
        || falla "No se pudo iniciar sesión con la clave de API (si la cambiaste, bórrala con: secret-tool clear servicio vaultwarden_kdbx campo client_secret)"
    BW_SESSION="$(bw unlock --passwordenv BW_PASSWORD --raw 2>/dev/null)" || falla "Contraseña maestra incorrecta"
    export BW_SESSION
    bw sync >/dev/null || falla "bw sync falló"
}
