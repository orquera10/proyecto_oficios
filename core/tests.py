import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError

from .models import Sector, UsuarioPerfil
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


@override_settings(SECURE_SSL_REDIRECT=False)
class ManualTests(TestCase):
    def test_guia_y_pdf_por_rol(self):
        ruta = reverse('core:manual_usuario')
        self.assertEqual(self.client.get(ruta).status_code, 302)
        for sector, guia in [('Despacho Niñez', 'despacho'), ('Coordinación OPD', 'opd'),
                             ('Coordinador', 'coordinadora'), ('Director Niñez', 'directora'),
                             (None, 'profesionales')]:
            with self.subTest(guia=guia):
                user = get_user_model().objects.create_user(guia)
                UsuarioPerfil.objects.create(usuario=user, es_profesional=not sector,
                                             id_sector=Sector.objects.create(nombre=sector) if sector else None)
                self.client.force_login(user)
                res = self.client.get(ruta)
                self.assertEqual(res.context['guia'], guia)
                self.assertContains(res, 'Ejemplo 2')
                pdf = self.client.get(ruta, {'pdf': 1})
                self.assertIn(guia + '.pdf', pdf['Content-Disposition'])
                self.assertTrue(b''.join(pdf.streaming_content).startswith(b'%PDF-'))
        for guia in ('directora', 'manual', '../manual'):
            self.assertEqual(self.client.get(ruta, {'guia': guia, 'pdf': 1}).status_code, 404)
