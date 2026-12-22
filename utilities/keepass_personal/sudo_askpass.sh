#!/usr/bin/env bash
# SUDO_ASKPASS: saca la contraseña de sudo de KeePassXC (base abierta y desbloqueada)
# con git-credential-keepassxc, buscando la entrada cuya URL sea sudo://<hostname>.
# KeePassXC pide permiso en cada acceso salvo que marques "Recordar".
# Si no hay respuesta (bloqueada, cerrada, sin entrada), pregunta en el terminal como siempre.
url="sudo://$(hostnamectl hostname 2>/dev/null || cat /etc/hostname)"

# Por SSH, no: el aviso de acceso de KeePassXC sale en la pantalla de este PC, no en la tuya.
if [ -z "${SSH_CONNECTION:-}" ] && command -v git-credential-keepassxc >/dev/null; then
    pw="$(printf 'url=%s\n' "$url" | timeout 60 git-credential-keepassxc get 2>/dev/null | sed -n 's/^password=//p' | head -n1)"
    if [ -n "$pw" ]; then
        printf '%s\n' "$pw"
        exit 0
    fi
fi

[ -r /dev/tty ] || exit 1
printf '%s' "${1:-[sudo] contraseña de $USER: }" >/dev/tty
IFS= read -rs pw </dev/tty
printf '\n' >/dev/tty
printf '%s\n' "$pw"
