#!/usr/bin/env bash
# Cola de descargas con yt-dlp, pensada para un comando automático de CopyQ.
#   ytcola.sh [URL]    añade la URL (o el portapapeles) a la cola y arranca el worker si no hay uno
#   ytcola.sh --worker uso interno: descarga la cola hasta vaciarla
# Ficheros en $YTCOLA_DIR: .queue (pendientes), .queue.failed (fallidas),
# .queue.log (salida de yt-dlp) y .queue.events (qué hace el worker y por qué termina).

yo="$(realpath "$0")"   # antes del cd: $0 puede ser relativo
dir="${YTCOLA_DIR:-/home/huan/Documentos/p/tt}"
cd "$dir" || exit 1

log() { printf '%s [%s] %s\n' "$(date '+%F %T')" "$$" "$*" >> .queue.events; }

if [ "$1" != "--worker" ]; then
    url="${1:-$(copyq clipboard 2>/dev/null)}"
    url="$(printf '%s' "$url" | head -n1 | tr -d '[:space:]')"
    if [ -n "$url" ] && [[ ! "$url" =~ ^https?:// ]]; then
        log "ignorado: no es una URL http(s)"   # sin el texto: podría ser una contraseña copiada
        timeout 5 notify-send "ytcola" "Lo copiado no es una URL" </dev/null >/dev/null 2>&1
    elif [ -n "$url" ]; then
        (
            flock 8
            if grep -qxF "$url" .queue 2>/dev/null; then
                log "ya en cola: $url"
            else
                printf '%s\n' "$url" >> .queue
                log "añadida: $url"
            fi
        ) 8>>.queue.lock
    fi
    # Worker totalmente desenganchado de CopyQ: sesión nueva, sin su stdin/stdout ni otros fds heredados
    setsid -f "$yo" --worker </dev/null >/dev/null 2>&1 9>&- 8>&-
    exit 0
fi

# --- worker ---
for fd in /proc/$$/fd/*; do
    n="${fd##*/}"
    # 255 es el fd con el que bash lee este script: no tocarlo
    [ "$n" -gt 2 ] 2>/dev/null && [ "$n" -lt 255 ] && eval "exec $n>&-" 2>/dev/null
done
exec 9>.worker.lock
flock -n 9 || exit 0

trap 'log "worker terminado por SIGHUP"; exit 129' HUP
trap 'log "worker terminado por SIGINT"; exit 130' INT
trap 'log "worker terminado por SIGTERM"; exit 143' TERM
trap 'log "worker terminado por SIGPIPE"; exit 141' PIPE
trap 'log "worker sale (código $?)"' EXIT
log "worker arranca"

pop() {
    {
        flock 8
        local u
        u="$(head -n1 .queue 2>/dev/null)"
        [ -n "$u" ] && sed -i 1d .queue
        printf '%s' "$u"
    } 8>>.queue.lock
}

while :; do
    u="$(pop)"
    [ -z "$u" ] && break
    log "descargando: $u"
    # Algunos fallos son pasajeros (la web pide a veces un reto que yt-dlp no resuelve): reintentar
    for intento in 1 2 3; do
        yt-dlp -f b "$u" </dev/null >>.queue.log 2>&1
        rc=$?
        [ "$rc" -eq 0 ] && break
        log "intento $intento fallido (yt-dlp $rc): $u"
        [ "$intento" -lt 3 ] && sleep "${YTCOLA_ESPERA:-15}"
    done
    if [ "$rc" -eq 0 ]; then
        log "ok: $u"
        timeout 5 notify-send "Descargado" "$u" </dev/null >/dev/null 2>&1
    else
        log "fallo (yt-dlp $rc): $u"
        printf '%s\n' "$u" >> .queue.failed
        timeout 5 notify-send "Fallo (guardado)" "$u" </dev/null >/dev/null 2>&1
    fi
done
log "cola vacía"
