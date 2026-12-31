#!/usr/bin/env bash
#
# Script Name: mixxx-sync.sh
# Description: Abre Mixxx con los cajones sincronizados con los .m3u de la carpeta Mix.
#              Sincroniza antes de abrir y otra vez al cerrar (para meter en sus cajones
#              las canciones nuevas que Mixxx ha añadido en el escaneo de inicio).
# Author: volteret4
# Repository: https://github.com/volteret4/
# License:
# Notes:
#   Dependencies: - mixxx
#                 - sync_crates.py y sync_ratings.py (mismo directorio)

sync_crates="$(dirname "$(readlink -f "$0")")/sync_crates.py"
sync_ratings="$(dirname "$(readlink -f "$0")")/sync_ratings.py"
sync_playlists="$HOME/gits/pollo/hass/modo-dj/sync_playlists.py"  # playlists iguales en todos los equipos

python3 "$sync_crates" --quiet --notify
python3 "$sync_playlists" --cron
python3 "$sync_ratings" --quiet --notify
# Tipo de sesión (con todo o solo las bailables): lo dice la web Bailables, o MIXXX_MODO=podcast|awakenings|dj
python3 "$HOME/gits/pollo/hass/modo-dj/coleccion.py" --modo "${MIXXX_MODO:-auto}" -- \
    sh -c 'pasuspender -- mixxx "$@" || mixxx "$@"' mixxx "$@"
python3 "$sync_crates" --quiet
python3 "$sync_playlists" --cron
python3 "$sync_ratings" --quiet --notify
