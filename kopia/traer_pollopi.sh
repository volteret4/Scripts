#!/usr/bin/env bash
# Trae /srv de pollopi (servicios movidos de pepecono a la Raspberry) a ~/contenedores/pollopi/srv.tar, que entra en
# el snapshot de ~/contenedores. Lo llama snapshot_pepecono.sh antes de kopia. El tar lo hace volcar-srv en la Pi
# (copias coherentes de las sqlite, dueños numéricos). Restaurar en la Pi:
#   ssh dietpi@192.168.1.27 'sudo tar -C / --numeric-owner -xpf -' < ~/contenedores/pollopi/srv.tar
set -euo pipefail
PI=dietpi@192.168.1.27
dest="$HOME/contenedores/pollopi"
install -d -m 0700 "$dest"
tmp="$dest/srv.tar.parcial"
trap 'rm -f "$tmp"' EXIT
ssh -o BatchMode=yes -o ConnectTimeout=15 "$PI" sudo /usr/local/bin/volcar-srv > "$tmp"
tar -tf "$tmp" >/dev/null || { echo "traer_pollopi: el tar de pollopi está roto"; exit 1; }
n=$(tar -tf "$tmp" | wc -l)
(( n > 5 )) || { echo "traer_pollopi: tar sospechosamente vacío ($n entradas)"; exit 1; }
chmod 600 "$tmp"; mv "$tmp" "$dest/srv.tar"
echo "traer_pollopi: $(du -h "$dest/srv.tar" | cut -f1), $n entradas"
