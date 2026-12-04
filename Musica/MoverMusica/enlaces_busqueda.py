"""Buscar otra copia de una canción: Orpheus, Nicotine+ (plugin «busqueda_externa») y el
enlace de Spotify para spotyloader sin la API de Spotify (Deezer busca la canción, gratis
y sin clave, y Odesli da su enlace de Spotify; Odesli necesita ODESLI_API_KEY).

Lo usan panel_calidad.py (diálogo) y revisar_calidad_mix.py (informe).
"""
import json
import os
import re
import sqlite3
import subprocess
import time
import unicodedata
import urllib.parse

import requests

# El plugin de Nicotine+ lee este fichero (un término por línea) y lanza la búsqueda
NICOTINE_FICHERO = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "nicotine_busqueda")
ODESLI_API = "https://api.song.link/v1-alpha.1/links"
CACHE = os.path.expanduser("~/.cache/mover_mix/spotify.sqlite")
# Dónde puede estar ODESLI_API_KEY si no está en el entorno
ENVS = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"),
        os.path.expanduser("~/Scripts/utilities/open_search_links/music_player/.env")]


CIFRADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".encrypted.env")


_CLAVE = []


def _clave_odesli():
    """Se busca una sola vez por proceso."""
    if not _CLAVE:
        _CLAVE.append(_buscar_clave_odesli())
    return _CLAVE[0]


def _buscar_clave_odesli():
    if os.environ.get("ODESLI_API_KEY"):
        return os.environ["ODESLI_API_KEY"]
    # Como en el resto de scripts: .encrypted.env con sops+age (pepecono tiene su clave age)
    if os.path.exists(CIFRADO):
        try:
            from sopsdotenv import load_sops_env
            load_sops_env(CIFRADO)
            if os.environ.get("ODESLI_API_KEY"):
                return os.environ["ODESLI_API_KEY"]
        except Exception as e:
            print(f"No se pudo descifrar {CIFRADO}: {e}")
    for f in ENVS:
        try:
            for line in open(f):
                k, _, v = line.strip().partition("=")
                if k == "ODESLI_API_KEY" and v.strip():
                    return v.strip().strip("\"'")
        except OSError:
            pass
    return None


def texto(artist, title):
    return f"{artist or ''} {title or ''}".strip()


def url_orpheus(artist, title):
    q = urllib.parse.urlencode({'artistname': artist or '', 'filelist': title or '', 'order_by': 'seeders'})
    return f"https://orpheus.network/torrents.php?{q}"


def _norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    return ' '.join(re.sub(r'[^\w]+', ' ', ''.join(c for c in s if not unicodedata.combining(c)).casefold()).split())


def _db():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    con = sqlite3.connect(CACHE, timeout=30)
    con.execute("CREATE TABLE IF NOT EXISTS spotify (clave TEXT PRIMARY KEY, url TEXT, fecha REAL)")
    return con


def url_spotify(artist, title, duracion=None):
    """Enlace de Spotify de la canción, o None. Se guarda en caché (también el «no hay»,
    durante una semana, para no repetir consultas)."""
    if not (artist and title):
        return None
    clave = f"{_norm(artist)}|{_norm(title)}"
    con = _db()
    row = con.execute("SELECT url, fecha FROM spotify WHERE clave = ?", (clave,)).fetchone()
    if row and (row[0] or time.time() - row[1] < 7 * 86400):
        con.close()
        return row[0]
    key = _clave_odesli()
    if not key:
        con.close()
        return None
    url = None
    try:
        r = requests.get("https://api.deezer.com/search", params={'q': f"{artist} {title}", 'limit': 10},
                         timeout=15).json()
        arts = {_norm(a) for a in re.split(r',|&|\bfeat\.?|\bft\.?', artist)}
        cands = [t for t in r.get('data', []) if _norm(t.get('artist', {}).get('name')) in arts
                 and _norm(title) in _norm(t.get('title'))]
        if duracion:
            cands.sort(key=lambda t: abs((t.get('duration') or 0) - duracion))
        if cands:
            o = requests.get(ODESLI_API, params={'url': cands[0]['link'], 'key': key}, timeout=20)
            if o.ok:
                url = (o.json().get('linksByPlatform') or {}).get('spotify', {}).get('url')
    except (requests.RequestException, ValueError):
        con.close()
        return None  # sin red: no se guarda el «no hay»
    con.execute("INSERT OR REPLACE INTO spotify VALUES (?, ?, ?)", (clave, url, time.time()))
    con.commit()
    con.close()
    return url


def _abrir(url):
    subprocess.Popen(['xdg-open', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def buscar_orpheus(artist, title):
    _abrir(url_orpheus(artist, title))


def buscar_nicotine(artist, title):
    """Deja la búsqueda al plugin y abre (o trae) Nicotine+: la lanza en cuanto hay sesión."""
    with open(NICOTINE_FICHERO, 'a', encoding='utf-8') as fh:
        fh.write(texto(artist, title) + "\n")
    if subprocess.run(['pgrep', '-x', 'nicotine'], capture_output=True).returncode != 0:
        subprocess.Popen(['nicotine'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def portapapeles(t):
    try:
        subprocess.run(['xclip', '-selection', 'clipboard'], input=t.encode(), timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


def buscar_spotyloader(artist, title, duracion=None):
    """Copia el enlace de Spotify (o «artista título» si no se encuentra) y abre spotyloader,
    que no acepta el enlace en la URL: solo hay que pegar. Devuelve lo copiado."""
    url = url_spotify(artist, title, duracion)
    portapapeles(url or texto(artist, title))
    _abrir("https://spotyloader.com/")
    return url
