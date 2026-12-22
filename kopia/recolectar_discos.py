#!/usr/bin/env python3
"""Recolecta uso de disco por partición y por categoría. Solo stdlib.

Copia de recolectar.py de tareas_claude/tareas/informe-discos-duros-y-su-espacio (pepecono); la ejecuta
el comando forzado «discos» de dashboard_agent.sh. Si cambias uno, cambia el otro.

Uso local:   python3 recolectar.py > datos/<maquina>.json
Uso remoto:  ssh host python3 - < recolectar.py > datos/<maquina>.json
arcolinux:   ssh dashboard-arcolinux discos (comando forzado de dashboard_agent.sh, que usa la copia
             ~/Scripts/kopia/recolectar_discos.py; si cambias uno, cambia el otro)

Clasifica cada fichero (por ruta y extensión) en: Juegos, Cine, Documentales,
Series, Enanos, Comics, Música, Git (por repo), Copias (timeshift), Sistema, Resto. Lo que df da
como usado pero no se ha podido leer (sin permisos: docker, /root...) sale como
"No legible/metadatos".
"""
import json, os, re, socket, stat, sys, time
from urllib.parse import urlsplit

VIDEO = {'.mkv', '.mp4', '.avi', '.m4v', '.mov', '.wmv', '.ts', '.m2ts', '.mpg', '.mpeg', '.webm', '.iso', '.vob', '.flv'}
AUDIO = {'.flac', '.mp3', '.m4a', '.ogg', '.opus', '.wav', '.aiff', '.aif', '.ape', '.wv', '.dsf', '.dff', '.alac', '.aac', '.wma', '.mka', '.cue'}
COMIC = {'.cbz', '.cbr', '.cb7', '.cbt'}
ROM = {'.nes', '.sfc', '.smc', '.gba', '.gbc', '.gb', '.n64', '.z64', '.v64', '.nds', '.3ds', '.cia', '.nsp', '.xci',
       '.chd', '.rvz', '.wbfs', '.gcm', '.pbp', '.cso', '.gen', '.sms', '.gg', '.pce', '.a26', '.lnx', '.ws'}

R_ENANOS = re.compile(r'/enanos/|/infantil/|/kids/', re.I)
R_SERIES = re.compile(r'/series/|/tv ?shows?/|\bS\d{2}(E\d{2})?\b|temporada|season', re.I)
R_DOCS = re.compile(r'/documentales/|/docu', re.I)
R_CINE = re.compile(r'/pelis\d*/|/peliculas/|/movies/|/cine/', re.I)
R_COMIC = re.compile(r'/comics?/|/manga/', re.I)
R_JUEGO = re.compile(r'/steamapps/|/\.?steam/|/roms?/|/games/|/juegos/|/lutris/|/heroic/|/gog games/|/emula[td]|/roms?_|/windows_juegos/|/rpcs3/|/retroarch/|/es-de/', re.I)
R_MUSICA = re.compile(r'/musica/|/música/|/music/|/mixxx/|/moode/|/lidarr/|/soulseek/|/flac/', re.I)
SISTEMA = ('/usr/', '/var/', '/opt/', '/boot/', '/etc/', '/lib', '/bin', '/sbin', '/snap/', '/srv/')

FS_OK = {'ext2', 'ext3', 'ext4', 'xfs', 'btrfs', 'vfat', 'exfat', 'ntfs', 'ntfs3', 'fuseblk', 'f2fs', 'zfs'}


def clase_video(p):
    if R_ENANOS.search(p):
        return 'Enanos'
    if R_DOCS.search(p):
        return 'Documentales'
    if R_SERIES.search(p):
        return 'Series'
    return 'Cine'


# ficheros no multimedia dentro de carpetas de medios (subs, carátulas, nfo): manda la primera que case
CARPETAS = ((R_ENANOS, 'Enanos'), (R_MUSICA, 'Música'), (R_CINE, 'Cine'),
            (R_DOCS, 'Documentales'), (R_SERIES, 'Series'))


def clasificar(ruta, ext):
    p = ruta + '/'
    if ext in COMIC or R_COMIC.search(p):
        return 'Comics'
    if ext in ROM or (R_JUEGO.search(p) and not ruta.startswith('/usr/')):
        return 'Juegos'
    if ext in VIDEO:
        return clase_video(p)
    if ext in AUDIO:
        return 'Música'
    for patron, cat in CARPETAS:
        if patron.search(p):
            return cat
    return 'Sistema' if ruta.startswith(SISTEMA) else 'Resto'


def montajes():
    vistos, res = set(), []
    with open('/proc/self/mounts') as f:
        for linea in f:
            dev, mnt, fs = linea.split()[:3]
            mnt = mnt.encode().decode('unicode_escape')
            if fs not in FS_OK or dev in vistos or not dev.startswith('/dev/'):
                continue
            vistos.add(dev)
            if dev == '/dev/root':  # RPi: el nombre real sale de /sys
                n = os.stat(mnt).st_dev
                try:
                    dev = '/dev/' + os.path.basename(os.readlink(f'/sys/dev/block/{os.major(n)}:{os.minor(n)}'))
                except OSError:
                    pass
            st = os.statvfs(mnt)
            if mnt.startswith(('/run/media/', '/media/')) and st.f_blocks * st.f_frsize < 1 << 30:
                continue  # pendrives de arranque y similares
            res.append({'dispositivo': dev, 'montaje': mnt, 'fs': fs,
                        'total': st.f_blocks * st.f_frsize,
                        'usado': (st.f_blocks - st.f_bfree) * st.f_frsize,
                        'libre': st.f_bavail * st.f_frsize})
    return res


def discos():
    """Discos físicos y particiones (incluidas las no montadas) desde /sys."""
    res = []
    try:
        with open('/proc/swaps') as f:
            swaps = {l.split()[0].split('/')[-1] for l in f.readlines()[1:]}
    except OSError:
        swaps = set()
    for d in sorted(os.listdir('/sys/block')):
        if d.startswith(('loop', 'ram', 'zram', 'dm-', 'mtdblock')):
            continue
        base = '/sys/block/' + d
        def leer(p, defecto=''):
            try:
                with open(p) as f:
                    return f.read().strip()
            except OSError:
                return defecto
        partes = [{'nombre': p, 'tamano': int(leer(f'{base}/{p}/size', '0')) * 512, 'swap': p in swaps}
                  for p in sorted(os.listdir(base)) if p.startswith(d)]
        res.append({'nombre': d, 'modelo': leer(base + '/device/model'),
                    'tamano': int(leer(base + '/size', '0')) * 512,
                    'rotacional': leer(base + '/queue/rotational') == '1',
                    'particiones': partes})
    return res


def mayores(dirs, mnt, n=5):
    """Carpetas que explican «Otros»: de abajo arriba, una carpeta se lista si pesa lo
    bastante sin contar las subcarpetas ya listadas; si no, su peso sube a la madre."""
    minimo = max(1 << 30, 0.04 * sum(dirs.values()))
    pend, res = dict(dirs), []
    for prof in range(max((d.count('/') for d in pend), default=0), 0, -1):
        for d in [d for d in pend if d.count('/') == prof and d != mnt and d != '/']:
            tam = pend.pop(d)
            if tam >= minimo:
                res.append([d, tam])
            else:
                madre = os.path.dirname(d)
                pend[madre] = pend.get(madre, 0) + tam
    return sorted(res, key=lambda x: -x[1])[:n]


def con_stat(d, errores):
    """Entradas de una carpeta con su stat; lo que no se puede leer se apunta en errores."""
    try:
        entradas = list(os.scandir(d))
    except OSError:
        errores.append(d)
        return []
    res = []
    for e in entradas:
        try:
            res.append((e, e.stat(follow_symlinks=False)))
        except OSError:
            errores.append(e.path)
    return res


def ficheros(mnt, dev_id, otros_mnt, errores):
    """(carpeta, repo git o None, nombre, bytes) de cada fichero del montaje, sin cruzar a otros
    sistemas de ficheros (así quedan fuera /proc, /sys, /dev…) ni repetir enlaces duros."""
    inodos, pila = set(), [(mnt, None)]
    while pila:
        d, repo = pila.pop()
        entradas = con_stat(d, errores)
        if repo is None and any(e.name == '.git' for e, _ in entradas):
            repo = d
        for e, st in entradas:
            if st.st_dev != dev_id or st.st_ino in inodos:
                continue
            if stat.S_ISDIR(st.st_mode):
                if e.path not in otros_mnt:
                    pila.append((e.path, repo))
                continue
            if st.st_nlink > 1:
                inodos.add(st.st_ino)
            yield d, repo, e.name, st.st_blocks * 512


def recorrer(mnt, dev_id, otros_mnt):
    cats, repos, errores, otros = {}, {}, [], {}
    for d, repo, nombre, tam in ficheros(mnt, dev_id, otros_mnt, errores):
        if d.startswith('/timeshift/'):
            cat = 'Copias'
        elif repo:
            cat = 'Git'
            repos[repo] = repos.get(repo, 0) + tam
        else:
            cat = clasificar(d, os.path.splitext(nombre)[1].lower())
        cats[cat] = cats.get(cat, 0) + tam
        if cat in ('Copias', 'Sistema', 'Resto'):
            corta = '/'.join(d.split('/')[:9])
            otros[corta] = otros.get(corta, 0) + tam
    return cats, repos, len(errores), mayores(otros, mnt)


def sin_credenciales(url):
    """Quita el usuario y el token de https://usuario:token@github.com/…"""
    if '://' not in url:
        return url
    u = urlsplit(url)
    return u._replace(netloc=u.netloc.rpartition('@')[2]).geturl()


def remoto(repo):
    try:
        with open(repo + '/.git/config') as f:
            for linea in f:
                clave, _, valor = linea.partition('=')
                if clave.strip() == 'url':
                    return sin_credenciales(valor.strip())
    except OSError:
        pass
    return ''


def main():
    t0 = time.time()
    ms = montajes()
    rutas = {m['montaje'] for m in ms}
    for m in ms:
        if m['montaje'] == '/boot/efi':
            m['categorias'], m['repos'], m['errores'] = {'Sistema': m['usado']}, {}, 0
            continue
        cats, repos, err, m['otros_top'] = recorrer(m['montaje'], os.stat(m['montaje']).st_dev, rutas - {m['montaje']})
        leido = sum(cats.values())
        if m['usado'] > leido:
            cats['No legible/metadatos'] = m['usado'] - leido
        m['categorias'], m['errores'] = cats, err
        m['repos'] = {r: {'tam': t, 'remoto': remoto(r)} for r, t in repos.items()}
    json.dump({'maquina': socket.gethostname(), 'fecha': time.strftime('%Y-%m-%dT%H:%M:%S'),
               'segundos': round(time.time() - t0), 'discos': discos(), 'montajes': ms},
              sys.stdout, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
