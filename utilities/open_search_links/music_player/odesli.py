#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Script Name: odesli.py
# Description: Enlace de Odesli del álbum que suena, sin depender de Spotify.
#              Lee el reproductor por MPRIS (Supersonic, DeaDBeeF, Strawberry...),
#              Navidrome (getNowPlaying, cualquier cliente) o DeaDBeeF directo.
#              Usa MusicBrainz → Deezer → YouTube Music para la URL de partida.
# Author: volteret4
# Repository: https://github.com/volteret4/
# License:
# Notes:
#   Dependencies: - python3, requests, dotenv
#                - playerctl (MPRIS)
#                - servidor Navidrome (opcional): NAVIDROME_URL, NAVIDROME_USER,
#                  NAVIDROME_PASSWORD en .env (URL sin /rest)
#                - dunst para notificaciones
#                - copyq para portapapeles
#
# ORIGEN DEL TRACK (en orden):
#   1. Reproductor MPRIS sonando (los de navegador sin álbum se saltan)
#   2. Navidrome: lo que suena en cualquier cliente (navegador, móvil...)
#   3. DeaDBeeF --nowplaying, solo si está abierto
#   4. Reproductor MPRIS en pausa
#
# FUENTES DE URL (en orden de prioridad):
#   1. MusicBrainz  → gratuito, sin API key, muy completo
#   2. Deezer       → gratuito, sin API key para búsqueda
#   3. YouTube Music → búsqueda por nombre, no requiere API key
#
# ODESLI: define ODESLI_API_KEY en .env para autenticarte con la API

import os
import sys
import subprocess
import requests
import re
import hashlib
import time
import secrets
import urllib.parse
from pathlib import Path
from dotenv import load_dotenv


class OdesliManager:
    def __init__(self):
        # Cargar variables de entorno
        load_dotenv(dotenv_path="/home/huan/Scripts/utilities/open_search_links/music_player/.env")

        # Configuración de Navidrome (API Subsonic)
        self.navidrome_url = os.getenv('NAVIDROME_URL', '').rstrip('/')
        self.navidrome_user = os.getenv('NAVIDROME_USER')
        self.navidrome_password = os.getenv('NAVIDROME_PASSWORD')

        # Configuración de Odesli
        self.odesli_api_key = os.getenv('ODESLI_API_KEY')

        # Variables para almacenar información del track
        self.artist = ""
        self.album = ""
        self.title = ""
        self.artist_formatted = ""
        self.album_formatted = ""
        self.artist_for_search = ""
        self.path_album = ""
        self.source = ""
        self.cover_path = None

    # ──────────────────────────────────────────────
    #  OBTENER INFO DEL TRACK
    # ──────────────────────────────────────────────

    def get_current_track_info(self):
        """Obtiene artista/álbum/título de lo que suena (ver ORIGEN DEL TRACK)"""
        if self._get_mpris_info(paused=False):
            return True
        if self._get_navidrome_info():
            self.source = "navidrome"
            return True
        if self._get_deadbeef_info():
            self.source = "deadbeef"
            return True
        if self._get_mpris_info(paused=True):
            return True

        self.notify_error("Error", "No suena nada (MPRIS, Navidrome ni DeaDBeeF)")
        return False

    def _playerctl(self, *args):
        try:
            r = subprocess.run(['playerctl', *args], capture_output=True, text=True, timeout=3)
            return r.stdout.strip() if r.returncode == 0 else ""
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return ""

    def _get_mpris_info(self, paused):
        """Primer reproductor MPRIS sonando (o en pausa) que tenga artista y álbum"""
        estado = "Paused" if paused else "Playing"
        sep = "\x1f"
        fmt = sep.join(['{{artist}}', '{{album}}', '{{title}}', '{{xesam:url}}', '{{mpris:artUrl}}'])
        for player in self._playerctl('-l').splitlines():
            if self._playerctl('-p', player, 'status') != estado:
                continue
            campos = self._playerctl('-p', player, 'metadata', '--format', fmt).split(sep)
            if len(campos) != 5:
                continue
            artist, album, title, url, art = campos
            if not artist or not album:
                print(f"[MPRIS] {player}: sin artista o álbum, se salta")
                continue

            self.artist, self.album, self.title = artist, album, title
            self.source = player.split('.')[0]
            if url.startswith('file://'):
                self.path_album = str(Path(urllib.parse.unquote(url[7:])).parent)
            if art.startswith('file://'):
                self.cover_path = urllib.parse.unquote(art[7:])
            print(f"[MPRIS {player}] {self.artist} - {self.album} - {self.title}")
            return True
        return False

    def _get_deadbeef_info(self):
        """Obtiene información del track actual desde DeaDBeeF (solo si está abierto)"""
        if subprocess.run(['pgrep', '-x', 'deadbeef'], capture_output=True).returncode != 0:
            return False
        try:
            def nowplaying(opt, fmt):
                return subprocess.run(['deadbeef', opt, fmt], capture_output=True,
                                      text=True, timeout=2).stdout.strip()

            self.artist = nowplaying('--nowplaying', '%a')
            self.album = nowplaying('--nowplaying', '%b')
            self.title = nowplaying('--nowplaying', '%t')
            track_path = nowplaying('--nowplaying-tf', '%path%')
            if track_path:
                self.path_album = str(Path(track_path).parent)

            if not self.artist or not self.album \
                    or 'nothing' in self.artist.lower() \
                    or 'nothing' in self.album.lower():
                return False

            print(f"[DeaDBeeF] {self.artist} - {self.album} - {self.title} ({self.path_album})")
            return True

        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            print(f"DeaDBeeF no disponible: {e}", file=sys.stderr)
            return False

    def _subsonic_params(self):
        salt = secrets.token_hex(8)
        return {
            'u': self.navidrome_user,
            't': hashlib.md5((self.navidrome_password + salt).encode()).hexdigest(),
            's': salt,
            'v': '1.15.0',
            'c': 'odesli-script',
            'f': 'json',
        }

    def _get_navidrome_info(self):
        """Lo que suena en Navidrome desde cualquier cliente; lo que suena antes que lo pausado"""
        if not self.navidrome_url or not self.navidrome_user or not self.navidrome_password:
            print("Navidrome sin configurar en .env", file=sys.stderr)
            return False
        try:
            resp = requests.get(f"{self.navidrome_url}/rest/getNowPlaying.view",
                                params=self._subsonic_params(), timeout=5)
            sr = resp.json().get('subsonic-response', {})
            if sr.get('status') != 'ok':
                err = sr.get('error', {})
                print(f"[Navidrome] Error [{err.get('code')}] {err.get('message')}", file=sys.stderr)
                return False

            entries = sr.get('nowPlaying', {}).get('entry', [])
            if isinstance(entries, dict):
                entries = [entries]
            entries = [e for e in entries
                       if e.get('state', 'playing') != 'stopped' and e.get('artist') and e.get('album')]
            if not entries:
                print("[Navidrome] No suena nada")
                return False
            entries.sort(key=lambda e: (e.get('state') == 'paused', e.get('minutesAgo', 0)))
            track = entries[0]

            self.artist = track['artist']
            self.album = track['album']
            self.title = track.get('title', '')
            self.path_album = ""
            print(f"[Navidrome {track.get('playerName', '')}] {self.artist} - {self.album} - {self.title}")

            if track.get('coverArt'):
                self.cover_path = self._download_navidrome_cover(track['coverArt'])
            return True

        except (requests.exceptions.RequestException, ValueError) as e:
            print(f"[Navidrome] No disponible ({self.navidrome_url}): {e}", file=sys.stderr)
            return False

    def _download_navidrome_cover(self, cover_id):
        """Descarga la carátula para la notificación"""
        try:
            params = self._subsonic_params() | {'id': cover_id, 'size': 300}
            resp = requests.get(f"{self.navidrome_url}/rest/getCoverArt.view", params=params, timeout=5)
            if resp.status_code != 200 or not resp.headers.get('Content-Type', '').startswith('image/'):
                return None
            path = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp')) / 'odesli_cover.img'
            path.write_bytes(resp.content)
            return str(path)
        except requests.exceptions.RequestException:
            return None

    # ──────────────────────────────────────────────
    #  FORMATEO DE TÉRMINOS
    # ──────────────────────────────────────────────

    def format_search_terms(self):
        """Formatea los términos de búsqueda para diferentes propósitos"""

        def format_for_filename(text):
            text = text.replace(' ', '-')
            replacements = {
                'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u',
                'Á': 'A', 'É': 'E', 'Í': 'I', 'Ó': 'O', 'Ú': 'U',
                'ñ': 'n', 'Ñ': 'N',
                "'": '-', '"': '-', '`': '-', ',': '-', ';': '-',
                ':': '-', '&': 'and'
            }
            for old, new in replacements.items():
                text = text.replace(old, new)
            return text

        def format_for_search(text):
            if 'and' in text.lower():
                text = re.sub(r'\band\b', '&', text, flags=re.IGNORECASE)
            return text

        self.artist_formatted  = format_for_filename(self.artist)
        self.album_formatted   = format_for_filename(self.album)
        self.artist_for_search = format_for_search(self.artist)

        print(f"Artista formateado (archivo): {self.artist_formatted}")
        print(f"Álbum formateado (archivo):   {self.album_formatted}")
        print(f"Artista para búsqueda:        {self.artist_for_search}")

    # ──────────────────────────────────────────────
    #  BÚSQUEDA DE URL EN PLATAFORMAS (sin Spotify)
    # ──────────────────────────────────────────────

    def get_platform_url(self):
        """
        Intenta obtener una URL de plataforma de música en este orden:
          1. MusicBrainz  (gratuito, sin API key)
          2. Deezer       (gratuito, sin API key)
          3. YouTube Music (búsqueda web, sin API key)
        Devuelve (url, platform_name) o (None, None) si todo falla.
        """
        # 1 — MusicBrainz
        url = self._get_musicbrainz_url()
        if url:
            return url, "musicbrainz"

        # 2 — Deezer
        url = self._get_deezer_url()
        if url:
            return url, "deezer"

        # 3 — YouTube Music
        url = self._get_youtube_music_url()
        if url:
            return url, "youtubeMusic"

        return None, None

    def _get_musicbrainz_url(self):
        """
        Busca el álbum en MusicBrainz y devuelve su URL canónica.
        MusicBrainz no requiere API key; solo pide un User-Agent descriptivo.
        """
        try:
            headers = {
                'User-Agent': 'odesli-script/1.0 (https://github.com/volteret4/)'
            }
            # Búsqueda por artista + álbum
            query = f'artist:"{self.artist_for_search}" AND release:"{self.album}"'
            params = {
                'query': query,
                'fmt': 'json',
                'limit': 1
            }
            print(f"[MusicBrainz] Buscando: {query}")
            resp = requests.get(
                'https://musicbrainz.org/ws/2/release/',
                params=params,
                headers=headers,
                timeout=10
            )

            # MusicBrainz pide máximo 1 req/s
            time.sleep(1)

            if resp.status_code != 200:
                print(f"[MusicBrainz] HTTP {resp.status_code}", file=sys.stderr)
                return None

            data = resp.json()
            releases = data.get('releases', [])

            if not releases:
                print("[MusicBrainz] Sin resultados", file=sys.stderr)
                return None

            mbid = releases[0].get('id')
            if not mbid:
                return None

            mb_url = f"https://musicbrainz.org/release/{mbid}"
            print(f"[MusicBrainz] URL encontrada: {mb_url}")
            return mb_url

        except Exception as e:
            print(f"[MusicBrainz] Error: {e}", file=sys.stderr)
            return None

    def _get_deezer_url(self):
        """
        Busca el álbum en Deezer (API pública, sin autenticación).
        """
        try:
            query = f'{self.artist_for_search} {self.album}'
            print(f"[Deezer] Buscando: {query}")
            params = {
                'q': query,
                'limit': 1
            }
            resp = requests.get(
                'https://api.deezer.com/search/album',
                params=params,
                timeout=10
            )

            if resp.status_code != 200:
                print(f"[Deezer] HTTP {resp.status_code}", file=sys.stderr)
                return None

            data = resp.json()
            items = data.get('data', [])

            if not items:
                print("[Deezer] Sin resultados", file=sys.stderr)
                return None

            deezer_url = items[0].get('link')
            if not deezer_url:
                return None

            print(f"[Deezer] URL encontrada: {deezer_url}")
            return deezer_url

        except Exception as e:
            print(f"[Deezer] Error: {e}", file=sys.stderr)
            return None

    def _get_youtube_music_url(self):
        """
        Construye una URL de búsqueda de YouTube Music.
        No requiere API key: genera la URL de búsqueda directamente.
        Odesli acepta URLs de youtubeMusic para resolver el pageUrl.
        """
        try:
            search_term = f"{self.artist_for_search} {self.album} full album"
            encoded = urllib.parse.quote_plus(search_term)
            yt_url = f"https://music.youtube.com/search?q={encoded}"
            print(f"[YouTubeMusic] URL de búsqueda: {yt_url}")
            return yt_url
        except Exception as e:
            print(f"[YouTubeMusic] Error: {e}", file=sys.stderr)
            return None

    # ──────────────────────────────────────────────
    #  ODESLI
    # ──────────────────────────────────────────────

    def get_odesli_url(self, platform_url, platform="musicbrainz"):
        """
        Obtiene la URL de Odesli a partir de una URL de plataforma.
        Si la plataforma no es reconocida directamente por Odesli, intenta
        hacer la búsqueda por artista+álbum usando el endpoint de Odesli.
        """
        try:
            api_endpoint = "https://api.odesli.co/v1-alpha.1/links"

            # MusicBrainz no es una plataforma soportada directamente por Odesli,
            # así que si viene de ahí usamos búsqueda por título+artista como fallback
            if platform == "musicbrainz":
                print("[Odesli] MusicBrainz no es plataforma directa; intentando con Deezer/YTMusic como entrada...")
                # Reintentar con Deezer o YouTube Music para pasarle a Odesli una URL que sí reconozca
                deezer_url = self._get_deezer_url()
                if deezer_url:
                    platform_url = deezer_url
                    platform = "deezer"
                else:
                    yt_url = self._get_youtube_music_url()
                    if yt_url:
                        platform_url = yt_url
                        platform = "youtubeMusic"
                    else:
                        raise Exception("No se encontró URL en plataforma compatible con Odesli")

            params = {"url": platform_url}
            if self.odesli_api_key:
                params["key"] = self.odesli_api_key
            else:
                print("[Odesli] ODESLI_API_KEY no configurada; usando acceso sin clave", file=sys.stderr)
            print(f"[Odesli] Consultando con URL de {platform}: {platform_url}")
            response = requests.get(api_endpoint, params=params, timeout=15)

            if response.status_code == 200:
                data = response.json()
                page_url = data.get("pageUrl")
                if page_url:
                    print(f"[Odesli] URL obtenida: {page_url}")
                    return page_url
                else:
                    raise Exception("No se obtuvo pageUrl de la respuesta")
            elif response.status_code == 429:
                raise Exception("Límite horario de peticiones a Odesli excedido (429 Too Many Requests)")
            else:
                raise Exception(f"Error en la solicitud a Odesli: {response.status_code} — {response.text}")

        except Exception as e:
            print(f"Error obteniendo URL de Odesli: {e}", file=sys.stderr)
            return None

    # ──────────────────────────────────────────────
    #  PORTADA, PORTAPAPELES Y NOTIFICACIONES
    # ──────────────────────────────────────────────

    def find_cover_image(self):
        """Carátula: la que dio el reproductor/Navidrome o cover.*/folder.* en la carpeta del álbum"""
        if self.cover_path and Path(self.cover_path).is_file():
            return self.cover_path
        if not self.path_album:
            return None

        album_path = Path(self.path_album)
        for pattern in ("cover.*", "folder.*"):
            for f in album_path.glob(pattern):
                if f.suffix.lower() in ('.png', '.jpg', '.jpeg'):
                    print(f"Portada encontrada: {f}")
                    return str(f)
        return None

    def copy_to_clipboard(self, odesli_url):
        """Copia el contenido al portapapeles usando CopyQ"""
        try:
            artist_f = self.artist_formatted.replace("-", " ")
            album_f  = self.album_formatted.replace("-", " ")
            contenido = f"*{artist_f}* - {album_f}: {odesli_url}"
            subprocess.run(["copyq", "add", contenido], check=True)
            print(f"Copiado al portapapeles: {contenido}")
            return True
        except Exception as e:
            print(f"Error copiando al portapapeles: {e}", file=sys.stderr)
            return False

    def send_notification(self, odesli_url, cover_path=None):
        """Envía notificación usando dunst"""
        try:
            cmd = ["dunstify", "-a", "Odesli", "-t", "5000"]  # sin carátula, dunst pone el icono de Odesli
            if cover_path:
                cmd.extend(["-i", cover_path])

            source_emoji = "☁️" if self.source == "navidrome" else "🎵"
            title   = f"<b>{source_emoji} {self.artist} - {self.album}</b>"
            message = f"{title} \n {odesli_url}"
            cmd.append(message)

            env = os.environ.copy()
            env["DISPLAY"] = ":0"
            subprocess.run(cmd, env=env, check=True)
            print("Notificación enviada")
            return True

        except Exception as e:
            print(f"Error enviando notificación: {e}", file=sys.stderr)
            return False

    def notify_error(self, title, message):
        """Envía notificación de error"""
        try:
            env = os.environ.copy()
            env["DISPLAY"] = ":0"
            subprocess.run(["dunstify", "-a", "Odesli", "-t", "5000", title, message], env=env)
        except Exception:
            pass

    # ──────────────────────────────────────────────
    #  PUNTO DE ENTRADA PRINCIPAL
    # ──────────────────────────────────────────────

    def run(self):
        """Ejecuta el proceso completo"""
        print("=== Iniciando proceso de obtención de enlace Odesli ===")

        # 1. Obtener información del track (MPRIS, Navidrome o DeaDBeeF)
        if not self.get_current_track_info():
            return False

        print(f"Fuente de información: {self.source}")

        # 2. Formatear términos de búsqueda
        self.format_search_terms()

        # 3. Buscar URL en plataformas (MusicBrainz → Deezer → YouTube Music)
        platform_url, platform = self.get_platform_url()
        if not platform_url:
            self.notify_error("Error búsqueda", "No se encontró el álbum en ninguna plataforma")
            return False

        print(f"URL de plataforma obtenida ({platform}): {platform_url}")

        # 4. Obtener URL de Odesli
        odesli_url = self.get_odesli_url(platform_url, platform)
        if not odesli_url:
            self.notify_error("Error Odesli", "No se pudo obtener la URL de Odesli")
            return False

        # 5. Buscar portada
        cover_path = self.find_cover_image()

        # 6. Copiar al portapapeles
        self.copy_to_clipboard(odesli_url)

        # 7. Enviar notificación
        self.send_notification(odesli_url, cover_path)

        print("=== Proceso completado exitosamente ===")
        return True


def main():
    manager = OdesliManager()
    success = manager.run()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
