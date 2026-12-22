# vaultwarden_kdbx

Copia mensual de Vaultwarden en formato KeePass, por si cae el servidor.

- `copia_mensual.sh`: un timer de systemd del usuario (`vaultwarden-kdbx.timer`, cada día a las 20:00) comprueba si ya existe la copia del mes. Si no existe, pide la contraseña maestra con `pedir-secreto` (`../pedir_secreto.sh`). Si se cancela, lo vuelve a pedir al día siguiente.
- `vw_a_kdbx.py`: lee la bóveda con `bw` (cliente de Bitwarden, instalado con npm en `~/.local/share/bitwarden-cli`) y escribe un KDBX 4. Incluye carpetas, colecciones de la organización, TOTP (`otp`), URLs extra (`KP2A_URL_n`), campos propios, historial de contraseñas y adjuntos. Las passkeys no se pueden exportar.
- Salida: `/mnt/windows/FTP/keepassxc/vaultwarden/vaultwarden-AAAA-MM.kdbx` (carpeta de Syncthing `keepassxc`). Se conservan 12 copias. Se abre con la contraseña maestra de Vaultwarden y `Database.keyx`.
- La clave de API de la cuenta se guarda en gnome-keyring (`secret-tool lookup servicio vaultwarden_kdbx campo client_id`).
- Hacer una copia ahora: `copia_mensual.sh --forzar`.

Instalación: `python3 -m venv .venv && .venv/bin/pip install pykeepass`; enlazar `systemd/*` en `~/.config/systemd/user/` y ejecutar `systemctl --user enable --now vaultwarden-kdbx.timer`.
