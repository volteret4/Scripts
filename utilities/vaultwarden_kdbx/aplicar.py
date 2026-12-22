#!/usr/bin/env python3
"""Aplica plan.json (de organizar.py) a Vaultwarden mediante `bw serve` en 127.0.0.1.

Uso: aplicar.py plan.json deshacer.json [--puerto N]
  - crea las carpetas nuevas,
  - mueve cada elemento a su carpeta (solo cambia folderId),
  - manda los duplicados a la papelera de Vaultwarden (se recuperan 30 días),
  - borra las carpetas antiguas que se queden vacías.
Antes de cada cambio apunta en deshacer.json cómo volver atrás
(deshacer.py lo aplica).
"""
import json
import sys
import time
import urllib.request

PUERTO = 8087


def api(metodo, ruta, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{PUERTO}{ruta}", data=datos, method=metodo,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.loads(r.read() or b"{}")
    if not res.get("success", True):
        raise RuntimeError(f"{metodo} {ruta}: {res.get('message')}")
    return res.get("data")


def esperar():
    for _ in range(60):
        try:
            api("GET", "/status")
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("bw serve no responde")


def main(plan_ruta, deshacer_ruta):
    plan = json.load(open(plan_ruta))
    esperar()
    api("POST", "/sync")
    carpetas = {f["name"]: f["id"] for f in api("GET", "/list/object/folders")["data"] if f["id"]}
    nombres_antes = set(carpetas)
    nombre_de = {v: k for k, v in carpetas.items()}
    deshacer = {"carpetas_creadas": [], "movidos": {}, "borrados": [], "carpetas_borradas": []}

    def guardar():
        json.dump(deshacer, open(deshacer_ruta, "w"), ensure_ascii=False, indent=1)

    # Carpetas nuevas (y sus padres, para que el árbol se vea en todas las apps).
    necesarias = set()
    for c in set(plan["mover"].values()):
        partes = c.split("/")
        for i in range(1, len(partes) + 1):
            necesarias.add("/".join(partes[:i]))
    for nombre in sorted(necesarias - set(carpetas)):
        f = api("POST", "/object/folder", {"name": nombre})
        carpetas[nombre] = f["id"]
        deshacer["carpetas_creadas"].append(f["id"])
    guardar()
    print(f"carpetas creadas: {len(deshacer['carpetas_creadas'])}")

    hechos = fallos = 0
    for i, (iid, destino) in enumerate(plan["mover"].items(), 1):
        try:
            it = api("GET", f"/object/item/{iid}")
            nuevo = carpetas[destino]
            if it.get("folderId") != nuevo:
                deshacer["movidos"][iid] = nombre_de.get(it.get("folderId"))
                it["folderId"] = nuevo
                api("PUT", f"/object/item/{iid}", it)
                hechos += 1
        except Exception as e:  # sigue con el resto; se informa al final
            fallos += 1
            print(f"  fallo al mover {iid}: {e}", file=sys.stderr)
        if i % 50 == 0:
            guardar()
            print(f"  movidos {i}/{len(plan['mover'])}")
    guardar()
    print(f"movidos: {hechos}, fallos: {fallos}")

    borrados = 0
    for b in plan["borrar"]:
        try:
            it = api("GET", f"/object/item/{b['id']}")
            api("DELETE", f"/object/item/{b['id']}")
            deshacer["borrados"].append({"id": b["id"], "carpeta": nombre_de.get(it.get("folderId"))})
            borrados += 1
        except Exception as e:
            fallos += 1
            print(f"  fallo al borrar {b['id']} ({b.get('nombre')}): {e}", file=sys.stderr)
    guardar()
    print(f"a la papelera: {borrados}")

    # Carpetas antiguas vacías, de las más hondas a las de arriba.
    api("POST", "/sync")
    usadas = {it.get("folderId") for it in api("GET", "/list/object/items")["data"]}
    viejas = sorted(nombres_antes - necesarias, key=lambda n: -n.count("/"))
    for nombre in viejas:
        fid = carpetas[nombre]
        hijas = [n for n in carpetas if n.startswith(nombre + "/") and n in carpetas]
        if fid in usadas or hijas:
            continue
        api("DELETE", f"/object/folder/{fid}")
        deshacer["carpetas_borradas"].append(nombre)
        del carpetas[nombre]
    guardar()
    print(f"carpetas antiguas borradas: {len(deshacer['carpetas_borradas'])}")
    api("POST", "/sync")
    if fallos:
        sys.exit(f"{fallos} fallos: revisa la salida")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--puerto" in args:
        k = args.index("--puerto")
        PUERTO = int(args[k + 1])
        del args[k:k + 2]
    if len(args) != 2:
        sys.exit(__doc__)
    main(*args)
