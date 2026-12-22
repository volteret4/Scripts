#!/usr/bin/env bash
#
# Script Name: snapshot_arcolinux.sh
# Description: Crea snapshots Kopia de dotfiles (chezmoi), Scripts, datos no
#              trackeados de ~/gits/pollo y config de sistema seleccionada.
#
set -uo pipefail

"$HOME/Scripts/kopia/despertar_juegos.sh"
[ $? -eq 0 ] || { echo "Aborto: la máquina de juegos no responde, no se puede snapshotear"; exit 1; }

# Los juegos van primero: si se está jugando, la copia espera a que se cierre el juego (vigia.py de
# proxmox_migration; además congela el servidor kopia). Si no contesta, se sigue sin esperar.
while ssh -o BatchMode=yes -o ConnectTimeout=10 pepecono "ssh -o BatchMode=yes -o ConnectTimeout=10 juegos /usr/local/bin/vigia.py --jugando" >/dev/null 2>&1; do
    sleep 120
done

# La máquina responde por SSH antes de que Docker levante el contenedor de kopia: se espera al servidor.
KOPIA_REPO_HOST="192.168.1.222"
KOPIA_REPO_PORT=51515
REPO_MAX_TRIES=30
REPO_SLEEP=10
repo_ready=0
for i in $(seq 1 "$REPO_MAX_TRIES"); do
    if nc -z -w3 "$KOPIA_REPO_HOST" "$KOPIA_REPO_PORT" 2>/dev/null; then
        repo_ready=1
        break
    fi
    sleep "$REPO_SLEEP"
done
[ "$repo_ready" -eq 1 ] || { echo "Aborto: servidor kopia ($KOPIA_REPO_HOST:$KOPIA_REPO_PORT) no responde tras $((REPO_MAX_TRIES * REPO_SLEEP))s"; exit 1; }

"$HOME/Scripts/kopia/stage_untracked_pollo.sh"

SOURCES=(
    "$HOME/.local/share/chezmoi"
    "$HOME/Scripts"
    "$HOME/.cache/kopia-untracked-staging/pollo"
    "/etc/fstab"
    "/etc/ssh/sshd_config"
)
# Personal.kdbx (sudo/SSH/GPG) solo vive en este PC: ver utilities/keepass_personal
[ -d "$HOME/.local/share/keepassxc" ] && SOURCES+=("$HOME/.local/share/keepassxc")

STATUS=0
for src in "${SOURCES[@]}"; do
    kopia snapshot create --no-send-snapshot-report "$src" || STATUS=1
done

# Pide a la máquina de juegos una comprobación de apagado en 15 min (apagar-si-libre: solo si nadie la usa).
# A través de pepecono, que es quien tiene su clave. Siempre, no solo si la despertamos nosotros (WOL de las 02:00).
ssh -o BatchMode=yes -o ConnectTimeout=10 pepecono "ssh -o BatchMode=yes -o ConnectTimeout=10 juegos sudo -n programar-apagado" 2>&1 \
    || echo "Aviso: no se pudo programar el apagado de la máquina de juegos"

exit "$STATUS"
