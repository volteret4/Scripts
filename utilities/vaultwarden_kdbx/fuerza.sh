#!/usr/bin/env bash
# Comprueba la fuerza de una contraseña en local (zxcvbn, sin red). La pide con
# pedir-secreto y enseña el resultado en un diálogo: no sale por la terminal.
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
pw="$(PEDIR_SECRETO_TITULO="Fuerza de contraseña" PEDIR_SECRETO_TEXTO="<b>Comprobar fuerza</b> (en local, sin red)\n\nEscribe la contraseña o frase:" "$HOME/.local/bin/pedir-secreto")" || exit 0
res="$(PW="$pw" "$DIR/.venv/bin/python" -I -c '
import os, math
from zxcvbn import zxcvbn
r = zxcvbn(os.environ["PW"])
g = float(r["guesses"])
bits = math.log2(g) if g > 0 else 0
# Ataque sin conexión contra el kdbx/bóveda con Argon2: unos 10 000 intentos/s con buen hardware.
seg = g / 2 / 1e4
anios = seg / 3.15e7
t = f"{anios:.1e} años" if anios >= 1 else f"{seg/86400:.1f} días"
nota = ["muy débil", "débil", "regular", "buena", "muy buena"][r["score"]]
pat = ", ".join(sorted({m["pattern"] for m in r["sequence"]}))
fb = r["feedback"]
avisos = " ".join([fb.get("warning") or ""] + fb.get("suggestions", [])).strip()
print(f"<b>{nota}</b> (zxcvbn {r[\"score\"]}/4)\n\n≈ {bits:.0f} bits\nfuerza bruta con Argon2 a 10 000/s: {t}\n\npatrones vistos: {pat}\n\n<i>{avisos}</i>")
')"
unset pw
yad --title="Fuerza de contraseña" --text="$res" --text-align=center --center --on-top --borders=20 --width=520 --button="Cerrar:0" 2>/dev/null || true
