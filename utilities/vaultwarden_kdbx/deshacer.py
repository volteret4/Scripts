#!/usr/bin/env python3
"""Deshace lo que hizo aplicar.py, a partir de su deshacer.json, mediante `bw serve`.

Uso: deshacer.py deshacer.json [--puerto N]
Saca de la papelera lo borrado, devuelve cada elemento a su carpeta de antes
(recreándola si se borró) y borra las carpetas nuevas que queden vacías.
"""
import json
import sys

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aplicar  # noqa: E402
from aplicar import api, esperar  # noqa: E402


def main(ruta):
    d = json.load(open(ruta))
    esperar()
    api("POST", "/sync")
    carpetas = {f["name"]: f["id"] for f in api("GET", "/list/object/folders")["data"] if f["id"]}
    for b in d["borrados"]:
        api("POST", f"/restore/item/{b['id']}")
        d["movidos"][b["id"]] = b["carpeta"]
    print(f"recuperados de la papelera: {len(d['borrados'])}")
    for iid, nombre in d["movidos"].items():
        if nombre and nombre not in carpetas:
            carpetas[nombre] = api("POST", "/object/folder", {"name": nombre})["id"]
        it = api("GET", f"/object/item/{iid}")
        it["folderId"] = carpetas.get(nombre) if nombre else None
        api("PUT", f"/object/item/{iid}", it)
    print(f"devueltos a su carpeta: {len(d['movidos'])}")
    api("POST", "/sync")
    usadas = {it.get("folderId") for it in api("GET", "/list/object/items")["data"]}
    for fid in reversed(d["carpetas_creadas"]):
        if fid not in usadas:
            api("DELETE", f"/object/folder/{fid}")
    api("POST", "/sync")
    print("hecho")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--puerto" in args:
        k = args.index("--puerto")
        aplicar.PUERTO = int(args[k + 1])
        del args[k:k + 2]
    if len(args) != 1:
        sys.exit(__doc__)
    main(args[0])
