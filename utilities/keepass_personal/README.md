# keepass_personal

`Personal.kdbx`: una base de KeePass que solo está en arcolinux, con las claves de sudo, SSH y GPG. Sirve para probar a usar Vaultwarden para todo lo web y dejar en KeePassXC solo lo personal de este PC.

- `crear_personal.py` lee `/mnt/windows/FTP/keepassxc/Database.kdbx` (contraseña + `Database.keyx`) y propone las entradas que parecen de sudo, SSH o GPG: las que tienen `KeeAgent.settings`, adjuntos como `id_*`, `*.pem` o `*.asc`, o esas palabras en el título, el usuario o el grupo. Puedes quitar entradas por número y añadir otras buscando con `b texto`.
- Copia grupos, campos, campos propios (también los protegidos), TOTP, etiquetas, caducidad y adjuntos. `KeeAgent.settings` se copia para que el agente SSH de KeePassXC cargue las claves de la base nueva. No copia el historial de las entradas.
- **Database.kdbx no se modifica.** Las entradas se quedan también allí hasta que decidas borrarlas.
- Salida: `~/.local/share/keepassxc/Personal.kdbx` con una contraseña nueva + `Personal.keyx`, que es una copia local de `Database.keyx` para no depender de que `/mnt/windows` esté montado. Usa KDBX 4 con Argon2.

```bash
~/Scripts/utilities/vaultwarden_kdbx/.venv/bin/python ~/Scripts/utilities/keepass_personal/crear_personal.py
```

Para que KeePassXC abra Personal.kdbx al arrancar, ábrela (Ctrl+O, con la contraseña y `Personal.keyx`) y cierra la pestaña de Database.kdbx. KeePassXC vuelve a abrir las bases que estaban abiertas al salir, así que no hay que cambiar nada del autostart, que viene de chezmoi y es el mismo en todas las máquinas.

No va por Syncthing. Las copias de seguridad de `~/.local/share/keepassxc` están en `kopia/snapshot_arcolinux.sh`, si la carpeta existe, y en la ISO privada (`arco_pollo/archiso/privado.txt`).
