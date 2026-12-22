#!/usr/bin/env bash
# kodi_api.sh <método> [params JSON]: llama a la API JSON-RPC del Kodi de pepecono con las credenciales de
# biblioteca-mcp (hass/biblioteca-mcp/.env). Ej.: kodi_api.sh VideoLibrary.Scan
set -euo pipefail
set -a; . "$HOME/gits/pollo/hass/biblioteca-mcp/.env"; set +a
metodo="${1:?uso: $0 <método> [params JSON]}"; params="${2:-{\}}"
r=$(curl -s -m30 -u "$KODI_USER:$KODI_PASS" -H 'Content-Type: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$metodo\",\"params\":$params}" http://127.0.0.1:8080/jsonrpc)
echo "$r"
[[ "$r" == *'"result"'* ]]
