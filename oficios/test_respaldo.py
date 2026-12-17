import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from .management.commands import respaldar_oficios as respaldo


class RespaldoTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.media = self.root / 'media'
        self.media.mkdir()
        (self.media / 'a.pdf').write_bytes(b'datos')

    def test_hash_y_copia(self):
        destino = self.root / 'copia'
        hashes = respaldo.copiar_adjuntos(self.media, destino)
        self.assertEqual(hashes, {'a.pdf': hashlib.sha256(b'datos').hexdigest()})
        self.assertEqual((destino / 'a.pdf').read_bytes(), b'datos')

    def test_cambio_durante_copia(self):
        with patch.object(respaldo, 'sha256', side_effect=['a', 'b']):
            with self.assertRaises(CommandError):
                respaldo.copiar_adjuntos(self.media, self.root / 'copia')

    def test_rotacion_independiente(self):
        for dia in range(1, 5):
            ruta = self.root / f'oficios-2026120{dia}T000000Z'
            ruta.mkdir()
            (ruta / ('verificado.json' if dia < 3 else 'incompleto.json')).touch()
        (self.media / 'verificado.json').touch()
        respaldo.rotar(self.root, 1, 'incompleto.json')
        self.assertEqual(len(list(self.root.glob('*/incompleto.json'))), 1)
        self.assertEqual(len(list(self.root.glob('*/verificado.json'))), 3)
        respaldo.rotar(self.root, 1)
        self.assertTrue((self.root / 'oficios-20261202T000000Z').exists())
        self.assertFalse((self.root / 'oficios-20261201T000000Z').exists())
        self.assertTrue(self.media.exists())
