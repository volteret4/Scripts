#!/usr/bin/env python3
"""Fuerza de la contraseña de la variable PW (zxcvbn, en local). Saca el texto para yad."""
import html
import math
import os

from zxcvbn import zxcvbn

r = zxcvbn(os.environ["PW"])
g = float(r["guesses"])
bits = math.log2(g) if g > 0 else 0
# Ataque sin conexión contra el kdbx/bóveda con Argon2: unos 10 000 intentos/s con buen hardware.
seg = g / 2 / 1e4
anios = seg / 3.15e7
tiempo = f"{anios:.1e} años" if anios >= 1 else f"{seg / 86400:.1f} días"
puntos = r["score"]
nota = ["muy débil", "débil", "regular", "buena", "muy buena"][puntos]
patrones = ", ".join(sorted({m["pattern"] for m in r["sequence"]}))
fb = r["feedback"]
avisos = " ".join([fb.get("warning") or ""] + fb.get("suggestions", [])).strip()
print(
    f"<b>{nota}</b> (zxcvbn {puntos}/4)\n\n"
    f"≈ {bits:.0f} bits\n"
    f"fuerza bruta con Argon2 a 10 000/s: {tiempo}\n\n"
    f"patrones vistos: {html.escape(patrones)}\n\n"
    f"<i>{html.escape(avisos)}</i>\n\n"
    "<small>Ojo: zxcvbn no conoce frases españolas famosas;\n"
    "si es una cita, canción o refrán, es débil diga lo que diga.</small>"
)
