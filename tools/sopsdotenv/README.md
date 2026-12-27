# sopsdotenv: .env cifrados con sops + age

Clave age de pepecono: `~/.config/sops/age/keys.txt` (idéntica a `~/.config/age/keys.txt`),
pública `age1zc2wj5mwjlf206jc8jcrs2fyenqxhc22uvmfgs9qupy9p3k5y97svlgnye`.
Reglas por defecto en `~/.config/sops/sops.yaml`; un `.sops.yaml` en el proyecto manda sobre ellas.
**Copia de la clave:** `~/Scripts/kopia/snapshot_pepecono.sh` respalda `~/.config/age`,
`~/.config/sops` y `~/.config/chezmoi/key.txt` (desde el 2026-12-09).

## Herramientas

- `env-cifrar estado [RAÍZ...]`: inventario de `.env` en claro y si su versión cifrada está al día.
- `env-cifrar cifrar FICHERO...`: crea/actualiza `.encrypted.env` (o `foo.encrypted.env`,
  `.encrypted.X.env` para `.env.X`) y comprueba que descifra igual. No borra el original.
- `env-cifrar refrescar RAÍZ...`: recifra los que cambiaron después de cifrarse (no toca cifrados versionados).
  `stage_untracked_pollo.sh` lo llama cada noche para ~/gits/pollo, donde kopia solo copia el cifrado.
- `probar-restauracion`: recupera de kopia la clave age y todos los cifrados y comprueba que descifran; también mira que
  los `.env` que siguen en claro estén copiados tal cual (~1 min).
  Lo cifrado después de la última copia (02:45) sale como «NO EN KOPIA».
- `sops-compose [-C DIR] <args de docker compose>`: descifra los `.encrypted*.env` cuyo `.env`
  no exista solo mientras dura `docker compose …` y los borra al salir.
- `sopsdotenv.py` (instalado en `~/Scripts/python_venv`): `from sopsdotenv import load_sops_env`
  en lugar de `load_dotenv()`.
  Para migrar sin tocar más: `cargar_env(ruta_del_.env)` (como `load_dotenv(ruta)`) y
  `leer_env(ruta)` (devuelve un dict) usan el `.env` si sigue en claro y, si no, su cifrado
  (`cifrado_de()`: mismo criterio de nombres que `env-cifrar`). Ojo: `load_dotenv()` sin ruta
  sube directorios y acabaría cargando `~/Scripts/.env`; pon siempre la ruta.

- Repos (también corren en Docker o en el arcolinux): sustituto directo de python-dotenv, con la misma búsqueda y análisis:
  `try: from sopsdotenv import load_dotenv` / `except ImportError: from dotenv import load_dotenv`. También hay `dotenv_values`.

## Cómo leer el cifrado

- bash: `set -a; eval "$(sops -d "$DIR/.encrypted.env")"; set +a`
  (ver `utilities/ping_antonio/ping_monitor.sh`: usa el claro si existe y si no el cifrado)
  (o `sops exec-env .encrypted.env 'comando'`).
- Python: `load_sops_env()` (busca `.encrypted.env` subiendo desde el cwd).
- compose: `sops-compose up -d` en vez de `docker compose up -d`.

- Unidades de systemd con `EnvironmentFile`: descifrar en RAM con `ExecStartPre=… sops -d … > %t/x.env`,
  `EnvironmentFile=-%t/x.env` y borrarlo en `ExecStartPost` (ver `mb_proxy/systemd/mb-proxy.service`).

`sops-compose` y `env-cifrar` están enlazados en `~/.local/bin`. Para cambiar un valor: `sops .encrypted.env`
(y `sops-compose up -d` si es de un contenedor).

## Migrados (2026-12-22): su `.env` ya no existe en claro

~/contenedores: atuin, audiomuse, comidas, grafana_aws, koel, matrix, musica/slskd, seguridad/zabbix,
vaultwarden, yt-continue (`kodi.env`), herramientas (raíz), herramientas/dufs. Con `docker compose` a secas dan error en vez de
arrancar con la clave vacía. No sirve para tumtumpa: sus `.env` están montados en los contenedores y el panel ⚙
los reescribe.

## Ojo

- sops descarta las líneas en blanco del `.env` (no cambia ninguna variable).
- sops no acepta líneas sin `CLAVE=` (p. ej. listas de proxies): esos ficheros no son dotenv.
- En contenedores, los valores siguen visibles en `docker inspect`: cifrar protege disco y copias.
