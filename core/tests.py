import tempfile
from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse


@override_settings(SECURE_SSL_REDIRECT=False)
class HealthTests(TestCase):
    def test_salud_sin_autenticacion(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            response = self.client.get(reverse('health'))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {'status': 'ok'})
            self.assertIn('no-store', response['Cache-Control'])
            self.assertEqual(self.client.post(reverse('health')).status_code, 405)

    def test_media_ausente(self):
        with tempfile.TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media + '/ausente'):
            with self.assertLogs('core.health', 'ERROR'):
                self.assertEqual(self.client.get(reverse('health')).status_code, 503)

    def test_fallo_db_sin_detalles_publicos(self):
        with patch('core.health.connection.cursor', side_effect=OperationalError('privado')):
            with self.assertLogs('core.health', 'ERROR'):
                response = self.client.get(reverse('health'))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'unavailable'})
