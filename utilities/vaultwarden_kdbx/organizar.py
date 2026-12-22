#!/usr/bin/env python3
"""Propone una reorganización de la bóveda a partir de inventario.json (sin secretos).

Uso: organizar.py inventario.json plan.json
Escribe plan.json ({"mover": {id: carpeta}, "borrar": [ids], "revisar": [...]})
y saca un resumen legible. No toca Vaultwarden: eso lo hace aplicar.py.

Borrar = duplicado exacto: mismo sitio, mismo usuario y misma contraseña (o las dos
vacías), y lo que se borra no tiene notas, campos ni TOTP distintos de la que se
queda. Va a la papelera de Vaultwarden (30 días para recuperarlo).
"""
import json
import re
import sys
from collections import Counter, defaultdict
from urllib.parse import urlparse

C = {
    "correo": "01 Correo y cuentas principales",
    "banca": "02 Banca y administración",
    "trabajo": "03 Trabajo y empleo",
    "compras": "04 Compras y servicios",
    "musica": "05 Música",
    "cine": "06 Cine, series y lectura",
    "trackers": "07 Trackers y descargas",
    "juegos": "08 Juegos",
    "nube": "09 Nube, IA y desarrollo",
    "social": "10 Redes sociales y foros",
    "varias": "11 Webs varias",
    "pepecono": "20 Servidores/pepecono",
    "pollopi": "20 Servidores/pollopi y dietpi",
    "doctrina": "20 Servidores/doctrina",
    "hass": "20 Servidores/Home Assistant",
    "servicios": "20 Servidores/Servicios web",
    "red": "20 Servidores/Red, routers e IPs sueltas",
    "arch": "21 Equipos/arcolinux",
    "android": "21 Equipos/Android",
    "windows": "21 Equipos/Windows",
    "consolas": "21 Equipos/Consolas",
    "secretos": "22 Claves y secretos",
    "ssh": "22 Claves y secretos/SSH",
    "proxmox": "90 Archivo/Proxmox (retirado)",
    "papelera": "90 Archivo/Papelera antigua",
}

# Palabras en dominio o nombre -> categoría. Se prueban en este orden.
CLAVES = [
    ("banca", r"bank|banco|santander|bbva|caixa|\bing\b|ingdirect|openbank|paypal|revolut|bizum|"
              r"hacienda|tributaria|seg-social|seguridad social|\.gob\.|gob\.es|madrid\.org|dgt\.|sede|"
              r"clave pin|salud|ayuntamiento|listarobinson|aeat|certificado|dni"),
    ("trabajo", r"infojobs|linkedin|job|empleo|empleate|b4work|northius|successfactors|preving|"
                r"gestionandote|cvdesignr|coecadiz|trabajo|hana\.ondemand|sitedev"),
    ("correo", r"google|gmail|proton|outlook|hotmail|live\.com|microsoft|apple|icloud|yahoo|"
               r"mailfence|anonaddy|addy\.io|tutanota|tuta\.|posteo|e-?mail|correo"),
    ("musica", r"last\.?fm|libre\.fm|rateyourmusic|\brym\b|rym\.fm|sonemic|discogs|spotify|tidal|"
               r"bandcamp|mixcloud|mixlr|soundcloud|musicbutler|muspy|setlist|record\.?club|deezer|"
               r"qobuz|listenbrainz|musicbrainz|vcvrack|beatport|juno|boomkat|supersonido|music|musica"),
    ("trackers", r"torrent|orpheus|redacted|apollo|nebulance|anthelion|scenetime|scene time|gfxpeers|"
                 r"chilebt|olimpo|aither|asgrd|broadcity|libble|slsk|soulseek|webshare|proxy|proxies|"
                 r"tracker|usenet|nzb|megadede"),
    ("cine", r"netflix|hbo|filmaffinity|imdb|themoviedb|tmdb|trakt|scribd|z-library|zlib|goodreads|"
             r"getpocket|pocket|disney|primevideo|letterboxd|wallabag|comic|tebeos|kindle|libro"),
    ("juegos", r"steam|epicgames|epic games|\bgog\b|gog\.com|battle\.net|blizzard|riot|wargaming|"
               r"square-enix|boardgame|\bbga\b|ubisoft|\bea\.com|origin|playstation|psn|xbox|"
               r"nintendo|isthereanydeal|gamebillet|wizards|humble|itch\.io|zacatrus|juego"),
    ("social", r"reddit|twitter|\bx\.com|facebook|instagram|tiktok|forocoches|ycombinator|hackernews|"
               r"skype|jabber|briar|wh?ah?tsapp|telegram|element|matrix|discord|mastodon|deviantart|"
               r"giphy|imgur|pexels"),
    ("compras", r"amazon|aliexpress|ebay|wallapop|tienda|shop|footlocker|telepizza|glovo|uber|"
                r"mcdonald|saba\.es|bonadeacare|ikea|decathlon|pccomponentes|cake|smassa|splitwise|"
                r"openstreetmap|surfshark|vpn|headspace"),
    ("nube", r"openai|chatgpt|anthropic|claude|gemini|kagi|github|gitlab|netlify|stackoverflow|"
             r"codecademy|w3schools|rapidapi|leancloud|cdmon|alojamiento|hostingcanada|wordpress|"
             r"box\.com|box\.net|dropbox|mega\.nz|\bmega\b|pastebin|virustotal|ipinfo|openweathermap|"
             r"tuya|obsidian|diigo|imagetomermaid|aws|oracle|cloudflare|duckdns|jottacloud|pcloud|"
             r"archive\.org|e-liquid"),
]
CLAVES = [(c, re.compile(p, re.I)) for c, p in CLAVES]

# Carpeta antigua -> categoría (si no depende del contenido).
CARPETAS = [
    ("Internet/eMail", "correo"), ("Internet/Homebanking", "banca"),
    ("Cuentas Oficiales/PgP", "secretos"), ("Cuentas Oficiales", "banca"),
    ("Internet/Compras", "compras"), ("Internet/Musica", "musica"),
    ("Internet/Trackers", "trackers"), ("Internet/Proxies", "trackers"),
    ("Internet/Juegos", "juegos"), ("Internet/Trabajo", "trabajo"),
    ("Internet/almacenamiento nube", "nube"), ("Internet/Inteligencia Artificial", "nube"),
    ("Internet/obsidian", "nube"), ("Internet/Tutoriales", "nube"),
    ("Dispositivos/Máquinas/proxmox", "proxmox"),
    ("Dispositivos/Máquinas/Pepecono", "pepecono"), ("Dispositivos/Máquinas/doctrina", "doctrina"),
    ("Dispositivos/Máquinas/hass", "hass"), ("Dispositivos/Máquinas/Android", "android"),
    ("Dispositivos/Máquinas/Arch", "arch"), ("Dispositivos/Máquinas/PS3", "consolas"),
    ("Dispositivos/Máquinas/Contenedores", "servicios"), ("Dispositivos/Windows", "windows"),
    ("Dispositivos/Server/SSH", "ssh"), ("Dispositivos/Secrets", "secretos"),
    ("Papelera", "papelera"),
]
# Carpetas cuyo contenido se clasifica antes por palabras clave; si no casa nada, cae aquí.
POR_CONTENIDO = {"Cuentas Oficiales": "banca"}
GENERICAS = {None, "Internet", "KeePassXC-Browser Passwords", "Keepassxc", "Keepassxc/Extension",
             "Imported Passkeys", "Dispositivos", "Dispositivos/Máquinas", "Dispositivos/Server",
             "Dispositivos/WEBS"}

MAQUINAS = [
    ("pepecono", re.compile(r"pepecono|pepe-cono|192\.168\.1\.133\b|100\.90\.91\.96", re.I)),
    ("pollopi", re.compile(r"pollopi|dietpi|192\.168\.1\.(27|202|204)\b", re.I)),
    ("doctrina", re.compile(r"doctrina", re.I)),
    ("hass", re.compile(r"home ?assistant|\bhass\b|192\.168\.1\.112\b", re.I)),
    ("proxmox", re.compile(r"proxmox|\blxc\b", re.I)),
]
IP = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$|^localhost$|^0\.0\.0\.0$")
AUTOALOJADO = re.compile(r"duckdns\.org|\.ts\.net|\.local\b|\.lan\b|^localhost$", re.I)


def categoria(e):
    texto = " ".join([e.get("nombre") or "", " ".join(e.get("urls") or [])])
    dom = (e.get("dominios") or [""])[0]
    carpeta = e.get("carpeta")

    if carpeta and carpeta.startswith("Papelera"):
        return "papelera"
    for c, rx in MAQUINAS:
        if rx.search(texto):
            if c == "proxmox" and carpeta and not carpeta.startswith("Dispositivos/Máquinas/proxmox"):
                continue
            return c
    if carpeta in POR_CONTENIDO:
        for c, rx in CLAVES:
            if rx.search(texto):
                return c
        return POR_CONTENIDO[carpeta]
    for pref, c in CARPETAS:
        if carpeta and (carpeta == pref or carpeta.startswith(pref + "/")):
            return c
    if re.search(r"\bssh\b", texto, re.I):
        return "ssh"
    if re.search(r"router|wifi|wi-fi|switch|pppoe|tplink|tp-link|netgear|pihole", texto, re.I):
        return "red"
    if re.search(r"sudo|token|api ?key|secret|gpg|pgp|clave privada|andotp|keystore|ansible vault|\.p12|certificado p12", texto, re.I):
        return "secretos"
    if dom and IP.match(dom) or IP.match((e.get("nombre") or "").strip()):
        return "red"
    if dom and AUTOALOJADO.search(dom):
        return "servicios"
    for c, rx in CLAVES:
        if rx.search(texto):
            return c
    if carpeta and carpeta.startswith("Dispositivos"):
        return "servicios"
    return "varias"


PRIORIDAD_CARPETA = {"Papelera": 3, "KeePassXC-Browser Passwords": 2}


def peso(e):
    """Menor = mejor candidata para quedarse."""
    c = e.get("carpeta") or ""
    p = next((v for k, v in PRIORIDAD_CARPETA.items() if c.startswith(k)), 0)
    if c == "" or c in GENERICAS:
        p = max(p, 1)
    nombre = e.get("nombre") or ""
    return (parece_url(norm(nombre)) or norm(nombre) in ("", "--"), p, -len(e.get("campos") or []), -e.get("notas_caracteres", 0),
            "clonado" in nombre.lower(), (e.get("modificado") or "")[::-1])


def norm(nombre):
    n = (nombre or "").strip().lower()
    n = re.sub(r"^https?://", "", n).removeprefix("www.").rstrip("/")
    return re.sub(r"\s*-\s*clonado$", "", n)


def parece_url(n):
    return bool(n) and " " not in n and ("." in n or ":" in n)


def duplicados(elementos):
    def firma_pw(e):
        if not e.get("pw_longitud"):
            return "sin"
        return e.get("pw_reutilizada") or ("unica-" + e["id"])

    def sitio_de(e):
        for u in e.get("urls") or []:
            u2 = u if "://" in u else "https://" + u
            try:
                net = urlparse(u2).netloc.lower()
            except ValueError:
                continue
            if net:
                return net.removeprefix("www.")
        return None

    grupos = defaultdict(list)
    for e in elementos:
        sitio = sitio_de(e) or norm(e.get("nombre"))
        if not sitio or sitio in ("--", "-"):
            continue
        grupos[(sitio, (e.get("usuario") or "").lower().strip(), firma_pw(e))].append(e)

    borrar, revisar = [], []
    for (sitio, usuario, _), g in grupos.items():
        if len(g) < 2:
            continue
        g.sort(key=peso)
        queda = g[0]
        for e in g[1:]:
            a, b = norm(e.get("nombre")), norm(queda.get("nombre"))
            mismo_nombre = a == b or parece_url(a) or parece_url(b) or a in ("", "--") or b in ("", "--")
            if not mismo_nombre:
                revisar.append({"id": e["id"], "nombre": e.get("nombre"), "motivo":
                                f"mismas credenciales y dirección que «{queda.get('nombre')}», pero otro nombre"})
                continue
            extra = (e.get("notas_caracteres", 0) and e["notas_caracteres"] != queda.get("notas_caracteres")) \
                or (set(e.get("campos") or []) - set(queda.get("campos") or [])) \
                or (e.get("totp") and not queda.get("totp"))
            if extra:
                revisar.append({"id": e["id"], "nombre": e.get("nombre"), "motivo":
                                f"parece duplicado de «{queda.get('nombre')}» pero tiene notas o campos propios"})
            else:
                borrar.append({"id": e["id"], "nombre": e.get("nombre"), "carpeta": e.get("carpeta"),
                               "queda": queda["id"], "queda_nombre": queda.get("nombre"),
                               "queda_carpeta": queda.get("carpeta")})
    return borrar, revisar


def main(entrada, salida):
    datos = json.load(open(entrada))
    elementos = datos["elementos"]
    borrar, revisar = duplicados(elementos)
    ids_borrar = {b["id"] for b in borrar}

    cat = {e["id"]: categoria(e) for e in elementos}
    # Si la copia que se queda estaba archivada y la que se borra no, hereda su carpeta.
    for b in borrar:
        if cat[b["queda"]] in ("papelera", "proxmox") and cat[b["id"]] not in ("papelera", "proxmox"):
            cat[b["queda"]] = cat[b["id"]]

    mover = {}
    destino = Counter()
    for e in elementos:
        if e["id"] in ids_borrar:
            continue
        nueva = C[cat[e["id"]]]
        destino[nueva] += 1
        if nueva != e.get("carpeta"):
            mover[e["id"]] = nueva

    # Contraseñas compartidas entre sitios distintos (no máquinas de casa): a cambiar.
    reusos = defaultdict(list)
    for e in elementos:
        if e.get("pw_reutilizada") and e["id"] not in ids_borrar:
            reusos[e["pw_reutilizada"]].append(e)
    compartidas = []
    for g, es in reusos.items():
        sitios = {(x.get("dominios") or [x.get("nombre")])[0] for x in es}
        if len(sitios) > 1:
            compartidas.append({"grupo": g, "longitud": es[0].get("pw_longitud"),
                                "entradas": [{"id": x["id"], "nombre": x.get("nombre"),
                                              "sitio": (x.get("dominios") or [None])[0]} for x in es]})
    compartidas.sort(key=lambda c: -len(c["entradas"]))

    plan = {"mover": mover, "borrar": borrar, "revisar": revisar, "compartidas": compartidas}
    json.dump(plan, open(salida, "w"), ensure_ascii=False, indent=1)

    print(f"{len(elementos)} entradas: {len(mover)} cambian de carpeta, {len(borrar)} duplicados a la papelera, "
          f"{len(revisar)} posibles duplicados para revisar a mano.\n")
    print("Estructura nueva:")
    for carpeta in sorted(destino):
        print(f"  {destino[carpeta]:4d}  {carpeta}")
    print(f"\nContraseñas compartidas entre sitios distintos: {len(compartidas)} grupos, "
          f"{sum(len(c['entradas']) for c in compartidas)} entradas")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
