#!/usr/bin/env bash
#
# Script Name: dashboard_agent.sh
# Description: Punto de entrada unico invocado via "command=" forzado en
#              authorized_keys por el dashboard de backups en pepecono.
#              Decide que hacer segun $SSH_ORIGINAL_COMMAND (lo que el
#              cliente SSH pidio), nunca ejecuta comandos arbitrarios.
#
set -uo pipefail

STATUS_DIR="$HOME/.cache/kopia-status"

case "${SSH_ORIGINAL_COMMAND:-}" in
    snapshot)
        exec "$HOME/Scripts/kopia/kopia-notify.sh" "Snapshot arcolinux" -- "$HOME/Scripts/kopia/snapshot_arcolinux.sh"
        ;;
    wake-proxmox|despertar)   # wake-proxmox: nombre viejo que aún puede mandar el dashboard
        exec "$HOME/Scripts/kopia/kopia-notify.sh" "Despertar máquina de juegos manual" -- "$HOME/Scripts/kopia/despertar_juegos.sh"
        ;;
    status)
        mkdir -p "$STATUS_DIR"
        for f in "$STATUS_DIR"/*.json; do
            [ -e "$f" ] || continue
            cat "$f"
            echo
        done
        ;;
    estado)   # carga, uptime y espacio en JSON para la web de discos de pepecono (solo lectura)
        exec /usr/bin/python3 "$HOME/Scripts/kopia/estado_maquina.py"
        ;;
    discos)   # reparto del espacio por categoría en JSON, para la misma web (solo lectura, tarda minutos)
        exec nice -n 15 ionice -c3 /usr/bin/python3 "$HOME/Scripts/kopia/recolectar_discos.py" </dev/null
        ;;
    "sec-pollo avisos")   # avisos de seguridad en JSON para la web de pepecono (sudoers.d/sec-pollo)
        exec sudo -n /usr/local/bin/sec-pollo avisos
        ;;
    "sec-pollo aceptar-id "*|"sec-pollo reactivar "*)   # solo un ID exacto de 16 hexadecimales
        [[ "$SSH_ORIGINAL_COMMAND" =~ ^sec-pollo\ (aceptar-id|reactivar)\ ([0-9a-f]{16})$ ]] || { echo "Comando no permitido" >&2; exit 1; }
        exec sudo -n /usr/local/bin/sec-pollo "${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}"
        ;;
    log)
        mkdir -p "$STATUS_DIR"
        cat "$STATUS_DIR/Snapshot_arcolinux.log" 2>/dev/null
        ;;
    kopia-snapshots)
        # kopia aplica ACL por usuario: pepe no puede listar snapshots de huan
        # via el repo compartido, asi que el propio huan se los da aqui.
        SOURCES=(
            "$HOME/.local/share/chezmoi"
            "$HOME/Scripts"
            "$HOME/.cache/kopia-untracked-staging/pollo"
            "/etc/fstab"
            "/etc/ssh/sshd_config"
        )
        for src in "${SOURCES[@]}"; do
            echo "### $src"
            kopia snapshot list "$src" --json 2>/dev/null
            echo
        done
        ;;
    *)
        echo "Comando no permitido" >&2
        exit 1
        ;;
esac
