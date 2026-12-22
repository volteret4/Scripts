#!/usr/bin/env bash
# Diálogo yad grande y centrado (mismo estilo que los avisos de Claude) que
# pide una contraseña y la escribe por stdout. Sale con 1 si se cancela.
#
# Dos usos:
#   - SUDO_ASKPASS: `sudo -A <cmd>`. sudo pasa el prompt como $1; el diálogo
#     enseña además el comando que se va a ejecutar, para aprobarlo a sabiendas.
#   - Desde otros scripts: PEDIR_SECRETO_TITULO / PEDIR_SECRETO_TEXTO.
set -uo pipefail

titulo="${PEDIR_SECRETO_TITULO:-Contraseña}"
texto="${PEDIR_SECRETO_TEXTO:-}"

esc() { sed -e 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g' <<<"$1"; }

# ¿Nos llama sudo? Entonces el padre es el proceso sudo y su cmdline es lo
# que se va a ejecutar.
padre="$(tr '\0' ' ' </proc/"$PPID"/cmdline 2>/dev/null)"
if [[ "$padre" == sudo* ]]; then
    titulo="sudo"
    cmd="${padre#sudo }"
    cmd="${cmd#-A }"
    texto="<b>Se va a ejecutar como root:</b>\n\n<tt>$(esc "$cmd")</tt>\n\n$(esc "${1:-Contraseña de sudo:}")"
elif [[ -z "$texto" ]]; then
    texto="$(esc "${1:-Contraseña:}")"
fi

# Monitor principal (o el primero) para centrar el diálogo.
geo="$(xrandr --listmonitors 2>/dev/null | awk 'NR>1 && /\*/ {print $3; exit}')"
[[ -z "$geo" ]] && geo="$(xrandr --listmonitors 2>/dev/null | awk 'NR==2 {print $3}')"
w=620; h=300; pos=(--center)
if [[ "$geo" =~ ^([0-9]+)/[0-9]+x([0-9]+)/[0-9]+\+([0-9]+)\+([0-9]+)$ ]]; then
    x=$(( BASH_REMATCH[3] + (BASH_REMATCH[1] - w) / 2 ))
    y=$(( BASH_REMATCH[4] + (BASH_REMATCH[2] - h) / 2 ))
    pos=(--geometry="${w}x${h}+${x}+${y}")
fi

yad --title="$titulo" --class="PedirSecreto" --name="PedirSecreto" \
    --text="$texto" --text-align=center \
    --entry --hide-text \
    "${pos[@]}" --fixed --on-top --skip-taskbar --borders=20 \
    --timeout=180 --timeout-indicator=bottom \
    --button="Cancelar:1" --button="Aceptar:0" 2>/dev/null
