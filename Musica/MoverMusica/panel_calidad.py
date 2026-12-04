"""Panel «Calidad y versiones» del diálogo de mover_mix_playerctl.py.

Enseña la canción que se va a copiar y cada coincidencia que ya hay en Mix con su
formato, duración y volumen, si es la misma grabación (hash del audio) u otra versión, y
los problemas del fichero (roto, cortado, FLAC falso). Cada fila se puede escuchar.
Si la canción tiene problemas se copia igual, pero hay botones para buscar otra copia
(Orpheus, Nicotine+, spotyloader) y para apuntarla en la lista de pendientes que lee
revisar_calidad_mix.py.

Todo se analiza en segundo plano: el diálogo no espera, y las teclas siguen siendo de
las carpetas (los botones de este panel no cogen el foco).
"""
import html
import json
import os
import subprocess
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from PyQt6.QtCore import QObject, QProcess, Qt, pyqtSignal
from PyQt6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

import calidad_audio as ca

PENDIENTES = os.path.expanduser("~/.local/share/mover_mix/buscar_mejor_version.json")
COLOR = {'error': '#f7768e', 'cortada': '#f7768e', 'transcode': '#ff9e64', 'calidad': '#e0af68'}


# ── búsquedas y lista de pendientes ───────────────────────────────────────────

def _texto_busqueda(artist, title):
    return f"{artist} {title}".strip()


def buscar_orpheus(artist, title):
    """Búsqueda de Orpheus por artista y por nombre de fichero dentro de los torrents."""
    q = urllib.parse.urlencode({'artistname': artist or '', 'filelist': title or '', 'order_by': 'seeders'})
    subprocess.Popen(['xdg-open', f"https://orpheus.network/torrents.php?{q}"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _portapapeles(texto):
    QApplication.clipboard().setText(texto)
    # Por si el diálogo se cierra antes de pegar: también a la selección de X
    try:
        subprocess.run(['xclip', '-selection', 'clipboard'], input=texto.encode(), timeout=3)
    except (OSError, subprocess.SubprocessError):
        pass


def buscar_nicotine(artist, title):
    """Nicotine+ no acepta búsquedas desde fuera: se copia el texto y se abre (o se trae) la ventana."""
    _portapapeles(_texto_busqueda(artist, title))
    subprocess.Popen(['nicotine'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def buscar_spotyloader(artist, title):
    """spotyloader no tiene búsqueda por URL: se copia el texto para su pestaña «Search»."""
    _portapapeles(_texto_busqueda(artist, title))
    subprocess.Popen(['xdg-open', "https://spotyloader.com/"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def leer_pendientes():
    try:
        with open(PENDIENTES) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


def apuntar_pendiente(artist, title, album, path, motivos):
    """Añade (o actualiza) la canción en la lista de «buscar mejor versión»."""
    items = leer_pendientes()
    key = (artist.casefold(), title.casefold())
    items = [i for i in items if (i.get('artist', '').casefold(), i.get('title', '').casefold()) != key]
    items.append({'artist': artist, 'title': title, 'album': album, 'path': path, 'motivos': motivos,
                  'fecha': time.strftime('%Y-%m-%d')})
    os.makedirs(os.path.dirname(PENDIENTES), exist_ok=True)
    with open(PENDIENTES, 'w') as fh:
        json.dump(items, fh, ensure_ascii=False, indent=1)


# ── reproductor de prueba ─────────────────────────────────────────────────────

class Escucha:
    """Un solo mpv a la vez. Pausa lo que esté sonando y lo reanuda al terminar el diálogo."""

    def __init__(self):
        self.proc = None
        self.boton = None
        self.pausados = []

    def _pausar_reproductores(self):
        if self.pausados:
            return
        try:
            players = subprocess.run(['playerctl', '-l'], capture_output=True, text=True, timeout=3).stdout.split()
            for p in players:
                st = subprocess.run(['playerctl', '-p', p, 'status'], capture_output=True, text=True,
                                    timeout=3).stdout.strip()
                if st == 'Playing':
                    subprocess.run(['playerctl', '-p', p, 'pause'], timeout=3)
                    self.pausados.append(p)
        except (OSError, subprocess.SubprocessError):
            pass

    def alternar(self, path, boton, inicio='30%'):
        mismo = self.boton is boton
        self.parar()
        if mismo:
            return
        self._pausar_reproductores()
        self.proc = QProcess()
        self.proc.finished.connect(lambda *_: self._terminado(boton))
        self.proc.start('mpv', ['--no-video', '--no-terminal', '--load-scripts=no', f'--start={inicio}', path])
        self.boton = boton
        boton.setText("■")

    def _terminado(self, boton):
        if self.boton is boton:
            boton.setText("▶")
            self.boton = None
            self.proc = None

    def parar(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc.waitForFinished(1000)
        if self.boton is not None:
            self.boton.setText("▶")
        self.proc = self.boton = None

    def cerrar(self):
        self.parar()
        for p in self.pausados:
            subprocess.run(['playerctl', '-p', p, 'play'], timeout=3)
        self.pausados = []


# ── panel ─────────────────────────────────────────────────────────────────────

class _Emisor(QObject):
    listo = pyqtSignal(str, object)


class PanelCalidad(QWidget):
    def __init__(self, track_info, duplicados, mix_root, parent=None):
        super().__init__(parent)
        self.track = track_info
        self.actual = track_info.get('path') or ''
        self.mix_root = mix_root.rstrip('/')
        self.datos = {}
        self.filas = {}
        self.escucha = Escucha()
        self.emisor = _Emisor()
        self.emisor.listo.connect(self._resultado)
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.setStyleSheet("background-color: transparent;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(4)

        self.cabecera = QLabel()
        self.cabecera.setStyleSheet("color: #e0af68; font-size: 14px; font-weight: bold;")
        lay.addWidget(self.cabecera)

        self.tabla_w = QWidget()
        self.tabla = QGridLayout(self.tabla_w)
        self.tabla.setContentsMargins(4, 2, 4, 2)
        self.tabla.setHorizontalSpacing(10)
        self.tabla.setVerticalSpacing(2)
        self.tabla.setColumnStretch(1, 1)
        self.tabla.setColumnStretch(2, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.tabla_w)
        self.scroll.setStyleSheet("QScrollArea { border: 1px solid #565f89; border-radius: 6px; }")
        lay.addWidget(self.scroll)

        # Avisos de la canción actual + búsquedas (siempre a mano)
        self.avisos = QLabel()
        self.avisos.setWordWrap(True)
        self.avisos.setTextFormat(Qt.TextFormat.RichText)
        self.avisos.setVisible(False)
        self.avisos.setStyleSheet("background-color: #3b2a33; border: 1px solid #f7768e; border-radius: 6px;"
                                  "padding: 4px 8px; font-size: 13px;")

        botones = QHBoxLayout()
        botones.addWidget(self.avisos, 1)
        self.buscar_label = QLabel("<span style='color:#565f89'>Buscar otra copia:</span>")
        botones.addWidget(self.buscar_label)
        a, t = track_info.get('artist', ''), track_info.get('title', '')
        for texto, fn, tip in (("Orpheus", buscar_orpheus, "Abre la búsqueda de Orpheus (artista + fichero)"),
                               ("Nicotine+", buscar_nicotine, "Copia «artista título» y abre Nicotine+: pégalo en Buscar"),
                               ("spotyloader", buscar_spotyloader, "Copia «artista título» y abre spotyloader: pestaña Search")):
            b = QPushButton(texto)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _, f=fn: f(a, t))
            botones.addWidget(b)
        self.apuntar = QPushButton("Apuntar para buscar mejor versión")
        self.apuntar.setToolTip(f"Lista que repasa revisar_calidad_mix.py:\n{PENDIENTES}")
        self.apuntar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.apuntar.clicked.connect(self._apuntar)
        botones.addWidget(self.apuntar)
        self.hueco = botones.addStretch()
        lay.addLayout(botones)

        # Filas: la canción y lo que ya hay en Mix
        self._fila(self.actual, "Esta canción", "#9ece6a")
        artist_names = {x.strip().casefold() for x in (track_info.get('artist') or '').replace('&', ',').split(',')}
        mismos = lambda p: os.path.basename(p).split(' - ')[0].strip().casefold() in artist_names
        self.duplicados = sorted(duplicados or [], key=lambda p: (not mismos(p), p.casefold()))
        for d in self.duplicados:
            self._fila(d, self._nombre(d), "#e0af68" if mismos(d) else "#a9b1d6")
        self._altura()
        self._cabecera()

        if self.actual and os.path.isfile(self.actual):
            self.pool.submit(self._analizar, self.actual)
        else:
            self.filas[self.actual]['info'].setText("<i>no está en este PC: sin análisis</i>")
        for d in self.duplicados:
            self.pool.submit(self._analizar, d)

    # --- filas ---

    def _nombre(self, path):
        rel = os.path.relpath(path, self.mix_root) if path.startswith(self.mix_root + '/') else path
        folder, name = os.path.split(rel)
        return f"<span style='color:#7dcfff'>{html.escape(folder)}/</span>{html.escape(name)}"

    def _fila(self, path, nombre, color):
        r = len(self.filas)
        play = QPushButton("▶")
        play.setFixedSize(36, 30)
        play.setStyleSheet("padding: 0px; min-width: 0px; font-size: 14px;")
        play.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        play.setToolTip("Escuchar desde el 30 % (otra vez para parar). Pausa el reproductor mientras tanto")
        play.setEnabled(os.path.isfile(path))
        play.clicked.connect(lambda _, p=path, b=play: self.escucha.alternar(p, b))
        nom = QLabel(f"<span style='color:{color}'>{nombre}</span>")
        nom.setTextFormat(Qt.TextFormat.RichText)
        nom.setToolTip(path)
        nom.setStyleSheet("font-size: 13px; font-family: monospace;")
        nom.setWordWrap(True)
        info = QLabel("<i style='color:#565f89'>analizando…</i>")
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setWordWrap(True)
        info.setStyleSheet("font-size: 13px;")
        self.tabla.addWidget(play, r, 0, Qt.AlignmentFlag.AlignTop)
        self.tabla.addWidget(nom, r, 1, Qt.AlignmentFlag.AlignTop)
        self.tabla.addWidget(info, r, 2, Qt.AlignmentFlag.AlignTop)
        self.filas[path] = {'info': info, 'play': play}

    def _altura(self):
        # Hasta 4 filas a la vista (cada una puede ocupar dos líneas); con más, scroll
        self.scroll.setFixedHeight(46 * min(len(self.filas), 3) + 10)

    def _cabecera(self):
        n = len(self.filas) - 1
        if not n:
            self.cabecera.setText("Calidad · nada parecido en Mix")
            return
        iguales = sum(1 for p in self.filas if p != self.actual and self._relacion(p)[0] == 'igual')
        extra = f" · {iguales} idéntica{'s' if iguales != 1 else ''}" if iguales else ""
        self.cabecera.setText(f"Calidad y versiones · ya en Mix: {n} coincidencia{'s' if n != 1 else ''}{extra}")

    # --- análisis ---

    def _analizar(self, path):
        try:
            d = ca.analizar(path)
        except Exception as e:
            d = {'path': path, 'problemas': [('error', f"no se pudo analizar: {e}")]}
        self.emisor.listo.emit(path, d)

    def _resultado(self, path, d):
        if path not in self.filas:
            return
        self.datos[path] = d
        if path == self.actual:
            self._avisos()
            # Copias idénticas que no se parecen por el nombre (renombradas)
            if d.get('md5'):
                for otro in ca.mismo_audio(d['md5'], self.mix_root):
                    if otro not in self.filas and os.path.realpath(otro) != os.path.realpath(self.actual):
                        self._fila(otro, self._nombre(otro) + " <i>(otro nombre)</i>", "#9ece6a")
                        self.pool.submit(self._analizar, otro)
                self._altura()
            for p in self.filas:
                if p in self.datos:
                    self._pintar(p)
        else:
            self._pintar(path)
        self._cabecera()
        self._altura()

    def _relacion(self, path):
        a, b = self.datos.get(self.actual), self.datos.get(path)
        if not a or not b:
            return None, ""
        if a.get('md5') and a.get('md5') == b.get('md5'):
            return 'igual', "<b style='color:#9ece6a'>≡ misma grabación</b>"
        partes = ["<span style='color:#bb9af7'>otra versión</span>"]
        if a.get('duracion') and b.get('duracion') and abs(a['duracion'] - b['duracion']) > 5:
            partes.append(f"<span style='color:#bb9af7'>{b['duracion'] - a['duracion']:+.0f} s</span>")
        va, vb = ca.volumen(a), ca.volumen(b)
        if va is not None and vb is not None:
            dv = vb - va
            col = '#f7768e' if abs(dv) >= ca.VOLUMEN_GAP_LU else '#565f89'
            partes.append(f"<span style='color:{col}'>{dv:+.1f} LU</span>")
        return 'otra', " · ".join(partes)

    def _pintar(self, path):
        d = self.datos[path]
        txt = [f"<span style='color:#c0caf5'>{html.escape(ca.resumen(d))}</span>"]
        if path != self.actual:
            rel = self._relacion(path)[1]
            if rel:
                txt.append(rel)
        for tipo, t in d.get('problemas', []):
            txt.append(f"<b style='color:{COLOR.get(tipo, '#f7768e')}'>{html.escape(t)}</b>")
        self.filas[path]['info'].setText(" · ".join(txt))

    def _avisos(self):
        d = self.datos.get(self.actual) or {}
        probs = d.get('problemas', [])
        if not probs:
            self.avisos.setVisible(False)
            return
        lines = " · ".join(f"<span style='color:{COLOR.get(t, '#f7768e')}'>{html.escape(x)}</span>" for t, x in probs)
        self.avisos.setText(f"<b style='color:#f7768e'>⚠ Esta copia:</b> {lines}")
        self.avisos.setToolTip("Se copia igual si eliges carpeta; con los botones de la derecha "
                               "buscas otra copia o la apuntas para buscarla luego")
        self.avisos.setVisible(True)

    def _apuntar(self):
        d = self.datos.get(self.actual) or {}
        motivos = [t for _, t in d.get('problemas', [])] or ["apuntada a mano"]
        apuntar_pendiente(self.track.get('artist', ''), self.track.get('title', ''), self.track.get('album', ''),
                          self.actual, motivos)
        self.apuntar.setText("Apuntada ✓")
        self.apuntar.setEnabled(False)

    def cerrar(self):
        self.escucha.cerrar()
        self.pool.shutdown(wait=False, cancel_futures=True)
