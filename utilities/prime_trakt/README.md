# prime_trakt

`prime-historial.js` exporta el historial de Prime Video (películas y episodios, con fecha UTC) a CSV.

1. Abre https://www.primevideo.com/settings/watch-history, recarga y no hagas scroll.
2. Copia el script: `xclip -selection clipboard prime-historial.js`
3. Pégalo en la consola del navegador (F12) y deja la pestaña visible hasta que descargue el CSV.

Basado en [watch-history-exporter-for-amazon-prime-video](https://github.com/twocaretcat/watch-history-exporter-for-amazon-prime-video), adaptado al formato de página de diciembre de 2026.

## Importar en Trakt

Settings → Data → Import → CSV, con las columnas `imdb_id,type,watched_at`.
Sin `type` (`movie`, `episode`...), Trakt importa la fila como película. Cada episodio necesita su propio ID de IMDb, no el de la serie.
