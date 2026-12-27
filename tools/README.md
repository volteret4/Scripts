# tools

Herramientas que usan varios proyectos. **Ningún proyecto debe ejecutar, importar ni montar nada de `~/Scripts`**:

- Si una pieza la usa un solo proyecto, vive en ese proyecto.
- Si la usan varios, el original está aquí (o en `utilities/`, si es parte de un menú) y cada proyecto lleva su copia, apuntada en `copias.conf`.

Se edita siempre el original y luego se reparte:

- `sincronizar`: dice qué copias difieren o faltan
- `sincronizar --aplicar`: las actualiza (el commit de cada proyecto es aparte)
- `sincronizar --buscar`: copias en `~/gits/pollo` que aún no están en `copias.conf`

`utilities/notificaciones/tg_run` es un enlace a `tools/tg_run`, para los cron que usan esa ruta.
