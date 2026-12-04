#!/bin/bash
# Clasifica los .torrent que llegan a ~/Descargas según el tracker.
# Syncthing hace el resto:
#   ~/Descargas       ("Torrents musica") -> pepecono /mnt/NFS/lidarr/torrents_backup/watch_torrents (qbittorrent_musica)
#   ~/.torrents_pelis ("Torrents pelis")  -> pepecono /mnt/NFS/Pelis/watch_folder (qbittorrent_pelis)

WATCH_DIR="/home/huan/Descargas"
PELIS_DIR="/home/huan/.torrents_pelis"
LOG_FILE="/home/huan/Scripts/.content/logs/mover_torrents.log"

log() { echo "$(date): $*" >> "$LOG_FILE"; }

process_torrent() {
    local torrent_file="$1"
    [[ -f "$torrent_file" ]] || return

    local tracker
    tracker=$(strings "$torrent_file" | grep -o 'http[s]*://[^"]*' | grep 'announce')

    if [[ "$tracker" =~ "olimpo" ]]; then
        # Antes de que Syncthing lo mande a qbittorrent_musica (espera 10 s)
        mv -n "$torrent_file" "$PELIS_DIR/" && chown huan:huan "$PELIS_DIR/$(basename "$torrent_file")"
        notify-send "Torrent HD-Olimpo" -t 5000 "$torrent_file"
        log "Movido $torrent_file a $PELIS_DIR"
    elif [[ "$tracker" =~ "opsfet" || "$tracker" =~ "rutracker" ]]; then
        notify-send "Torrent música" -t 5000 "$torrent_file"
        log "Música: $torrent_file se queda en $WATCH_DIR"
    else
        notify-send "Torrent sin tracker conocido" -u critical -t 5000 "$torrent_file"
        log "Tracker desconocido: $torrent_file"
    fi
}

inotifywait -m "$WATCH_DIR" -e create -e moved_to --format '%w%f' | while read -r new_file
do
    if [[ "$new_file" == *.torrent ]]; then
        sleep 2
        process_torrent "$new_file"
    fi
done
