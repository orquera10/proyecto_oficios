"""Respaldo local y simulacro de recuperación en el contenedor de Oficios."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


DESTINO = Path('/var/backups/oficios')
BIN = Path('/usr/lib/postgresql/17/bin')
ENTORNO = {'PATH': f'{BIN}:/usr/bin:/bin', 'LANG': 'C.UTF-8', 'PGCONNECT_TIMEOUT': '10'}
PATRON = re.compile(r'oficios-[0-9]{8}T[0-9]{6}Z')


def sha256(path):
    with path.open('rb') as archivo:
        return hashlib.file_digest(archivo, 'sha256').hexdigest()


def copiar_adjuntos(origen, destino):
    destino.mkdir()
    archivos = {}
    for ruta in origen.rglob('*'):
        if ruta.is_symlink():
            raise CommandError('Se encontró un enlace simbólico en los adjuntos.')
        if ruta.is_dir():
            continue
        if not ruta.is_file():
            raise CommandError('Tipo de archivo no admitido.')
        relativo = ruta.relative_to(origen)
        copia = destino / relativo
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ruta, copia)
        digest = sha256(copia)
        if sha256(ruta) != digest:
            raise CommandError('Un adjunto cambió durante la copia.')
        archivos[relativo.as_posix()] = digest
    return archivos


def simular_restauracion(dump, archivos):
    """El servidor temporal solo escucha en un socket Unix privado."""
    import pwd

    usuario = pwd.getpwnam('postgres')
    with tempfile.TemporaryDirectory(prefix='oficios-pg-') as tmp:
        os.chown(tmp, usuario.pw_uid, usuario.pw_gid)
        data = str(Path(tmp) / 'data')

        def ejecutar(programa, *args, entrada=None):
            result = subprocess.run(
                [str(BIN / programa), *args], cwd=tmp, env=ENTORNO,
                user=usuario.pw_uid, group=usuario.pw_gid, extra_groups=[],
                stdin=entrada or subprocess.DEVNULL, capture_output=True,
            )
            if result.returncode:
                raise CommandError(f'Falló {programa} en el simulacro (código {result.returncode}).')
            return result.stdout

        ejecutar('initdb', '-D', data, '-U', 'postgres', '--locale=C', '-E', 'UTF8',
                 '--auth-local=trust', '--auth-host=reject')
        ejecutar('pg_ctl', '-D', data, '-l', str(Path(tmp) / 'log'), '-w',
                 '-o', f"-k {tmp} -c listen_addresses='' -c shared_buffers=16MB", 'start')
        try:
            conexion = ['-h', tmp, '-U', 'postgres', '-d', 'postgres']
            with dump.open('rb') as entrada:
                ejecutar('pg_restore', *conexion, '--no-owner', '--no-acl',
                         '--exit-on-error', entrada=entrada)

            def consultar(sql):
                return ejecutar('psql', *conexion, '-XAt', '-v', 'ON_ERROR_STOP=1',
                                '-c', sql).decode().strip()

            cantidad = int(consultar('SELECT count(*) FROM oficios_oficio'))
            consultar('SELECT count(*) FROM casos_caso')
            nombres = json.loads(consultar("""
                SELECT coalesce(json_agg(ruta), '[]') FROM (
                    SELECT archivo_pdf AS ruta FROM oficios_oficio
                    UNION SELECT archivo_pdf FROM oficios_movimientooficio
                    UNION SELECT respuesta_pdf FROM oficios_respuesta
                ) datos WHERE ruta IS NOT NULL AND ruta <> ''
            """))
            return cantidad, len(set(nombres).difference(archivos))
        finally:
            ejecutar('pg_ctl', '-D', data, '-m', 'fast', '-w', 'stop')


def rotar(destino, conservar, marca='verificado.json'):
    copias = sorted(
        ruta for ruta in destino.iterdir()
        if PATRON.fullmatch(ruta.name) and not ruta.is_symlink() and ruta.is_dir()
        and (ruta / marca).is_file()
    )
    for antigua in copias[:-conservar]:
        shutil.rmtree(antigua)


class Command(BaseCommand):
    help = 'Respalda solo Oficios en un volumen independiente y prueba la restauración.'

    def add_arguments(self, parser):
        parser.add_argument('--conservar', type=int, default=7)

    def handle(self, *args, **options):
        import fcntl

        db = settings.DATABASES['default']
        media = Path(settings.MEDIA_ROOT).resolve()
        conservar = options['conservar']
        if db['NAME'] != 'oficios' or not 1 <= conservar <= 365:
            raise CommandError('Verifique la base de Oficios y la retención (1 a 365).')
        montajes = {Path(linea.split()[4]) for linea in Path('/proc/self/mountinfo').read_text().splitlines()}
        if media not in montajes or DESTINO not in montajes or media.samefile(DESTINO):
            raise CommandError('Se requieren volúmenes separados para adjuntos y respaldos.')
        if media in DESTINO.parents or DESTINO in media.parents:
            raise CommandError('No se permiten volúmenes anidados.')
        os.chmod(DESTINO, 0o700)
        with (DESTINO / '.lock').open('a') as bloqueo:
            try:
                fcntl.flock(bloqueo, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CommandError('Ya hay un respaldo en ejecución.') from None
            self.respaldar(db, media, conservar)

    def respaldar(self, db, media, conservar):
        nombre = datetime.now(timezone.utc).strftime('oficios-%Y%m%dT%H%M%SZ')
        with tempfile.TemporaryDirectory(dir=DESTINO, prefix='.en-curso-') as tmp:
            carpeta = Path(tmp)
            dump = carpeta / 'oficios.dump'
            proceso = subprocess.run(
                [str(BIN / 'pg_dump'), '-Fc', '--no-owner', '--no-acl', '--no-password',
                 '--lock-wait-timeout=30s', '-h', db['HOST'], '-p', str(db['PORT']),
                 '-U', db['USER'], '-d', db['NAME'], '-f', str(dump)],
                env={**ENTORNO, 'PGPASSWORD': db['PASSWORD']}, capture_output=True,
            )
            if proceso.returncode:
                raise CommandError(f'Falló pg_dump (código {proceso.returncode}).')
            archivos = copiar_adjuntos(media, carpeta / 'media')
            cantidad, faltantes = simular_restauracion(dump, archivos)
            resumen = {'copia': nombre, 'oficios': cantidad, 'archivos': len(archivos),
                       'referencias_sin_archivo': faltantes, 'bytes_dump': dump.stat().st_size}
            manifiesto = {**resumen, 'dump_sha256': sha256(dump), 'media_sha256': archivos}
            marca = 'incompleto.json' if faltantes else 'verificado.json'
            (carpeta / marca).write_text(json.dumps(manifiesto, indent=2), encoding='utf-8')
            carpeta.rename(DESTINO / nombre)
        self.stdout.write(json.dumps(resumen))
        if faltantes:
            rotar(DESTINO, conservar, marca)
            raise CommandError('Se restauró la base pero faltan adjuntos. Se mantienen las copias verificadas.')
        rotar(DESTINO, conservar)
