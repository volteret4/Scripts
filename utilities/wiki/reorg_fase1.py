#!/usr/bin/env python3
"""Fase 1 de la reorganización de la wiki (2026-12-20).

Convierte /mnt/windows/FTP/wiki en una sola bóveda de Obsidian con carpetas
numeradas. Mueve carpetas, reescribe rutas en la config de Obsidian y en los
enlaces [[ruta/...]] de las notas, y deja un registro de lo hecho.

Uso:  reorg_fase1.py            # simulación, no toca nada
      reorg_fase1.py --aplicar  # ejecuta
"""
import json
import re
import shutil
import sys
from pathlib import Path

WIKI = Path("/mnt/windows/FTP/wiki")
OBS = WIKI / "Obsidian"
APLICAR = "--aplicar" in sys.argv
LOG = []
CAMBIOS = []

# origen (relativo a wiki/) -> destino (relativo a wiki/). Orden importa.
MOVIMIENTOS = [
    (".obsidian", "99 Archivo/_obsidian_config_2024"),
    ("Obsidian/.obsidian", ".obsidian"),
    # Recomendaciones
    ("Obsidian/Spaces/Proyectos Interesantes/Respuestas a Recomendaciones", "10 Recomendaciones/Respuestas"),
    ("Markor/recomendaciones", "10 Recomendaciones/_Markor"),
    # Proyectos
    ("Obsidian/Projects", "20 Proyectos"),
    ("Obsidian/Spaces/Proyectos Interesantes", "20 Proyectos/Proyectos Interesantes"),
    ("Markor/Proyectos", "20 Proyectos/Markor"),
    # Wiki
    ("Obsidian/Spaces/Wiki", "30 Wiki"),
    ("Obsidian/Spaces/Infinity", "30 Wiki/Infinity"),
    ("Markor/enlaces", "30 Wiki/Enlaces"),
    ("Obsidian/Wiki", "99 Archivo/Wiki_vieja"),
    # Blogs
    ("Obsidian/Spaces/Blogs", "35 Blogs"),
    # Diario y tareas
    ("Obsidian/journals", "40 Diario"),
    ("Obsidian/Important", "50 Tareas"),
    # Recortes
    ("Obsidian/Recortes", "80 Recortes"),
    # Sistema
    ("Obsidian/Plantillas", "90 Sistema/Plantillas"),
    ("Obsidian/Adjuntos", "90 Sistema/Adjuntos"),
    ("Obsidian/Dibujos", "90 Sistema/Dibujos"),
    ("Obsidian/Excalidraw", "90 Sistema/Excalidraw"),
    # Ficheros que mihitas lee con la bóveda como carpeta de trabajo
    ("Obsidian/tags.json", "tags.json"),
    ("Obsidian/categorias.json", "categorias.json"),
    # Archivo
    ("Obsidian/Spaces/Scripts", "99 Archivo/Scripts_espejo"),
    ("Obsidian/Spaces/Spaces.md", "99 Archivo/make.md/Spaces.md"),
    ("Obsidian/Spaces/.space", "99 Archivo/make.md/Spaces.space"),
    ("Obsidian/.space", "99 Archivo/make.md/raiz.space"),
    ("Obsidian/.makemd", "99 Archivo/make.md/.makemd"),
    ("Obsidian/Tags", "99 Archivo/make.md/Tags"),
    ("Obsidian/calendars", "99 Archivo/calendars"),
    ("Obsidian/.logseq", "99 Archivo/logseq"),
    ("Obsidian/tareas.org", "99 Archivo/tareas.org"),
    ("Obsidian/themes.yml", "99 Archivo/themes.yml"),
    ("Obsidian/daily_counter.txt", "99 Archivo/daily_counter.txt"),
    ("Obsidian/daily_counter_notas.txt", "99 Archivo/daily_counter_notas.txt"),
    ("Obsidian/Vault.md", "99 Archivo/Vault.md"),
    ("Markor/todo.txt", "99 Archivo/Markor/todo.txt"),
    ("Markor/.app", "99 Archivo/Markor/app"),
    ("todotxt", "99 Archivo/todotxt"),
    ("tiddlywiki", "99 Archivo/tiddlywiki"),
    ("Home.md", "99 Archivo/Home.md"),
    ("ter.md", "99 Archivo/ter.md"),
    ("Recortes", "99 Archivo/Recortes_vacio"),
    ("Obsidian/.trash", ".trash"),
]

# Lo que queda suelto en Obsidian/ va a la bandeja para revisarlo a mano.
BANDEJA = "00 Inbox/Por revisar"

# Prefijos de ruta dentro de la bóveda vieja (Obsidian/) -> nueva (wiki/).
# Se usan para la config de Obsidian y para los enlaces con ruta.
PREFIJOS = [
    ("Spaces/Proyectos Interesantes/Respuestas a Recomendaciones", "10 Recomendaciones/Respuestas"),
    ("Spaces/Proyectos Interesantes", "20 Proyectos/Proyectos Interesantes"),
    ("Spaces/Wiki", "30 Wiki"),
    ("Spaces/Infinity", "30 Wiki/Infinity"),
    ("Spaces/Blogs", "35 Blogs"),
    ("Spaces/Scripts", "99 Archivo/Scripts_espejo"),
    ("Projects", "20 Proyectos"),
    ("journals", "40 Diario"),
    ("Important", "50 Tareas"),
    ("Recortes", "80 Recortes"),
    ("Plantillas", "90 Sistema/Plantillas"),
    ("Adjuntos", "90 Sistema/Adjuntos"),
    ("Dibujos", "90 Sistema/Dibujos"),
    ("Excalidraw", "90 Sistema/Excalidraw"),
    ("Tags", "99 Archivo/make.md/Tags"),
    ("calendars", "99 Archivo/calendars"),
]


def nueva_ruta(valor: str) -> str | None:
    """Traduce una ruta relativa de la bóveda vieja; None si no cambia."""
    for viejo, nuevo in PREFIJOS:
        if valor == viejo or valor.startswith(viejo + "/"):
            return nuevo + valor[len(viejo):]
    return None


def log(msg):
    LOG.append(msg)
    print(msg)


def mover(src_rel, dst_rel):
    src, dst = WIKI / src_rel, WIKI / dst_rel
    if not src.exists():
        log(f"  (no existe) {src_rel}")
        return
    if dst.exists() and src.is_dir() and dst.is_dir():
        log(f"  fusionar  {src_rel}  ->  {dst_rel}")
        if APLICAR:
            for hijo in list(src.iterdir()):
                mover(str(hijo.relative_to(WIKI)), str((dst / hijo.name).relative_to(WIKI)))
            src.rmdir()
        return
    if dst.exists():
        dst = dst.with_name(dst.stem + " (reorg)" + dst.suffix)
        dst_rel = str(dst.relative_to(WIKI))
    log(f"  mover     {src_rel}  ->  {dst_rel}")
    if APLICAR:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))


def traducir_json(obj):
    """Recorre un JSON y traduce los valores que son rutas de la bóveda vieja."""
    if isinstance(obj, dict):
        return {k: traducir_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [traducir_json(v) for v in obj]
    if isinstance(obj, str):
        n = nueva_ruta(obj)
        if n is not None and n != obj:
            CAMBIOS.append(f"      {obj!r} -> {n!r}")
            return n
        return obj
    return obj


def actualizar_config():
    conf = WIKI / ".obsidian"
    if not APLICAR:
        conf = OBS / ".obsidian"
    for f in sorted(conf.rglob("*.json")):
        if "node_modules" in f.parts or f.name == "manifest.json":
            continue
        CAMBIOS.clear()
        try:
            datos = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        nuevos = traducir_json(datos)
        if f.name == "app.json":
            filtros = [nueva_ruta(x.rstrip("/")) or x.rstrip("/") for x in nuevos.get("userIgnoreFilters", [])]
            for extra in ["99 Archivo", "marcadores", "webs", "Markor"]:
                if extra not in filtros:
                    filtros.append(extra)
            nuevos["userIgnoreFilters"] = [x + "/" for x in filtros]
        if f.name == "community-plugins.json" and "make-md" in nuevos:
            nuevos.remove("make-md")
            log("  desactivar plugin make-md")
        if nuevos != datos:
            log(f"  config    {f.relative_to(conf.parent)}")
            for c in CAMBIOS[:12]:
                log(c)
            if APLICAR:
                f.write_text(json.dumps(nuevos, ensure_ascii=False, indent=2), encoding="utf-8")


ENLACE = re.compile(r"(!?\[\[)([^\]|#\n]+)")


def actualizar_enlaces():
    """Reescribe [[Spaces/Wiki/...]] y similares a la ruta nueva."""
    base = WIKI if APLICAR else OBS
    total = 0
    for f in base.rglob("*.md"):
        if any(p in (".obsidian", ".trash", "99 Archivo") for p in f.relative_to(base).parts):
            continue
        try:
            texto = f.read_text(encoding="utf-8")
        except Exception:
            continue

        def cambia(m):
            n = nueva_ruta(m.group(2))
            return m.group(1) + n if n else m.group(0)

        nuevo = ENLACE.sub(cambia, texto)
        if nuevo != texto:
            n = sum(1 for a, b in zip(ENLACE.findall(texto), ENLACE.findall(nuevo)) if a != b)
            total += n
            log(f"  enlaces   {f.relative_to(base)} ({n})")
            if APLICAR:
                f.write_text(nuevo, encoding="utf-8")
    log(f"  total enlaces reescritos: {total}")


def main():
    log(f"== {'APLICANDO' if APLICAR else 'SIMULACIÓN'} ==")
    if not APLICAR:
        log("-- enlaces (antes de mover)")
        actualizar_enlaces()
        log("-- config")
        actualizar_config()
    log("-- movimientos")
    for s, d in MOVIMIENTOS:
        mover(s, d)
    if APLICAR:
        for carpeta in (OBS / "Spaces", WIKI / "Markor"):
            if carpeta.exists() and not any(carpeta.iterdir()):
                carpeta.rmdir()
    log("-- sueltos en Obsidian/ y Markor/ -> bandeja")
    for carpeta in (OBS, WIKI / "Markor"):
        if carpeta.exists():
            for resto in sorted(carpeta.iterdir()):
                if APLICAR or not any(resto == WIKI / s for s, _ in MOVIMIENTOS) and resto.name != "Spaces":
                    mover(str(resto.relative_to(WIKI)), f"{BANDEJA}/{resto.name}")
    if APLICAR:
        for carpeta in (OBS / "Spaces", OBS, WIKI / "Markor"):
            if carpeta.exists() and not any(carpeta.iterdir()):
                carpeta.rmdir()
                log(f"  borrar carpeta vacía {carpeta.relative_to(WIKI)}")
        log("-- config")
        actualizar_config()
        log("-- enlaces")
        actualizar_enlaces()
        quick = WIKI / "00 Inbox/Quicknote.md"
        if not quick.exists():
            quick.write_text("---\ntipo: bandeja\n---\n# Quicknote\n\n", encoding="utf-8")
            log("  crear     00 Inbox/Quicknote.md")
        reg = WIKI / "99 Archivo/_reorg_fase1_20261220.log"
        reg.write_text("\n".join(LOG) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
