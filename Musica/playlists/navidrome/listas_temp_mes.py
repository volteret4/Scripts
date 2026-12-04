#!/usr/bin/env python3
"""Listas de Navidrome por mes y supergénero con lo descargado en temp/auto-dietpi.

Cada carpeta AAAA-MM-DD de auto-dietpi trae discos; el disco va a la lista
«AAAA-MM <Supergénero>» (p. ej. «2026-11 Techno») del usuario de Navidrome.

El género sale del servicio generos de REPEAT-ONE (no se escribe nada en los
ficheros):
  1. el que esté guardado o escrito en la web de generos para ese disco;
  2. si no, las propuestas de generos (etiqueta del fichero, carpeta, Last.fm,
     Discogs, MusicBrainz, con caché de 30 días), sumando la puntuación de cada
     supergénero de la taxonomía;
  3. si no hay ninguna, «Otros».

Solo toca playlists con el comentario MARCA (las que crea este script).

Uso: listas_temp_mes.py [--mes AAAA-MM ...] [--todos] [--dry-run] [--env FICHERO]
  sin --mes ni --todos: el mes anterior (para el cron del día 1)
  --todos    todos los meses que haya en auto-dietpi
  --dry-run  muestra los discos y las listas sin tocar Navidrome
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import secrets
import sqlite3
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MARCA = "sync:temp-mes-genero"
OTROS = "Otros"


def load_env(path):
    env = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


def http_json(url, timeout=120):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


class Navidrome:
    def __init__(self, env):
        self.env = env

    def api(self, endpoint, params=None, data=None):
        salt = secrets.token_hex(6)
        token = hashlib.md5((self.env["ND_PASS"] + salt).encode()).hexdigest()
        base = {"u": self.env["ND_USER"], "t": token, "s": salt, "v": "1.16.1",
                "c": "listas-temp-mes", "f": "json"}
        url = f"{self.env['ND_URL']}/rest/{endpoint}?" + urllib.parse.urlencode({**base, **(params or {})})
        body = urllib.parse.urlencode(data, doseq=True).encode() if data else None
        with urllib.request.urlopen(url, data=body, timeout=120) as r:
            resp = json.load(r)["subsonic-response"]
        if resp.get("status") != "ok":
            raise RuntimeError(f"{endpoint}: {resp.get('error')}")
        return resp


def songs_by_album(env):
    """{carpeta del disco relativa a la biblioteca temp: [ids en orden]}."""
    db = sqlite3.connect(f"file:{env['ND_DB']}?mode=ro", uri=True)
    rows = db.execute(
        "SELECT path, id, disc_number, track_number FROM media_file "
        "WHERE library_id = ? AND missing = 0 AND path LIKE ?",
        (int(env.get("ND_TEMP_LIBRARY_ID", "3")), env.get("ND_PREFIJO", "auto-dietpi/") + "%"),
    ).fetchall()
    db.close()
    albums = defaultdict(list)
    for path, sid, disc, track in rows:
        parts = path.split("/")
        if len(parts) < 4:  # auto-dietpi/fecha/disco/pista
            continue
        albums["/".join(parts[:3])].append((disc or 0, path.lower(), track or 0, sid))
    # orden: disco y pista; si faltan, la ruta (CD 1/, CD 2/...)
    return {k: [s for *_, s in sorted(v, key=lambda x: (x[0], x[1].rsplit("/", 1)[0], x[2], x[1]))]
            for k, v in albums.items()}


def supergenero(base, item, parents):
    """(supergénero, origen) de un item de generos."""
    if item.get("genres"):
        g = item["genres"][0]
        return parents.get(g["id"], g["name"]), "generos"
    detalle = http_json(f"{base}/api/item/{item['id']}")
    puntos = defaultdict(float)
    for p in detalle.get("proposals", []):
        g = p.get("genre")
        if g:
            sup = parents.get(g["id"], g["name"])
            puntos[sup] += p.get("score", 0) * len(p.get("sources", [])) + 0.01
    if not puntos:  # p. ej. «Pop Rock» sin alias: busca supergéneros dentro del texto
        for p in detalle.get("proposals", []):
            for sup in set(parents.values()):
                if re.search(rf"\b{re.escape(sup.lower())}\b", p["text"].lower()):
                    puntos[sup] += p.get("score", 0) * 0.5 + 0.01
    if not puntos:
        return OTROS, "-"
    return max(puntos.items(), key=lambda kv: kv[1])[0], "propuestas"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mes", action="append", help="AAAA-MM (se puede repetir)")
    ap.add_argument("--todos", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--env", default=str(BASE_DIR / ".env_listas_temp"))
    a = ap.parse_args()
    env = load_env(a.env)
    base = env.get("GENEROS_URL", "http://localhost:8785").rstrip("/")
    raiz = env.get("TEMP_HOST", "/mnt/NFS/moode/temp/auto-dietpi").rstrip("/")
    prefijo = env.get("ND_PREFIJO", "auto-dietpi/")

    if a.mes:
        meses = set(a.mes)
    elif a.todos:
        meses = None
    else:
        meses = {(dt.date.today().replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")}

    tax = http_json(f"{base}/api/taxonomia")
    parents = {}
    for sup in tax:
        parents[sup["id"]] = sup["name"]
        for s in sup.get("subs", []):
            parents[s["id"]] = sup["name"]

    items, off = [], 0
    while True:
        r = http_json(f"{base}/api/items?root=temp&kind=album&limit=500&offset={off}&q=auto-dietpi")
        items += r["items"]
        off += 500
        if off >= r["total"]:
            break

    canciones = songs_by_album(env)
    listas = defaultdict(list)  # nombre -> [(ruta, ids)]
    sin_nd = 0
    for it in items:
        p = it["path"]
        if not p.startswith(raiz + "/"):
            continue
        rel = p[len(raiz) + 1:]
        fecha = rel.split("/", 1)[0]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha) or "/" not in rel:
            continue
        mes = fecha[:7]
        if meses is not None and mes not in meses:
            continue
        # generos junta «CD 1/CD 2» en la carpeta de encima: se toman todas sus pistas
        clave = prefijo + "/".join(rel.split("/")[:2])
        ids = canciones.get(clave, [])
        if not ids:
            sin_nd += 1
            print(f"  [sin canciones en Navidrome] {rel}")
            continue
        sup, origen = supergenero(base, it, parents)
        print(f"{mes}  {sup:<12} {origen:<10} {rel}")
        listas[f"{mes} {sup}"].append((rel, ids))

    nd = Navidrome(env)
    existentes = {}
    for pl in nd.api("getPlaylists")["playlists"].get("playlist", []):
        existentes.setdefault(pl["name"], []).append(pl)

    creadas = actualizadas = iguales = saltadas = 0
    for nombre in sorted(listas):
        vistos, ids = set(), []
        for _, sids in sorted(listas[nombre]):
            for s in sids:
                if s not in vistos:
                    vistos.add(s)
                    ids.append(s)
        mias = [p for p in existentes.get(nombre, []) if p.get("comment") == MARCA]
        if not mias and existentes.get(nombre):
            print(f"[saltada] {nombre}: ya hay una playlist con ese nombre que no es de este script")
            saltadas += 1
            continue
        if mias:
            pid = mias[0]["id"]
            actual = [e["id"] for e in nd.api("getPlaylist", {"id": pid})["playlist"].get("entry", [])]
            if actual == ids:
                iguales += 1
                continue
            print(f"[actualizar] {nombre}: {len(actual)} -> {len(ids)} canciones")
            if not a.dry_run:
                nd.api("createPlaylist", {"playlistId": pid}, {"songId": ids})
            actualizadas += 1
        else:
            print(f"[crear] {nombre}: {len(listas[nombre])} discos, {len(ids)} canciones")
            if not a.dry_run:
                pid = nd.api("createPlaylist", {"name": nombre}, {"songId": ids})["playlist"]["id"]
                nd.api("updatePlaylist", {"playlistId": pid, "comment": MARCA})
            creadas += 1

    modo = " (dry-run)" if a.dry_run else ""
    print(f"Resumen{modo}: {len(listas)} listas, {creadas} creadas, {actualizadas} actualizadas, "
          f"{iguales} sin cambios, {saltadas} saltadas; {sin_nd} discos sin canciones en Navidrome")
    return 0


if __name__ == "__main__":
    sys.exit(main())
