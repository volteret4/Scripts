#!/usr/bin/env python3
"""Estado ligero de una máquina en JSON (carga, uptime, memoria, espacio): tarda milisegundos.
Lo usa estado.py del informe de discos (tareas_claude/tareas/informe-discos-duros-y-su-espacio)
mandándolo por ssh a cada máquina. Copia en arcolinux: ~/Scripts/kopia/estado_maquina.py
(comando forzado «estado» de dashboard_agent.sh); si cambias uno, cambia el otro."""
import json, os, socket, time


def seguridad():
    """Recuentos de sec-pollo (~/gits/pollo/sec_pollo), si está instalado; si no, None."""
    try:
        with open('/var/lib/sec_pollo/estado.json') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main():
    carga = open('/proc/loadavg').read().split()
    mem = {}
    for linea in open('/proc/meminfo'):
        k, v = linea.split(':', 1)
        mem[k] = int(v.split()[0]) * 1024
    montajes, vistos = [], set()
    for linea in open('/proc/mounts'):
        dev, mnt, fs = linea.split()[:3]
        # solo discos locales: nada de NFS/fuse (un NFS colgado bloquearía statvfs)
        if not dev.startswith('/dev/') or fs in ('squashfs', 'iso9660') or dev in vistos \
                or mnt.startswith(('/snap/', '/boot', '/efi')):
            continue
        mnt = mnt.replace('\\040', ' ')
        try:
            st = os.statvfs(mnt)
        except OSError:
            continue
        if not st.f_blocks:
            continue
        vistos.add(dev)
        total = st.f_blocks * st.f_frsize
        libre = st.f_bavail * st.f_frsize
        montajes.append({'montaje': mnt, 'dispositivo': dev, 'total': total,
                         'usado': total - st.f_bfree * st.f_frsize, 'libre': libre})
    print(json.dumps({
        'maquina': socket.gethostname(),
        'fecha': time.time(),
        'carga': [float(x) for x in carga[:3]],
        'nucleos': os.cpu_count(),
        'uptime': float(open('/proc/uptime').read().split()[0]),
        'mem_total': mem.get('MemTotal', 0),
        'mem_libre': mem.get('MemAvailable', 0),
        'montajes': montajes,
        'seguridad': seguridad(),
    }))


if __name__ == '__main__':
    main()
