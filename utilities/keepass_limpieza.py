#!/home/huan/Scripts/python_venv/bin/python
"""Busca entradas duplicadas en una base KeePass y las aparta en una COPIA.

No toca la base original ni muestra contraseñas. Pide la contraseña maestra
por terminal y usa el archivo de clave (por defecto el .keyx junto a la base).

Agrupa por dominio normalizado + usuario:
  - Exactos (misma contraseña): se queda la entrada más completa; el resto va
    a _Duplicados/Exactos.
  - Mismo usuario con contraseñas distintas: se queda la modificada más
    recientemente; el resto va a _Duplicados/Contraseña antigua (revisar).
  - Mismo dominio con usuarios distintos: solo se avisa en el informe.

Uso:
  keepass_limpieza.py [base.kdbx] [--clave archivo.keyx] [--salida carpeta]
                      [--solo-informe]
"""
import argparse
import getpass
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from pykeepass import PyKeePass

BASE_DEF = Path("/mnt/windows/FTP/keepassxc/Database.kdbx")
SALIDA_DEF = Path.home() / "keepass_limpieza"
GRUPO_DUP = "_Duplicados"
SUB_EXACTOS = "Exactos"
SUB_ANTIGUA = "Contraseña antigua (revisar)"

# Sufijos de dos niveles habituales (co.uk, com.es...) para no quedarnos solo
# con "co.uk" al recortar el dominio.
SUFIJOS_2 = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.es", "org.es", "nom.es",
    "gob.es", "com.ar", "com.mx", "com.br", "com.au", "co.jp", "co.nz",
    "com.co", "com.pe", "com.cl", "co.in", "com.tr",
}


def dominio(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if url.startswith("androidapp://"):
        return url.lower()
    if "://" not in url:
        url = "http://" + url
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    if not host:
        return None
    partes = host.split(".")
    if len(partes) >= 3 and ".".join(partes[-2:]) in SUFIJOS_2:
        return ".".join(partes[-3:])
    if all(p.isdigit() for p in partes):  # IP
        return host
    return ".".join(partes[-2:])


def clave_grupo(e) -> tuple[str, str]:
    dom = dominio(e.url)
    if dom is None:
        dom = "[sin URL] " + (e.title or "").strip().lower()
    return dom, (e.username or "").strip().lower()


def completitud(e) -> tuple:
    """Cuanto mayor, más información tiene la entrada."""
    return (
        bool(e.otp) or "otp" in e.custom_properties or "TOTP Seed" in e.custom_properties,
        len(e.attachments),
        len(e.custom_properties),
        len(e.notes or ""),
        bool(e.url),
        e.mtime,
    )


def extras(e) -> list[str]:
    r = []
    if e.otp or "otp" in e.custom_properties or "TOTP Seed" in e.custom_properties:
        r.append("TOTP")
    if e.notes:
        r.append("notas")
    if e.attachments:
        r.append(f"{len(e.attachments)} adjunto(s)")
    if e.custom_properties:
        r.append(f"{len(e.custom_properties)} campo(s) extra")
    return r


def ruta(e) -> str:
    return "/".join(e.group.path or []) or "(raíz)"


def fecha(e) -> str:
    return e.mtime.astimezone().strftime("%Y-%m-%d") if e.mtime else "?"


def describe(e) -> str:
    ex = extras(e)
    return (f"`{e.title or '(sin título)'}` — {ruta(e)} — usuario `{e.username or ''}`"
            f" — modificada {fecha(e)}" + (f" — {', '.join(ex)}" if ex else ""))


def en_grupo(e, g) -> bool:
    p = e.group
    while p is not None:
        if g is not None and p.uuid == g.uuid:
            return True
        p = p.parentgroup
    return False


def analizar(kp):
    papelera = kp.recyclebin_group
    dup_previo = kp.find_groups(name=GRUPO_DUP, first=True)
    activas, en_papelera = [], []
    for e in kp.entries:
        if dup_previo is not None and en_grupo(e, dup_previo):
            continue
        (en_papelera if papelera is not None and en_grupo(e, papelera) else activas).append(e)

    grupos = defaultdict(list)
    for e in activas:
        grupos[clave_grupo(e)].append(e)

    exactos, antiguas, avisos_perdida = [], [], []
    for clave, ents in grupos.items():
        if len(ents) < 2:
            continue
        por_pass = defaultdict(list)
        for e in ents:
            por_pass[e.password or ""].append(e)
        # Dentro de cada contraseña, la más completa se queda.
        supervivientes = []
        for lista in por_pass.values():
            lista.sort(key=completitud, reverse=True)
            buena = lista[0]
            supervivientes.append(buena)
            for otra in lista[1:]:
                perdidos = [x for x in extras(otra) if x not in extras(buena)]
                exactos.append((clave, buena, otra))
                if perdidos:
                    avisos_perdida.append((otra, buena, perdidos))
        # Entre contraseñas distintas, gana la modificada más tarde.
        if len(supervivientes) > 1:
            supervivientes.sort(key=lambda e: e.mtime, reverse=True)
            buena = supervivientes[0]
            for otra in supervivientes[1:]:
                antiguas.append((clave, buena, otra))
                perdidos = [x for x in extras(otra) if x not in extras(buena)]
                if perdidos:
                    avisos_perdida.append((otra, buena, perdidos))

    # Mismo dominio con usuarios distintos (solo aviso).
    por_dom = defaultdict(set)
    for (dom, usu) in grupos:
        if not dom.startswith("[sin URL]"):
            por_dom[dom].add(usu)
    multiusuario = {d: sorted(u) for d, u in por_dom.items() if len(u) > 1}

    vacias = [e for e in activas if not (e.password or "")]
    sin_nada = [e for e in activas if not e.url and not e.username]
    return dict(activas=activas, en_papelera=en_papelera, exactos=exactos,
                antiguas=antiguas, avisos_perdida=avisos_perdida,
                multiusuario=multiusuario, vacias=vacias, sin_nada=sin_nada)


def informe(r, base: Path, copia: Path | None) -> str:
    L = [f"# Limpieza de {base.name} — {datetime.now():%Y-%m-%d %H:%M}", ""]
    L += [f"- Entradas activas: {len(r['activas'])}",
          f"- Duplicados exactos apartados: {len(r['exactos'])}",
          f"- Contraseña antigua apartadas (revisar): {len(r['antiguas'])}",
          f"- Dominios con varios usuarios (solo aviso): {len(r['multiusuario'])}",
          f"- En la papelera: {len(r['en_papelera'])}",
          f"- Sin contraseña: {len(r['vacias'])}",
          f"- Sin URL ni usuario: {len(r['sin_nada'])}", ""]
    L.append(f"Copia con los cambios: `{copia}`" if copia else
             "Modo solo informe: no se ha escrito ninguna copia.")
    L.append("")

    if r["avisos_perdida"]:
        L += ["## ⚠ Apartadas con datos que la que se queda no tiene", "",
              "Copia esos datos a mano antes de borrar la apartada.", ""]
        for otra, buena, perd in r["avisos_perdida"]:
            L.append(f"- {', '.join(perd)}: apartada {describe(otra)}  \n  se queda {describe(buena)}")
        L.append("")

    def seccion(titulo, items, nota):
        L.extend([f"## {titulo}", "", nota, ""])
        actual = None
        for clave, buena, otra in sorted(items, key=lambda x: x[0]):
            if clave != actual:
                actual = clave
                L.append(f"### {clave[0]} · `{clave[1] or '(sin usuario)'}`")
                L.append(f"- se queda: {describe(buena)}")
            L.append(f"- apartada: {describe(otra)}")
        L.append("")

    seccion(f"Duplicados exactos → {GRUPO_DUP}/{SUB_EXACTOS}", r["exactos"],
            "Misma contraseña: se queda la entrada con más datos.")
    seccion(f"Contraseñas distintas → {GRUPO_DUP}/{SUB_ANTIGUA}", r["antiguas"],
            "Mismo sitio y usuario: se queda la modificada más tarde. Comprueba "
            "que la que se queda es la buena (entrando en la web si hace falta).")

    L += ["## Mismo dominio con varios usuarios (no se toca)", ""]
    for d, us in sorted(r["multiusuario"].items()):
        L.append(f"- {d}: " + ", ".join(f"`{u or '(sin usuario)'}`" for u in us))
    L.append("")
    for titulo, lista in (("En la papelera (no se exportan si vacías la papelera)", r["en_papelera"]),
                          ("Sin contraseña", r["vacias"]),
                          ("Sin URL ni usuario", r["sin_nada"])):
        L += [f"## {titulo}", ""] + [f"- {describe(e)}" for e in lista] + [""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", nargs="?", type=Path, default=BASE_DEF)
    ap.add_argument("--clave", type=Path, help="archivo de clave (por defecto el .keyx junto a la base)")
    ap.add_argument("--salida", type=Path, default=SALIDA_DEF)
    ap.add_argument("--solo-informe", action="store_true")
    a = ap.parse_args()

    base = a.base.resolve()
    clave = a.clave or base.with_suffix(".keyx")
    if not clave.exists():
        clave = None
        print("Sin archivo de clave: se usará solo la contraseña.", file=sys.stderr)
    a.salida.mkdir(parents=True, exist_ok=True, mode=0o700)
    sello = datetime.now().strftime("%Y%m%d-%H%M%S")

    password = getpass.getpass(f"Contraseña maestra de {base.name}: ")
    copia = None
    if a.solo_informe:
        kp = PyKeePass(str(base), password=password, keyfile=str(clave) if clave else None)
    else:
        copia = a.salida / f"{base.stem}.limpia-{sello}.kdbx"
        shutil.copy2(base, copia)
        copia.chmod(0o600)
        kp = PyKeePass(str(copia), password=password, keyfile=str(clave) if clave else None)
    del password

    r = analizar(kp)
    texto = informe(r, base, copia)  # antes de mover, con las carpetas originales
    if copia:
        g = kp.find_groups(name=GRUPO_DUP, first=True) or kp.add_group(kp.root_group, GRUPO_DUP)
        subs = {}
        for nombre in (SUB_EXACTOS, SUB_ANTIGUA):
            subs[nombre] = (kp.find_groups(name=nombre, group=g, first=True)
                            or kp.add_group(g, nombre))
        for _, _, e in r["exactos"]:
            kp.move_entry(e, subs[SUB_EXACTOS])
        for _, _, e in r["antiguas"]:
            kp.move_entry(e, subs[SUB_ANTIGUA])
        kp.save()

    rep = a.salida / f"informe-{sello}.md"
    rep.write_text(texto, encoding="utf-8")
    rep.chmod(0o600)
    print(f"Exactos apartados: {len(r['exactos'])} · contraseña antigua: {len(r['antiguas'])}"
          f" · avisos de datos que se perderían: {len(r['avisos_perdida'])}")
    if copia:
        print(f"Copia: {copia}")
    print(f"Informe: {rep}")


if __name__ == "__main__":
    main()
