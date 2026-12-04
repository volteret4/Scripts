#!/usr/bin/env python3
"""Sincroniza las playlists .m3u de Mixxx con playlists de Navidrome del usuario mix.

Cada /mnt/NFS/moode/Mixxx/<nombre>.m3u se convierte en la playlist <nombre> de mix.
Las canciones se buscan por ruta en la biblioteca mixxx de Navidrome (BD en solo lectura).
Solo toca playlists marcadas con el comentario MARCA (las que crea este script);
las demás de mix (p. ej. las de AudioMuse) no se modifican nunca.

Carpetas (fork de Navidrome con playlistFolders): cada playlist se archiva en la
ruta de su línea "#CARPETA:DJ/Techno" (la escribe mover_mix_playerctl.py). Si el
.m3u no la trae, se deduce de las carpetas de Mixxx igual que hace ese script.

Uso: sync_mix_playlists.py [--dry-run] [--prune] [--log FICHERO]
  --dry-run  muestra lo que haría sin cambiar nada
  --prune    borra playlists marcadas cuyo .m3u ya no existe
  --log      modo cron: no escribe en pantalla; solo anota en FICHERO las pasadas
             con cambios, canciones no encontradas o errores. El fichero rota a
             256 KB y guarda una copia (máximo ~512 KB en disco).
"""
import argparse
import hashlib
import json
import logging
import logging.handlers
import os
import secrets
import sqlite3
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MARCA = "sync:mixxx-m3u"
PREFIJOS = ("/mnt/windows/Mix/", "/mnt/NFS/moode/Mixxx/", "/mixxx/")
CARPETA_RAIZ = "DJ"


def load_env(path):
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


ENV = load_env(BASE_DIR / ".env")


LOG = logging.getLogger("sync_mix")
EVENTOS = []


def out(msg, evento=True):
    if evento:
        EVENTOS.append(msg)
    if not LOG.handlers:
        print(msg)


def norm(p):
    return unicodedata.normalize("NFC", p).replace("\\", "/").lower()


def api(endpoint, params=None, data=None):
    salt = secrets.token_hex(6)
    token = hashlib.md5((ENV["ND_PASS"] + salt).encode()).hexdigest()
    base = {"u": ENV["ND_USER"], "t": token, "s": salt, "v": "1.16.1", "c": "sync-mix", "f": "json"}
    url = f"{ENV['ND_URL']}/rest/{endpoint}?" + urllib.parse.urlencode({**base, **(params or {})})
    body = urllib.parse.urlencode(data, doseq=True).encode() if data else None
    with urllib.request.urlopen(url, data=body, timeout=60) as r:
        resp = json.load(r)["subsonic-response"]
    if resp.get("status") != "ok":
        raise RuntimeError(f"{endpoint}: {resp.get('error')}")
    return resp


def song_index():
    db = sqlite3.connect(f"file:{ENV['ND_DB']}?mode=ro", uri=True)
    rows = db.execute(
        "SELECT path, id FROM media_file WHERE library_id = ? AND missing = 0",
        (int(ENV.get("ND_MIX_LIBRARY_ID", "2")),),
    ).fetchall()
    db.close()
    return {norm(path): sid for path, sid in rows}


def read_m3u(path, index):
    ids, missing, carpeta = [], [], None
    for line in path.read_text(errors="replace").splitlines():
        entry = line.strip()
        if entry.startswith("#CARPETA:"):
            carpeta = entry[len("#CARPETA:"):].strip() or None
            continue
        if not entry or entry.startswith("#"):
            continue
        rel = entry
        for prefix in PREFIJOS:
            if rel.startswith(prefix):
                rel = rel[len(prefix):]
                break
        sid = index.get(norm(rel.lstrip("/")))
        if sid:
            ids.append(sid)
        else:
            missing.append(entry)
    return ids, missing, carpeta


def carpetas_por_arbol(mix_dir):
    """{playlist: carpeta} deducido de Mixxx, como mover_mix_playerctl.update_playlists."""
    rutas = {}
    for top in sorted(p for p in Path(mix_dir).iterdir() if p.is_dir() and not p.name.startswith(".")):
        hijos = [c.name for c in top.iterdir() if c.is_dir() and not c.name.startswith(".")]
        carpeta = f"{CARPETA_RAIZ}/{top.name}" if hijos else CARPETA_RAIZ
        rutas[top.name] = carpeta
        rutas[f"{top.name}_todo"] = carpeta
        for h in hijos:
            rutas[h] = carpeta
    return rutas


class Carpetas:
    """Árbol de carpetas de playlists del usuario; None si el servidor no las tiene."""

    def __init__(self):
        try:
            folders = api("getPlaylistFolders")["playlistFolders"].get("folder", [])
        except Exception:
            self.folders = None
            return
        self.folders = {(f.get("parentId", ""), f["name"]): f["id"] for f in folders}

    def id_de(self, ruta, dry_run):
        parent = ""
        for parte in ruta.split("/"):
            key = (parent, parte)
            if key not in self.folders:
                out(f"[carpeta] crear {ruta}")
                if dry_run:
                    self.folders[key] = f"nueva:{parent}/{parte}"
                else:
                    params = {"name": parte, **({"parentId": parent} if parent else {})}
                    self.folders[key] = api("createPlaylistFolder", params)["playlistFolder"]["id"]
            parent = self.folders[key]
        return parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune", action="store_true")
    ap.add_argument("--log")
    args = ap.parse_args()
    if args.log:
        h = logging.handlers.RotatingFileHandler(args.log, maxBytes=256 * 1024, backupCount=1)
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M"))
        LOG.addHandler(h)
        LOG.setLevel(logging.INFO)
    try:
        run(args)
    except Exception as e:
        out(f"[error] {e}")
        if not LOG.handlers:
            raise
    finally:
        if LOG.handlers and EVENTOS:
            for msg in EVENTOS:
                LOG.info(msg)


def run(args):

    index = song_index()
    arbol = carpetas_por_arbol(ENV["MIX_DIR"])
    carpetas = Carpetas()
    m3us = {p.stem: p for p in sorted(Path(ENV["MIX_DIR"]).glob("*.m3u")) if "sync-conflict" not in p.name}
    existing = {}
    for pl in api("getPlaylists")["playlists"].get("playlist", []):
        existing.setdefault(pl["name"], []).append(pl)

    creadas = actualizadas = iguales = saltadas = archivadas = 0

    def archivar(name, pl_id, actual, carpeta):
        nonlocal archivadas
        if carpetas.folders is None or not carpeta:
            return
        folder_id = carpetas.id_de(carpeta, args.dry_run)
        if actual == folder_id:
            return
        out(f"[archivar] {name} -> {carpeta}")
        if not args.dry_run:
            api("updatePlaylist", {"playlistId": pl_id, "folderId": folder_id})
        archivadas += 1

    for name, path in m3us.items():
        ids, missing, carpeta = read_m3u(path, index)
        carpeta = carpeta or arbol.get(name) or CARPETA_RAIZ
        for m in missing:
            out(f"  [no encontrada] {name}: {m}")
        mine = [p for p in existing.get(name, []) if p.get("comment") == MARCA]
        others = [p for p in existing.get(name, []) if p.get("comment") != MARCA]
        if not mine and others:
            out(f"[saltada] {name}: ya existe una playlist de mix con ese nombre que no es de este script")
            saltadas += 1
            continue
        if mine:
            pl_id = mine[0]["id"]
            archivar(name, pl_id, mine[0].get("folderId"), carpeta)
            current = [e["id"] for e in api("getPlaylist", {"id": pl_id})["playlist"].get("entry", [])]
            if current == ids:
                iguales += 1
                continue
            out(f"[actualizar] {name}: {len(current)} -> {len(ids)} canciones")
            if not args.dry_run:
                api("createPlaylist", {"playlistId": pl_id}, {"songId": ids})
            actualizadas += 1
        else:
            out(f"[crear] {name}: {len(ids)} canciones")
            if not args.dry_run:
                pl_id = api("createPlaylist", {"name": name}, {"songId": ids})["playlist"]["id"]
                api("updatePlaylist", {"playlistId": pl_id, "comment": MARCA})
            archivar(name, None if args.dry_run else pl_id, None, carpeta)
            creadas += 1

    borradas = 0
    if args.prune:
        for name, pls in existing.items():
            for pl in pls:
                if pl.get("comment") == MARCA and name not in m3us:
                    out(f"[borrar] {name}: su .m3u ya no existe")
                    if not args.dry_run:
                        api("deletePlaylist", {"id": pl["id"]})
                    borradas += 1

    modo = " (dry-run)" if args.dry_run else ""
    out(f"Resumen{modo}: {creadas} creadas, {actualizadas} actualizadas, {iguales} sin cambios, "
          f"{saltadas} saltadas, {borradas} borradas, {archivadas} archivadas", evento=bool(EVENTOS))


if __name__ == "__main__":
    sys.exit(main())
