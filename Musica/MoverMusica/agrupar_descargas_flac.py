#!/usr/bin/env python3
"""Agrupa los FLAC sueltos de ~/Descargas en carpetas "ARTISTA - ALBUM".

Por defecto mueve los ficheros a /mnt/NFS/moode/temp/descargas_manuales
(montado por NFS desde pepecono), para revisarlos allí antes de pasarlos
a moode.

  agrupar_descargas_flac.py            # mueve
  agrupar_descargas_flac.py -n         # solo enseña lo que haría
  agrupar_descargas_flac.py --copiar   # copia y deja los originales

Artista: ALBUMARTIST, si no ARTIST, si no lo que haya antes de " - " en el
nombre del fichero. Álbum: ALBUM; si falta, el único álbum que tengan los
demás FLAC del mismo artista en la misma carpeta; si no, "Sueltos".
"""

import argparse
import filecmp
import os
import re
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

from mutagen.flac import FLAC, FLACNoHeaderError

ORIGEN = Path.home() / "Descargas"
DESTINO = Path("/mnt/NFS/moode/temp/descargas_manuales")
PORTADAS = ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "front.jpg", "front.png")
SIN_ALBUM = "Sueltos"


def limpiar(nombre: str) -> str:
    """Nombre válido para carpeta (también en Samba/Windows)."""
    nombre = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", nombre)
    nombre = re.sub(r"\s+", " ", nombre).strip(" .")
    return nombre[:120] or "_"


def etiqueta(tags, clave):
    valores = tags.get(clave) if tags else None
    return valores[0].strip() if valores and valores[0].strip() else ""


def leer(ruta: Path):
    try:
        tags = FLAC(ruta).tags
    except (FLACNoHeaderError, Exception) as e:  # fichero a medias o corrupto
        print(f"  ! no se puede leer {ruta.name}: {e}", file=sys.stderr)
        return None
    artista = etiqueta(tags, "albumartist") or etiqueta(tags, "artist")
    if not artista and " - " in ruta.stem:
        artista = ruta.stem.split(" - ", 1)[0].strip()
    return artista or "Desconocido", etiqueta(tags, "album")


def buscar_flacs(origen: Path, recursivo: bool, min_edad: int):
    patron = origen.rglob("*") if recursivo else origen.glob("*")
    ahora = time.time()
    for ruta in sorted(patron):
        if any(p.startswith(".") for p in ruta.relative_to(origen).parts):
            continue
        if ruta.is_file() and ruta.suffix.lower() == ".flac":
            if ahora - ruta.stat().st_mtime < min_edad:
                print(f"  · {ruta.name}: modificado hace menos de {min_edad}s, se deja")
                continue
            yield ruta


def carpeta_destino(destino: Path, nombre: str) -> Path:
    """Reutiliza una carpeta existente aunque cambien mayúsculas."""
    if destino.is_dir():
        for d in destino.iterdir():
            if d.is_dir() and d.name.casefold() == nombre.casefold():
                return d
    return destino / nombre


def ruta_libre(ruta: Path) -> Path:
    n = 2
    candidata = ruta
    while candidata.exists():
        candidata = ruta.with_name(f"{ruta.stem} ({n}){ruta.suffix}")
        n += 1
    return candidata


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("origen", nargs="?", type=Path, default=ORIGEN)
    ap.add_argument("-d", "--destino", type=Path, default=DESTINO)
    ap.add_argument("-n", "--dry-run", action="store_true", help="no mueve nada, solo lo enseña")
    ap.add_argument("--copiar", action="store_true", help="copia en vez de mover")
    ap.add_argument("--no-recursivo", action="store_true", help="solo la raíz del origen, sin subcarpetas")
    ap.add_argument("--min-edad", type=int, default=60, help="ignora FLAC modificados hace menos de N segundos (descargas en curso)")
    args = ap.parse_args()

    if not args.dry_run and not args.destino.parent.is_dir():
        sys.exit(f"No existe {args.destino.parent}: ¿está montado el NFS?")

    leidos = {}
    for ruta in buscar_flacs(args.origen, not args.no_recursivo, args.min_edad):
        datos = leer(ruta)
        if datos:
            leidos[ruta] = datos
    if not leidos:
        print("No hay FLAC que agrupar.")
        return

    # Álbum que falta: el de los demás FLAC del mismo artista en la misma carpeta, si es único.
    albumes = defaultdict(set)
    for ruta, (artista, album) in leidos.items():
        if album:
            albumes[(ruta.parent, artista.casefold())].add(album)

    grupos = defaultdict(list)
    for ruta, (artista, album) in leidos.items():
        if not album:
            vecinos = albumes.get((ruta.parent, artista.casefold()), set())
            album = next(iter(vecinos)) if len(vecinos) == 1 else SIN_ALBUM
        grupos[limpiar(f"{artista} - {album}")].append(ruta)

    accion = "Copiar" if args.copiar else "Mover"
    hechos = saltados = 0
    for nombre, rutas in sorted(grupos.items(), key=lambda g: g[0].casefold()):
        carpeta = carpeta_destino(args.destino, nombre)
        print(f"{carpeta.name}/  ({len(rutas)} FLAC)")
        if not args.dry_run:
            carpeta.mkdir(parents=True, exist_ok=True)

        for ruta in rutas:
            final = carpeta / ruta.name
            if final.exists():
                if filecmp.cmp(ruta, final, shallow=False):
                    print(f"  = {ruta.name} ya está, idéntico")
                    if not args.copiar and not args.dry_run:
                        ruta.unlink()
                    saltados += 1
                    continue
                final = ruta_libre(final)
            print(f"  {'→' if not args.copiar else '+'} {final.name}")
            if not args.dry_run:
                (shutil.copy2 if args.copiar else shutil.move)(ruta, final)
            hechos += 1

        # Portada de la carpeta de origen, si venían en una subcarpeta propia.
        for origen_dir in {r.parent for r in rutas if r.parent != args.origen}:
            for nombre_portada in PORTADAS:
                portada = origen_dir / nombre_portada
                if portada.is_file() and not (carpeta / nombre_portada).exists():
                    print(f"  + {nombre_portada}")
                    if not args.dry_run:
                        shutil.copy2(portada, carpeta / nombre_portada)

    print(f"\n{accion}: {hechos} · ya estaban: {saltados}" + ("  (dry-run, no se ha tocado nada)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
