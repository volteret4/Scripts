#!/usr/bin/env bash
# Comprueba la fuerza de una contraseña en local (zxcvbn, sin red). La pide con
# pedir-secreto y enseña el resultado en un diálogo: no sale por la terminal.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
pw="$(PEDIR_SECRETO_TITULO="Fuerza de contraseña" PEDIR_SECRETO_TEXTO="<b>Comprobar fuerza</b> (en local, sin red)\n\nEscribe la contraseña o frase:" "$HOME/.local/bin/pedir-secreto")" || exit 0
res="$(PW="$pw" "$DIR/.venv/bin/python" -I "$DIR/fuerza.py")"
unset pw
yad --title="Fuerza de contraseña" --text="$res" --text-align=center --center --on-top --borders=20 --width=520 --button="Cerrar:0" 2>/dev/null || true
