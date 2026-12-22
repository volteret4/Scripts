#!/usr/bin/env python3
"""Crea Personal.kdbx (solo local) con las entradas de sudo, SSH y GPG de Database.kdbx.

Database.kdbx no se modifica: solo se lee. Se copian grupos, campos, campos propios
(protegidos o no), etiquetas, iconos, caducidad y adjuntos (incluido KeeAgent.settings,
para que el agente SSH de KeePassXC cargue las claves desde la base nueva).

Uso: crear_personal.py [--origen Database.kdbx] [--keyfile Database.keyx] [--destino Personal.kdbx]
"""
import argparse
import getpass
import os
import re
import shutil
import sys
from pathlib import Path

import pykeepass
from pykeepass import PyKeePass
from pykeepass.exceptions import CredentialsError

ORIGEN = "/mnt/windows/FTP/keepassxc/Database.kdbx"
DESTINO = str(Path.home() / ".local/share/keepassxc/Personal.kdbx")
# Pistas para proponer entradas; luego se eligen a mano.
PATRON = re.compile(r"sudo|root|ssh|gpg|pgp|gnupg|\bage\b|chezmoi|luks|keyx|yubikey|clave privada|"
                    r"id_(rsa|ed25519|ecdsa)", re.I)
ADJUNTO_CLAVE = re.compile(r"keeagent\.settings|^id_|\.(pem|key|ppk|asc|gpg|pub)$", re.I)


def ruta(e):
    return "/".join(e.group.path) if e.group and e.group.path else ""


def candidata(e):
    if any(ADJUNTO_CLAVE.search(a.filename or "") for a in e.attachments):
        return True
    texto = " ".join(filter(None, [e.title, e.username, ruta(e), *(e.tags or [])]))
    return bool(PATRON.search(texto))


def linea(i, e):
    adj = ",".join(a.filename for a in e.attachments)
    agente = " [SSH]" if any(a.filename == "KeeAgent.settings" for a in e.attachments) else ""
    return f"{i:3}  {ruta(e) + '/' if ruta(e) else ''}{e.title or '(sin título)'}" \
           f"{'  · ' + e.username if e.username else ''}{agente}{'  📎 ' + adj if adj else ''}"


def elegir(kp):
    papelera = kp.recyclebin_group
    vivas = [e for e in kp.entries
             if not (papelera and e.group and e.group.path[:len(papelera.path)] == papelera.path)]
    elegidas = [e for e in vivas if candidata(e)]
    while True:
        print("\nEntradas que se copiarán:")
        for i, e in enumerate(elegidas, 1):
            print(linea(i, e))
        print("\nEnter = seguir · números = quitar (ej. 3 7) · b texto = buscar y añadir · q = salir")
        r = input("> ").strip()
        if not r:
            return elegidas
        if r == "q":
            sys.exit("Cancelado, no se ha creado nada.")
        if r.startswith("b "):
            t = r[2:].lower()
            res = [e for e in vivas if e not in elegidas and t in " ".join(
                filter(None, [e.title, e.username, e.url, ruta(e)])).lower()]
            if not res:
                print("  nada")
                continue
            for i, e in enumerate(res, 1):
                print(linea(i, e))
            s = input("números a añadir (Enter = ninguno, t = todos): ").strip()
            nums = range(1, len(res) + 1) if s == "t" else [int(x) for x in s.split() if x.isdigit()]
            elegidas += [res[n - 1] for n in nums if 1 <= n <= len(res)]
            continue
        quitar = {int(x) for x in r.split() if x.isdigit()}
        elegidas = [e for i, e in enumerate(elegidas, 1) if i not in quitar]


def grupo_destino(kp, path):
    g = kp.root_group
    for nombre in path:
        sub = next((x for x in g.subgroups if x.name == nombre), None)
        g = sub or kp.add_group(g, nombre)
    return g


def copiar(dst, e):
    g = grupo_destino(dst, e.group.path if e.group and e.group.path else [])
    n = dst.add_entry(g, e.title or "(sin título)", e.username or "", e.password or "",
                      url=e.url, notes=e.notes, tags=e.tags, otp=e.otp,
                      force_creation=True)
    if e.icon:
        n.icon = e.icon
    if e.expires:
        n.expires = True
        n.expiry_time = e.expiry_time
    for k in e.custom_properties:
        if k == "otp":
            continue
        n.set_custom_property(k, e.get_custom_property(k) or "",
                              protect=e.is_custom_property_protected(k))
    for a in e.attachments:
        bid = dst.add_binary(a.data, protected=True)
        n.add_attachment(bid, a.filename)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", default=ORIGEN)
    ap.add_argument("--keyfile", help="por defecto, el .keyx junto al origen")
    ap.add_argument("--destino", default=DESTINO)
    a = ap.parse_args()
    keyfile = a.keyfile or str(Path(a.origen).with_suffix(".keyx"))
    destino = Path(a.destino)
    if destino.exists():
        sys.exit(f"{destino} ya existe; bórralo o usa --destino")

    for intento in range(3):
        try:
            src = PyKeePass(a.origen, password=getpass.getpass(f"Contraseña de {a.origen}: "), keyfile=keyfile)
            break
        except CredentialsError:
            print("  contraseña incorrecta (o el .keyx no es el de esa base)")
    else:
        sys.exit("Tres intentos fallidos; no se ha creado nada.")
    elegidas = elegir(src)
    if not elegidas:
        sys.exit("Ninguna entrada elegida.")

    while True:
        pw = getpass.getpass(f"Contraseña NUEVA para {destino.name}: ")
        if len(pw) < 8:
            print("  al menos 8 caracteres")
        elif pw != getpass.getpass("Repítela: "):
            print("  no coinciden")
        else:
            break

    destino.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(destino.parent, 0o700)
    key_local = destino.with_suffix(".keyx")   # copia local: no depende de que /mnt/windows esté montado
    if not key_local.exists():
        shutil.copy2(keyfile, key_local)
        os.chmod(key_local, 0o600)

    tmp = destino.with_name(destino.name + ".tmp")
    tmp.unlink(missing_ok=True)
    dst = pykeepass.create_database(str(tmp), password=pw, keyfile=str(key_local))
    dst.root_group.name = "Personal"
    for e in elegidas:
        copiar(dst, e)
    dst.save()

    comprobada = PyKeePass(str(tmp), password=pw, keyfile=str(key_local))
    if len(comprobada.entries) != len(elegidas):
        sys.exit(f"La base nueva tiene {len(comprobada.entries)} entradas y debería tener {len(elegidas)}; queda en {tmp}")
    os.replace(tmp, destino)
    os.chmod(destino, 0o600)
    ssh = sum(any(x.filename == "KeeAgent.settings" for x in e.attachments) for e in elegidas)
    print(f"\nCreada {destino} ({len(elegidas)} entradas, {ssh} con clave SSH para el agente)")
    print(f"Se abre con la contraseña nueva + {key_local}")


if __name__ == "__main__":
    main()
