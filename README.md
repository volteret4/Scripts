# Scripts

Scripts sueltos para el día a día en Linux: menús de rofi y dmenu, música, tareas y calendario, búsquedas en webs y mantenimiento.

**[Instalación](#instalación)** · **[Uso](#uso)** · [Documentación](https://volteret4.github.io/docs/proyectos/scripts/)

> Están hechos a medida de mis equipos. Revisa las rutas antes de usar uno.

## Instalación

```bash
git clone --depth 1 https://github.com/volteret4/Scripts.git ~/Scripts
```

Muchos esperan estar en `~/Scripts`. Cada uno usa sus propias herramientas (`rofi`, `playerctl`, `jq`…): mira su cabecera.

## Uso

| Carpeta | Contenido |
|---|---|
| `menus/` | Menús de rofi y dmenu |
| `Musica/` | Reproductores, blogs, playlists y mover música |
| `utilities/` | Búsquedas en webs, avisos, cron y utilidades varias |
| `snippets/` | Tareas y utilidades pequeñas |
| `kopia/`, `boot/` | Copias de seguridad y arranque |

Cada carpeta está explicada en [doc_scripts](https://volteret4.github.io/doc_scripts/scripts/).

### Scripts con atajo de teclado propio
 

- android/join_alarma.sh

- android/join_send_clipboard.sh

- android/scrcpy_poco.sh

- menus/dmenu/dmenu_dotfiles.sh

- menus/dmenu/dmenu_edit_scripts.sh

- menus/dmenu/dmenu_launch_scripts.sh

- menus/dmenu/dmenu_supermenu.sh

- menus/dmenu/dmenu_web.sh

- menus/rofi/busqueda_fuzzy.sh

- menus/rofi/fuzzy.py

- menus/rofi/NFS_fuzzy.py

- Musica/blog/vvmm/post/crear_post_vvmm_metadata.sh

- Musica/blog/vvmm/post/post_playerctl.sh

- Musica/deadbeef/control_DeaDBeeF.sh

- Musica/MoverMusica/copiar_album_moode_temp.sh

- Musica/MoverMusica/enviar_torrents_dietpi.sh

- Musica/MoverMusica/mover_mix_playerctl.sh

- Musica/mpv/add_queue_vlc.sh

- Musica/mpv/playlist

- Musica/mpv/vlc_playlist_file.sh

- Musica/playlists/spotify/spotify_add_song.sh

- tareas/crear_evento_caldav.sh

- tareas/crear_tarea_caldav.sh

- tareas/disco_pendiente.sh

- tareas/escuchar_tareas/escuchar.sh

- tareas/todofi_alb.sh

- tareas/todofi.sh

- tareas/tw_cald_sync.sh

- utilities/aliases/copiar_color_clipboard.sh

- utilities/keepassxc_busqueda.sh

- utilities/kp_busqueda.sh

- utilities/open_search_links/busqueda_api/youtube_api.sh

- utilities/open_search_links/busqueda_en.sh

- utilities/open_search_links/google_translate_qutebrowser.sh

- utilities/open_search_links/music_player/bandcamp_metadata.sh

- utilities/open_search_links/music_player/discogs_metadata.sh

- utilities/open_search_links/music_player/google_metadata.sh

- utilities/open_search_links/music_player/orpheus_metadata.sh

- utilities/open_search_links/music_player/rutracker_metadata.sh

- utilities/open_search_links/music_player/rym_metadata.sh

- utilities/open_search_links/music_player/spotify_metadata.sh

- utilities/open_search_links/music_player/wikipedia_metadata.sh

- utilities/open_search_links/music_player/youtube_metadata.sh

- utilities/open_search_links/node-red.sh

- utilities/open_search_links/url_en_otro_navegador.sh

- utilities/open_search_links/youtube_search_thorium.sh

- utilities/tiddlywiki/crear_obs_md.sh

- utilities/wordpress/buscar_album_en_todo.sh
