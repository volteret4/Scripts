#!/usr/bin/env bash
#
# Script Name: despertar_juegos.sh (arcolinux)
# Description: Pide a pepecono que encienda la máquina de juegos (192.168.1.222, un solo Linux, con el servidor kopia).
#              Lo hace solo él (WOL y esperar SSH). Devuelve sus mismos códigos: 0 responde | 1 fallo
#
set -uo pipefail

nc -z -w3 192.168.1.222 22 2>/dev/null && { echo "ALREADY_UP"; exit 0; }
ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=30 pepecono Scripts/kopia/despertar_juegos.sh
rc=$?
[ "$rc" -eq 255 ] && { echo "FAILED: pepecono no responde"; exit 1; }
exit "$rc"
