#!/usr/bin/env python3
"""Inventario de la bóveda SIN secretos, para poder ordenarla.

Necesita BW_SESSION (bóveda desbloqueada). Escribe JSON en la ruta del
argumento. Por cada elemento sale: id, nombre, tipo, carpeta u organización y
colecciones, usuario, URLs, fechas, si tiene TOTP o passkey, los NOMBRES de los
campos propios, cuántos adjuntos tiene y cuánto ocupan las notas.

Nunca salen contraseñas, notas, valores de campos, TOTP, tarjetas, identidades
ni claves. De la contraseña solo sale su longitud, qué tipos de caracteres
lleva y un "grupo de reutilización": una huella HMAC con una clave aleatoria
que se tira al acabar. Así se ve qué entradas comparten contraseña sin poder
deducirla ni compararla entre ejecuciones.
"""
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
from collections import Counter
from urllib.parse import urlparse

TIPOS = {1: "login", 2: "nota", 3: "tarjeta", 4: "identidad", 5: "ssh"}


def bw_json(*args):
    return json.loads(subprocess.run(["bw", *args], capture_output=True, check=True).stdout)


def clases(pw):
    return "".join(c for c, ok in (
        ("a", any(ch.islower() for ch in pw)),
        ("A", any(ch.isupper() for ch in pw)),
        ("9", any(ch.isdigit() for ch in pw)),
        ("#", any(not ch.isalnum() for ch in pw)),
    ) if ok)


def dominio(uri):
    u = uri if "://" in uri else "https://" + uri
    try:
        return (urlparse(u).hostname or uri).removeprefix("www.")
    except ValueError:
        return uri


def main(salida):
    items = bw_json("list", "items")
    carpetas = {f["id"]: f["name"] for f in bw_json("list", "folders") if f["id"]}
    colecciones = {c["id"]: c["name"] for c in bw_json("list", "collections")}
    orgs = {o["id"]: o["name"] for o in bw_json("list", "organizations")}

    clave = secrets.token_bytes(32)
    huellas = {}
    filas = []
    for it in items:
        login = it.get("login") or {}
        pw = login.get("password") or ""
        if pw:
            huellas[it["id"]] = hmac.new(clave, pw.encode(), hashlib.sha256).hexdigest()[:10]
        uris = [u["uri"] for u in login.get("uris") or [] if u.get("uri")]
        filas.append({
            "id": it["id"],
            "nombre": it.get("name"),
            "tipo": TIPOS.get(it.get("type"), it.get("type")),
            "carpeta": carpetas.get(it.get("folderId")),
            "organizacion": orgs.get(it.get("organizationId")),
            "colecciones": [colecciones.get(c, c) for c in it.get("collectionIds") or []],
            "usuario": login.get("username"),
            "urls": uris,
            "dominios": sorted({dominio(u) for u in uris}),
            "pw_longitud": len(pw) or None,
            "pw_clases": clases(pw) if pw else None,
            "pw_cambiada": login.get("passwordRevisionDate"),
            "totp": bool(login.get("totp")),
            "passkey": bool(login.get("fido2Credentials")),
            "campos": [f.get("name") for f in it.get("fields") or []],
            "adjuntos": len(it.get("attachments") or []),
            "notas_caracteres": len(it.get("notes") or ""),
            "favorito": bool(it.get("favorite")),
            "creado": it.get("creationDate"),
            "modificado": it.get("revisionDate"),
        })
    del clave

    repetidas = Counter(huellas.values())
    grupos = {h: f"R{n}" for n, h in enumerate(sorted(h for h, c in repetidas.items() if c > 1), 1)}
    for f in filas:
        f["pw_reutilizada"] = grupos.get(huellas.get(f["id"]))

    datos = {
        "carpetas": sorted(carpetas.values()),
        "organizaciones": sorted(orgs.values()),
        "colecciones": sorted(colecciones.values()),
        "elementos": filas,
    }
    fd = os.open(salida, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    print(f"{len(filas)} elementos, {len(grupos)} contraseñas repetidas -> {salida}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not os.environ.get("BW_SESSION"):
        sys.exit(__doc__)
    main(sys.argv[1])
