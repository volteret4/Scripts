#!/usr/bin/env python3
"""
IDs de Bandcamp para el reproductor (EmbeddedPlayer), compartido entre proyectos.

Sacado de music-fuzzy (db/base/discos.py) y tumtumpa (bandcamp_imap): el id
numérico del álbum o la pista no está en la URL pública, solo en el HTML de la
página (data-tralbum / bc-page-properties). Aquí se baja la página una vez y
el resultado se guarda en una caché JSON (~/.cache/bandcamp_ids.json).

Uso como módulo:
    import sys; sys.path.insert(0, str(Path.home() / "Scripts/Musica/bandcamp"))
    from bandcamp_ids import resolver, embed_url
    info = resolver("https://artista.bandcamp.com/album/disco")   # {tipo, id, artista, titulo} o None
    src = embed_url(info["tipo"], info["id"])

Uso por terminal:
    bandcamp_ids.py <url> [<url> ...]
"""
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

UA = "bandcamp-ids/1.0"
CACHE = Path.home() / ".cache" / "bandcamp_ids.json"
ESPERA = 3  # segundos entre peticiones a Bandcamp

# Páginas de álbum o pista, con subdominio o dominio propio no (solo *.bandcamp.com)
BC_PAGINA = re.compile(r"^https?://[\w.-]+\.bandcamp\.com/(album|track)/[\w.-]+", re.I)
# Embeds ya hechos: https://bandcamp.com/EmbeddedPlayer/album=123/…  o  …/v=2/track=456/…
BC_EMBED = re.compile(r"bandcamp\.com/EmbeddedPlayer/(?:[^\s\"'<>]*?/)?(album|track)=(\d+)", re.I)
_TRALBUM = re.compile(r'data-tralbum="([^"]+)"')
_PAGE_PROPS = re.compile(r'name="bc-page-properties"\s+content="([^"]+)"')

_ultima = 0.0


def url_bandcamp(url):
    """'https://x.bandcamp.com/album/y?from=search' → 'https://x.bandcamp.com/album/y'; None si no es álbum/pista."""
    m = BC_PAGINA.match((url or "").strip())
    return m.group(0).replace("http://", "https://", 1) if m else None


def es_bandcamp(url):
    return bool(url_bandcamp(url) or BC_EMBED.search(url or ""))


def id_desde_embed(texto):
    """('album', 1212060845) desde un iframe o URL de EmbeddedPlayer; None si no hay."""
    m = BC_EMBED.search(texto or "")
    return (m.group(1).lower(), int(m.group(2))) if m else None


def leer_pagina(texto):
    """Datos de la página de un álbum o pista: {tipo, id, artista, titulo, pistas} o None."""
    m = _TRALBUM.search(texto)
    if not m:
        return None
    try:
        d = json.loads(html.unescape(m.group(1)))
    except ValueError:
        return None
    tipo, item_id = d.get("item_type"), d.get("id")
    props = _PAGE_PROPS.search(texto)
    if props:
        try:
            p = json.loads(html.unescape(props.group(1)))
            if p.get("item_id"):
                item_id = p["item_id"]
                tipo = {"a": "album", "t": "track"}.get(p.get("item_type"), tipo)
        except ValueError:
            pass
    if tipo not in ("album", "track") or not item_id:
        return None
    return {
        "tipo": tipo,
        "id": int(item_id),
        "artista": d.get("artist") or "",
        "titulo": (d.get("current") or {}).get("title") or "",
        "pistas": sum(1 for t in d.get("trackinfo") or [] if t.get("file")),
    }


def bajar_pagina(url):
    """HTML de la página (respetando ESPERA entre peticiones); None si falla."""
    global _ultima
    espera = ESPERA - (time.monotonic() - _ultima)
    if espera > 0:
        time.sleep(espera)
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
    except requests.RequestException as e:
        print(f"bandcamp: {type(e).__name__} en {url}", file=sys.stderr)
        return None
    finally:
        _ultima = time.monotonic()
    if r.status_code != 200:
        print(f"bandcamp: HTTP {r.status_code} en {url}", file=sys.stderr)
        return None
    return r.text


def _cargar_cache():
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}


def _guardar_cache(cache):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1, sort_keys=True))


def resolver(url, usar_cache=True):
    """{tipo, id, artista, titulo} de una URL de álbum/pista o de un embed; None si no se puede."""
    emb = id_desde_embed(url)
    if emb:
        return {"tipo": emb[0], "id": emb[1], "artista": "", "titulo": ""}
    limpia = url_bandcamp(url)
    if not limpia:
        return None
    cache = _cargar_cache() if usar_cache else {}
    if limpia in cache:
        return cache[limpia]
    texto = bajar_pagina(limpia)
    info = leer_pagina(texto) if texto else None
    if info:  # los fallos no se guardan: se reintentan la próxima vez
        info = {k: info[k] for k in ("tipo", "id", "artista", "titulo")}
        cache = _cargar_cache()
        cache[limpia] = info
        _guardar_cache(cache)
    return info


def embed_url(tipo, item_id, bgcol="333333", linkcol="9a64ff", tracklist=False, artwork="small"):
    """URL del reproductor (la de vvmm, bandcamp_imap y music-fuzzy)."""
    return (f"https://bandcamp.com/EmbeddedPlayer/{tipo}={item_id}/size=large/bgcol={bgcol}/"
            f"linkcol={linkcol}/tracklist={'true' if tracklist else 'false'}/"
            f"artwork={artwork}/transparent=true/")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for u in sys.argv[1:]:
        info = resolver(u)
        print(json.dumps({"url": u, **(info or {}), "embed": embed_url(info["tipo"], info["id"]) if info else None},
                         ensure_ascii=False))
