#!/usr/bin/env python3
"""Vuelca la bóveda de Vaultwarden (con `bw`, ya desbloqueado) a un .kdbx.

Variables de entorno:
  BW_SESSION     sesión de `bw unlock --raw`
  KDBX_PASSWORD  contraseña del .kdbx
Argumentos: salida.kdbx keyfile

Carpetas personales -> grupos; elementos de la organización ->
"Organización <nombre>/<colección>". Logins con usuario, contraseña, URLs
(las extra como KP2A_URL_n, que KeePassXC y KeePassDX entienden), TOTP en el
campo `otp`, campos propios, historial de contraseñas y adjuntos.
"""
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from urllib.parse import quote

from pykeepass import create_database, PyKeePass

RESERVADOS = {"title", "username", "password", "url", "notes", "otp", "tags", "iconid", "times", "history"}


def bw(*args, binario=False):
    r = subprocess.run(["bw", *args], capture_output=True, check=True)
    return r.stdout if binario else r.stdout.decode()


def bw_json(*args):
    return json.loads(bw(*args))


def grupo(kp, padre, ruta, cache):
    """Crea (o reutiliza) grupos anidados a partir de "A/B/C"."""
    g = padre
    clave = ""
    for parte in [p for p in ruta.split("/") if p.strip()] or ["Sin nombre"]:
        clave += "/" + parte
        k = (id(padre), clave)
        if k not in cache:
            cache[k] = kp.add_group(g, parte.strip())
        g = cache[k]
    return g


def otp_uri(totp, nombre, usuario):
    t = totp.strip()
    if t.lower().startswith(("otpauth://", "steam://")):
        return t
    secreto = t.replace(" ", "").upper()
    etiqueta = quote(f"{nombre}:{usuario}" if usuario else nombre)
    return f"otpauth://totp/{etiqueta}?secret={secreto}&issuer={quote(nombre)}"


class Campos:
    """Añade campos propios sin chocar con los reservados ni repetir nombre."""

    def __init__(self, entrada):
        self.e = entrada
        self.usados = set()

    def add(self, nombre, valor, protegido=False):
        if valor is None or valor == "":
            return
        nombre = (nombre or "Campo").strip() or "Campo"
        base, n = nombre, 2
        while nombre.lower() in RESERVADOS or nombre.lower() in self.usados:
            nombre = f"{base} ({n})"
            n += 1
        self.usados.add(nombre.lower())
        self.e.set_custom_property(nombre, str(valor), protect=protegido)


def volcar(salida, keyfile, password):
    hoy = date.today().isoformat()
    items = bw_json("list", "items")
    carpetas = {f["id"]: f["name"] for f in bw_json("list", "folders") if f["id"]}
    colecciones = {c["id"]: c["name"] for c in bw_json("list", "collections")}
    orgs = {o["id"]: o["name"] for o in bw_json("list", "organizations")}

    tmp = Path(salida).with_suffix(".tmp.kdbx")
    kp = create_database(str(tmp), password=password, keyfile=keyfile)
    kp.root_group.name = f"Vaultwarden {hoy}"
    # Argon2 más caro que el de serie (64 MiB, 14 pasadas): la contraseña es una
    # frase, así que cada intento de fuerza bruta debe costar. Abre en ~0,5 s en el
    # PC y en unos segundos en el móvil.
    kdf = kp.kdbx.header.value.dynamic_header.kdf_parameters.data.dict
    kdf["M"].value, kdf["I"].value, kdf["P"].value = 256 * 1024 * 1024, 10, 4
    cache = {}
    total = adjuntos = 0
    sin_passkey = []

    with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as td:
        for it in items:
            if it.get("organizationId"):
                org = orgs.get(it["organizationId"], "Organización")
                cols = [colecciones.get(c, "?") for c in it.get("collectionIds") or []]
                ruta = f"Organización {org}/{cols[0] if cols else 'Sin colección'}"
            else:
                ruta = carpetas.get(it.get("folderId"), "Sin carpeta")
            g = grupo(kp, kp.root_group, ruta, cache)

            nombre = it.get("name") or "(sin nombre)"
            login = it.get("login") or {}
            tipo = it.get("type")
            usuario = login.get("username") or ""
            clave = login.get("password") or ""
            uris = [u.get("uri") for u in login.get("uris") or [] if u.get("uri")]

            if tipo == 3:  # tarjeta
                c = it.get("card") or {}
                usuario, clave = c.get("cardholderName") or "", c.get("number") or ""
            e = kp.add_entry(g, nombre, usuario, clave,
                             url=uris[0] if uris else None,
                             notes=it.get("notes") or None,
                             force_creation=True)
            f = Campos(e)
            for i, u in enumerate(uris[1:], 1):
                f.add(f"KP2A_URL_{i}", u)
            if login.get("totp"):
                e.otp = otp_uri(login["totp"], nombre, usuario)
            if login.get("fido2Credentials"):
                sin_passkey.append(nombre)
                f.add("Aviso", "En Vaultwarden tenía una passkey, que no se puede exportar.")

            if tipo == 3:
                c = it.get("card") or {}
                f.add("Marca", c.get("brand"))
                f.add("Caducidad", "/".join(x for x in (c.get("expMonth"), c.get("expYear")) if x))
                f.add("CVV", c.get("code"), True)
            elif tipo == 4:  # identidad
                for k, v in (it.get("identity") or {}).items():
                    f.add(k, v, k in ("ssn", "passportNumber", "licenseNumber"))
            elif tipo == 5:  # clave ssh
                s = it.get("sshKey") or {}
                f.add("Clave privada", s.get("privateKey"), True)
                f.add("Clave pública", s.get("publicKey"))
                f.add("Huella", s.get("keyFingerprint"))

            for campo in it.get("fields") or []:
                if campo.get("type") == 3:  # enlazado a otro campo: no tiene valor propio
                    continue
                f.add(campo.get("name"), campo.get("value"), campo.get("type") == 1)

            hist = it.get("passwordHistory") or []
            if hist:
                f.add("Historial de contraseñas",
                      "\n".join(f"{h.get('lastUsedDate', '')[:10]}  {h.get('password', '')}" for h in hist),
                      True)
            if it.get("favorite"):
                e.tags = ["favorito"]

            for a in it.get("attachments") or []:
                destino = Path(td) / a["id"]
                bw("get", "attachment", a["id"], "--itemid", it["id"], "--output", str(destino))
                bid = kp.add_binary(destino.read_bytes(), protected=True)
                e.add_attachment(bid, a.get("fileName") or a["id"])
                destino.unlink()
                adjuntos += 1
            total += 1

        kp.save()

    # Comprobar que se abre con contraseña + key antes de darla por buena.
    comprobada = PyKeePass(str(tmp), password=password, keyfile=keyfile)
    n = len(comprobada.entries)
    if n != total:
        raise SystemExit(f"La copia tiene {n} entradas y debería tener {total}")
    os.replace(tmp, salida)
    os.chmod(salida, 0o600)
    print(json.dumps({"entradas": total, "adjuntos": adjuntos, "sin_passkey": sin_passkey}))


if __name__ == "__main__":
    if len(sys.argv) != 3 or not os.environ.get("BW_SESSION") or not os.environ.get("KDBX_PASSWORD"):
        sys.exit(__doc__)
    volcar(sys.argv[1], sys.argv[2], os.environ["KDBX_PASSWORD"])
