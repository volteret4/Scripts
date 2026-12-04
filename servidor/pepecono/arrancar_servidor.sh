#!/usr/bin/env bash
#
# Script Name: arrancar_servidor.sh (pepecono)
# Description: Enciende o apaga la máquina de juegos y servicios (192.168.1.222, un solo Linux; ya no hay
#              Proxmox ni Windows ni reinicios entre ellos) desde pepecono (24/7).
#              Lo llaman el atajo de awesomewm (por SSH), la web del móvil y Kodi (servidor_web.py) y android_mando.
#              Cada paso sale por stdout y el resultado final se avisa por Telegram.
# Uso:         arrancar_servidor.sh estado              -> encendido | apagado
#              arrancar_servidor.sh encender|apagar [--forzar]
#              proxmox y windows valen como encender (clientes viejos).
#              apagar sin --forzar pregunta siempre (sale con código 3 e imprime CONFIRMAR: ..., con el motivo si
#              está en uso: jugando, Kodi, una copia de kopia, Tdarr...).
#
set -uo pipefail

HOST="192.168.1.222"
SSH_HOST="juegos"                                   # ~/.ssh/config: User chino, IdentityFile ~/.ssh/pepe
PORT=22
DESPERTAR="$HOME/Scripts/kopia/despertar_juegos.sh"
ENV_FILE="$HOME/Scripts/kopia/.encrypted.env"
BOOT_TRIES=60
SLEEP_BETWEEN=5
PEDIDO_FILE="$HOME/.cache/servidor_pedido"         # encendido a petición de alguien (no por las copias): Kodi cambia la TV
LOCK_FILE="${XDG_RUNTIME_DIR:-/tmp}/arrancar_servidor.lock"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=8)
EXIT_NEEDS_CONFIRM=3

telegram() {
    [[ -n "${TELEGRAM_BOT_TOKEN:-}" ]] || return 0
    curl -s -m 10 -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
        -d chat_id="${TELEGRAM_CHAT_ID}" --data-urlencode "text=$1" >/dev/null
}

info() { echo "$1"; }

done_ok() {
    echo "$1"
    telegram "🖥️ $1"
    exit 0
}

die() {
    echo "ERROR: $1"
    telegram "🚨 Servidor: $1"
    exit 1
}

needs_confirm() {
    echo "CONFIRMAR: $1"
    exit "$EXIT_NEEDS_CONFIRM"
}

estado() {
    if nc -z -w3 "$HOST" "$PORT" 2>/dev/null; then echo "encendido"; else echo "apagado"; fi
}

start_encender() {
    mkdir -p "${PEDIDO_FILE%/*}"
    touch "$PEDIDO_FILE"
    [[ "$(estado)" == "encendido" ]] && done_ok "La máquina de juegos ya está encendida"
    info "Enviando WOL..."
    "$DESPERTAR" >/dev/null || die "No arranca con WOL (no responde por SSH en 10 min)"
    done_ok "Máquina de juegos encendida"
}

start_apagar() {
    local uso status i
    [[ "$(estado)" == "apagado" ]] && done_ok "La máquina de juegos ya está apagada"
    if ! $FORCE; then
        uso=$(ssh "${SSH_OPTS[@]}" "$SSH_HOST" sudo -n /usr/local/sbin/apagar-si-libre --comprobar 2>/dev/null)
        case "$uso" in
            "EN USO: "*) needs_confirm "En uso (${uso#EN USO: }): ¿apagarla igualmente?" ;;
            *) needs_confirm "¿Apagar la máquina de juegos?" ;;
        esac
    fi
    info "Apagando..."
    rm -f "$PEDIDO_FILE"
    ssh "${SSH_OPTS[@]}" "$SSH_HOST" sudo -n systemctl poweroff 2>/dev/null
    status=$?
    # 255 es normal si el apagado corta la conexión
    ((status == 0 || status == 255)) || die "No se ha podido apagar (código $status; ¿sudoers de chino?)"
    for ((i = 1; i <= BOOT_TRIES; i++)); do
        [[ "$(estado)" == "apagado" ]] && done_ok "Máquina de juegos apagada"
        sleep "$SLEEP_BETWEEN"
    done
    die "Sigue respondiendo tras pedir el apagado"
}

target="${1:-}"
FORCE=false
[[ "${2:-}" == "--forzar" ]] && FORCE=true

case "$target" in
    estado) estado; exit 0 ;;
    encender|apagar) ;;
    proxmox|windows) target=encender ;;
    *) echo "Uso: $0 estado | encender|apagar [--forzar]"; exit 2 ;;
esac

# Sin token, funciona igual pero no avisa por Telegram
eval "$(sops --decrypt "$ENV_FILE" 2>/dev/null)" || true

# Evita dos a la vez (doble pulsación, o el PC y el móvil a la vez)
exec 9>"$LOCK_FILE"
flock -n 9 || { echo "ERROR: Ya hay un encendido o apagado en curso"; exit 1; }

"start_$target"
