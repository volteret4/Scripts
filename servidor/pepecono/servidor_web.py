#!/usr/bin/env python3
"""
Script Name: servidor_web.py (pepecono)
Description: Web mínima para encender o apagar la máquina de juegos (192.168.1.222, un solo Linux) desde el móvil
             (LAN o Tailscale), Kodi y android_mando. Lanza arrancar_servidor.sh en segundo plano y muestra su progreso;
             el final llega por Telegram.
Uso:         servidor_web.py [puerto]   (por defecto 8781)
API:         GET  /estado   -> {"estado": "encendido|apagado", "en_curso": bool, "pedido": bool, "transito": bool}
                           pedido: alguien la encendió (o pidió encenderla) hace menos de 15 min: es para usarla.
                           transito = encendida pero no pedida (las copias nocturnas): Kodi no cambia la TV.
             GET  /transito -> {"transito": bool}  (lo consulta Kodi cada pocos segundos)
             GET  /log      -> últimas líneas del encendido/apagado en curso o del último
             POST /arrancar?destino=encender|apagar[&forzar=1]   (proxmox y windows = encender; sirve para Tasker)
"""
import html
import json
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT = Path.home() / "Scripts/servidor/arrancar_servidor.sh"
PEDIDO = Path.home() / ".cache/servidor_pedido"  # lo toca arrancar_servidor.sh encender
LOG = Path.home() / ".cache/arrancar_servidor.log"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8781
DESTINOS = ("encender", "apagar", "proxmox", "windows")

proceso = None

PAGINA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Servidor</title>
<style>
body{font-family:system-ui,sans-serif;background:#1e1e2e;color:#cdd6f4;margin:0;padding:24px 16px;max-width:480px;margin:auto}
h1{font-size:1.3rem;margin:0 0 4px}
#estado{color:#a6adc8;margin-bottom:24px}
button{display:block;width:100%;font-size:1.3rem;padding:22px;margin:0 0 14px;border:0;border-radius:14px;color:#1e1e2e;font-weight:600}
#encender{background:#a6e3a1}#apagar{background:#f38ba8}
button:disabled{opacity:.4}
pre{background:#181825;padding:12px;border-radius:10px;white-space:pre-wrap;min-height:3em;color:#bac2de}
</style></head><body>
<h1>Máquina de juegos (192.168.1.222)</h1>
<div id="estado">Comprobando…</div>
<button id="encender">Encender</button>
<button id="apagar">Apagar</button>
<pre id="log"></pre>
<script>
const NOMBRES={encendido:"Encendida",apagado:"Apagada"};
let estado=null;
async function refrescar(){
  try{
    const e=await (await fetch("estado")).json();
    estado=e.estado;
    document.getElementById("estado").textContent="Ahora: "+NOMBRES[e.estado]+(e.en_curso?" · en curso…":"");
    for(const b of document.querySelectorAll("button")) b.disabled=e.en_curso;
    document.getElementById("log").textContent=await (await fetch("log")).text();
  }catch(err){document.getElementById("estado").textContent="Sin conexión con pepecono";}
}
async function arrancar(destino){
  let forzar=0;
  if(destino==="apagar" && estado==="apagado"){alert("Ya está apagada");return;}
  // apagar sin forzar: arrancar_servidor.sh dice si está en uso y pide confirmación (CONFIRMAR: en el log)
  const r=await fetch("arrancar?destino="+destino+"&forzar=0",{method:"POST"});
  if(!r.ok) alert(await r.text());
  await esperar(destino);
}
async function esperar(destino){
  for(let i=0;i<30;i++){
    await new Promise(r=>setTimeout(r,1000));
    const e=await (await fetch("estado")).json();
    if(e.en_curso) continue;
    const ultima=(await (await fetch("log")).text()).trim().split("\n").pop()||"";
    if(ultima.startsWith("CONFIRMAR:") && confirm(ultima.slice(10).trim())){
      const r=await fetch("arrancar?destino="+destino+"&forzar=1",{method:"POST"});
      if(!r.ok) alert(await r.text());
    }
    break;
  }
  refrescar();
}
for(const d of ["encender","apagar"]) document.getElementById(d).onclick=()=>arrancar(d);
refrescar();setInterval(refrescar,4000);
</script></body></html>"""


def en_curso():
    return proceso is not None and proceso.poll() is None


def pedido():
    try:
        return time.time() - PEDIDO.stat().st_mtime < 900
    except OSError:
        return False


def estado_maquina():
    salida = subprocess.run([SCRIPT, "estado"], capture_output=True, text=True, timeout=20)
    return salida.stdout.strip() or "apagado"


def en_transito(estado=None):
    return (estado or estado_maquina()) == "encendido" and not pedido()


class Handler(BaseHTTPRequestHandler):
    def responder(self, codigo, cuerpo, tipo="text/plain; charset=utf-8"):
        datos = cuerpo.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        ruta = urlparse(self.path).path
        if ruta == "/":
            self.responder(200, PAGINA, "text/html; charset=utf-8")
        elif ruta == "/estado":
            estado = estado_maquina()
            cuerpo = {"estado": estado, "en_curso": en_curso(), "pedido": pedido(), "transito": en_transito(estado)}
            self.responder(200, json.dumps(cuerpo), "application/json")
        elif ruta == "/transito":
            self.responder(200, json.dumps({"transito": en_transito()}), "application/json")
        elif ruta == "/log":
            texto = LOG.read_text(errors="replace") if LOG.exists() else ""
            self.responder(200, "\n".join(texto.splitlines()[-15:]))
        else:
            self.responder(404, "No encontrado")

    def do_POST(self):
        global proceso
        url = urlparse(self.path)
        if url.path != "/arrancar":
            return self.responder(404, "No encontrado")
        params = parse_qs(url.query)
        destino = params.get("destino", [""])[0]
        if destino not in DESTINOS:
            return self.responder(400, "Destino no válido: " + html.escape(destino))
        if en_curso():
            return self.responder(409, "Ya hay un encendido o apagado en curso")
        args = [SCRIPT, destino]
        if params.get("forzar", ["0"])[0] == "1":
            args.append("--forzar")
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("w") as log:
            proceso = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.responder(202, "Apagando" if destino == "apagar" else "Encendiendo")

    def log_message(self, formato, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), formato % args))


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
