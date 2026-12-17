import tempfile
from unittest.mock import patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from casos.models import Caso
from core.models import Sector, UsuarioPerfil
from personas.models import Nino
from .models import Institucion, MovimientoOficio, Oficio


class CircuitoTests(TestCase):
    def setUp(self):
        almacen = tempfile.TemporaryDirectory()
        self.addCleanup(almacen.cleanup)
        config = self.settings(MEDIA_ROOT=almacen.name)
        config.enable()
        self.addCleanup(config.disable)
        self.usuarios = {}
        for rol in ('Despacho de Niñez', 'Coordinación OPD', 'Coordinador', 'Director Niñez', 'Informática', 'Otro'):
            usuario = get_user_model().objects.create_user(username=rol)
            UsuarioPerfil.objects.create(usuario=usuario, id_sector=Sector.objects.create(nombre=rol))
            self.usuarios[rol] = usuario
        self.caso = Caso.objects.create(usuario=self.usuarios['Despacho de Niñez'])
        self.inst = Institucion.objects.create(nombre='Destino')
        self.oficio = Oficio.objects.create(
            institucion=self.inst, archivo_pdf=SimpleUploadedFile('a.pdf', b'%PDF-1.4 original'))
        self.pk = self.oficio.pk

    def post(self, rol, ruta, **data):
        self.client.force_login(self.usuarios[rol])
        resultado = self.client.post(reverse('oficios:' + ruta, args=[self.pk]), data)
        if Oficio.objects.filter(pk=self.pk).exists():
            self.oficio.refresh_from_db()
        return resultado

    def test_circuito_y_envio_sin_caso(self):
        self.post('Coordinación OPD', 'enviar', nuevo_estado='asignado')
        self.post('Coordinación OPD', 'responder', respuesta='Informe', fecha_hora='2026-12-12T12:00')
        self.assertEqual(self.oficio.estado, 'respondido')
        self.post('Director Niñez', 'validar_director')
        self.assertFalse(self.oficio.validado_director)
        self.post('Coordinador', 'validar_coord')
        self.post('Coordinador', 'validar_coord')
        self.assertTrue(self.oficio.validado_coord)
        self.post('Despacho de Niñez', 'enviar', nuevo_estado='enviado')
        self.assertEqual(self.oficio.estado, 'respondido')
        self.post('Director Niñez', 'validar_director')
        self.post('Coordinador', 'validar_coord', accion='revocar')
        self.assertFalse(self.oficio.validado_director)
        self.post('Coordinador', 'validar_coord')
        self.post('Director Niñez', 'validar_director')
        self.post('Coordinación OPD', 'enviar', nuevo_estado='enviado')
        self.assertEqual(self.oficio.estado, 'respondido')
        self.post('Despacho de Niñez', 'enviar', nuevo_estado='enviado', institucion='99999')
        self.assertEqual(self.oficio.estado, 'respondido')
        self.assertContains(self.client.get(reverse('oficios:detail', args=[self.pk])), 'id="enviarForm"')
        self.post('Despacho de Niñez', 'enviar', nuevo_estado='enviado')
        self.assertEqual(self.oficio.estado, 'enviado')
        self.assertIsNotNone(self.oficio.fecha_envio)
        total = self.oficio.movimientos.count()
        for rol in self.usuarios:
            self.post(rol, 'enviar', nuevo_estado='asignado')
        self.post('Coordinación OPD', 'responder', respuesta='Otra', fecha_hora='2026-12-12T12:00')
        self.post('Informática', 'delete')
        self.assertEqual(self.oficio.movimientos.count(), total)
        self.assertEqual(self.oficio.estado, 'enviado')

    def test_no_hay_saltos_de_estado(self):
        for estado in ('respondido', 'derivado', 'devuelto', 'enviado', 'en_revision'):
            self.post('Informática', 'enviar', nuevo_estado=estado)
        self.post('Despacho de Niñez', 'enviar', nuevo_estado='asignado')
        self.post('Otro', 'enviar', nuevo_estado='asignado')
        self.assertEqual(self.oficio.estado, 'cargado')
        self.assertFalse(self.oficio.movimientos.exists())

    def test_vinculos_con_actor_y_caso_protegido(self):
        self.post('Coordinación OPD', 'asignar_caso', caso_id=self.caso.pk)
        self.assertIsNone(self.oficio.caso_id)
        self.post('Despacho de Niñez', 'asignar_caso', caso_id=self.caso.pk)
        movimiento = self.oficio.movimientos.get()
        self.assertEqual(movimiento.usuario, self.caso.usuario)
        self.assertIn(self.caso.codigo, movimiento.detalle)
        self.client.post(reverse('casos:delete', args=[self.caso.pk]))
        self.caso.refresh_from_db()
        self.post('Director Niñez', 'desvincular_caso')
        self.assertEqual(self.oficio.caso_id, self.caso.pk)
        self.post('Informática', 'desvincular_caso')
        self.assertIsNone(self.oficio.caso_id)
        self.assertEqual(self.oficio.movimientos.count(), 2)

    def test_fallo_de_bitacora_revierte_validacion(self):
        self.oficio.estado = 'respondido'
        self.oficio.save()
        with patch.object(MovimientoOficio.objects, 'create', side_effect=RuntimeError('registro')):
            with self.assertRaises(RuntimeError):
                self.post('Coordinador', 'validar_coord')
        self.oficio.refresh_from_db()
        self.assertFalse(self.oficio.validado_coord)

    def test_version_anterior_y_descarga_auditada(self):
        original = self.oficio.archivo_pdf.name
        self.post('Despacho de Niñez', 'update', fecha_emision='2026-12-12T12:00',
                  archivo_pdf=SimpleUploadedFile('a.pdf', b'%PDF-1.4 nuevo'))
        self.assertNotEqual(self.oficio.archivo_pdf.name, original)
        m = self.oficio.movimientos.get()
        self.assertEqual(m.archivo_pdf.name, original)
        url = reverse('oficios:adjunto', args=[self.pk, 'movimiento', m.pk])
        r = self.client.get(url, {'descargar': '1'})
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4 original')
        self.assertEqual(LogEntry.objects.get().user_id, self.caso.usuario_id)
        otro = Oficio.objects.create()
        otro_url = reverse('oficios:adjunto', args=[otro.pk, 'movimiento', m.pk])
        self.assertEqual(self.client.get(otro_url).status_code, 404)
        self.client.force_login(self.usuarios['Otro'])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_reemplazo_fallido_conserva_archivo(self):
        original = self.oficio.archivo_pdf.name
        with patch.object(MovimientoOficio.objects, 'create', side_effect=RuntimeError('registro')):
            with self.assertRaises(RuntimeError):
                self.post('Despacho de Niñez', 'update', fecha_emision='2026-12-12T12:00',
                          archivo_pdf=SimpleUploadedFile('b.pdf', b'%PDF-1.4 nuevo'))
        self.oficio.refresh_from_db()
        self.assertEqual(self.oficio.archivo_pdf.name, original)
        self.assertTrue(self.oficio.archivo_pdf.storage.exists(original))

    def test_baja_solo_informatica_con_historial(self):
        archivo = self.oficio.archivo_pdf
        self.post('Coordinador', 'delete')
        self.assertTrue(Oficio.objects.filter(pk=self.pk).exists())
        self.post('Informática', 'delete')
        self.assertFalse(Oficio.objects.filter(pk=self.pk).exists())
        self.assertTrue(archivo.storage.exists(archivo.name))
        baja = Oficio.history.filter(id=self.pk, history_type='-').get()
        self.assertEqual(baja.history_user, self.usuarios['Informática'])

    def test_personas_y_reportes(self):
        api = reverse('personas:api_ninos')
        self.assertEqual(self.client.get(api).status_code, 403)
        self.assertEqual(self.client.get(reverse('personas:nino_list')).status_code, 302)
        self.client.force_login(self.usuarios['Coordinación OPD'])
        self.assertEqual(self.client.post(api, {'nombre': 'Prueba'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('reportes:dashboard')).status_code, 403)
        self.client.force_login(self.usuarios['Informática'])
        Nino.objects.create(nombre='Ejemplo', apellido='Prueba')
        r = self.client.get(reverse('oficios:buscar_ninos'), {'q': 'Ejem'})
        self.assertEqual(len(r.json()), 1)
        self.assertEqual(self.client.get(reverse('reportes:dashboard')).status_code, 200)

    def test_respuesta_vacia_y_reasignacion_invalida(self):
        self.post('Coordinación OPD', 'enviar', nuevo_estado='asignado')
        self.post('Coordinación OPD', 'responder', respuesta='  ', fecha_hora='2026-12-12T12:00')
        self.assertFalse(self.oficio.respuestas.exists())
        self.assertEqual(self.oficio.estado, 'asignado')
        self.post('Informática', 'enviar', nuevo_estado='enviado', incompetencia='1')
        self.assertEqual(self.oficio.estado, 'asignado')

    def test_incompetencia_exige_ambas_validaciones(self):
        sede = Institucion.objects.create(nombre='O.P.D.N.N.A. SEDE')
        self.post('Coordinación OPD', 'enviar', nuevo_estado='incompetencia', incompetencia='1')
        self.assertEqual(self.oficio.institucion_id, sede.pk)
        self.post('Coordinación OPD', 'responder', respuesta='Informe', fecha_hora='2026-12-12T12:00')
        self.post('Coordinador', 'validar_coord')
        self.post('Coordinación OPD', 'enviar', nuevo_estado='enviado')
        self.assertEqual(self.oficio.estado, 'respondido')
        self.post('Director Niñez', 'validar_director')
        self.post('Coordinación OPD', 'enviar', nuevo_estado='enviado')
        self.assertEqual(self.oficio.estado, 'enviado')
