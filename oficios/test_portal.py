import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from core.models import Sector, UsuarioPerfil
from .models import Institucion, MovimientoOficio, Oficio, Respuesta


class PortalTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config = self.settings(MEDIA_ROOT=tmp.name)
        config.enable()
        self.addCleanup(config.disable)
        self.inst = Institucion.objects.create(nombre='Centro', tiene_internet=True)
        self.otra = Institucion.objects.create(nombre='Sur', tiene_internet=True)
        self.sin = Institucion.objects.create(nombre='Norte')
        self.user = get_user_model().objects.create_user('ana')
        self.par = get_user_model().objects.create_user('jose')
        self.perfil = UsuarioPerfil.objects.create(usuario=self.user, es_profesional=True)
        self.perfil.instituciones.add(self.inst, self.sin)
        UsuarioPerfil.objects.create(usuario=self.par, es_profesional=True, id_institucion=self.inst)
        self.oficio = Oficio.objects.create(
            institucion=self.inst, estado='asignado',
            archivo_pdf=SimpleUploadedFile('oficio.pdf', b'%PDF-1.4'))
        self.mov = MovimientoOficio.objects.create(
            oficio=self.oficio, estado_anterior='cargado', estado_nuevo='asignado',
            institucion=self.inst, archivo_pdf=SimpleUploadedFile('asignado.pdf', b'%PDF-1.4'))
        self.bandeja = reverse('oficios:bandeja')
        self.url = reverse('oficios:responder', args=[self.oficio.pk])
        self.datos = {'respuesta': 'Informe', 'institucion': self.inst.pk, 'asignacion': self.mov.pk}
        self.client.force_login(self.user)

    def test_ingreso_y_salida(self):
        self.client.logout()
        self.user.set_password('individual-de-prueba')
        self.user.save()
        datos = {'username': 'ana', 'password': 'individual-de-prueba'}
        with patch('core.auth_backends.check_password', return_value=True):
            self.assertFalse(self.client.login(**datos))
        r = self.client.post(reverse('login'), datos, follow=True)
        self.assertContains(r, 'Ver y responder')
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(self.bandeja).status_code, 302)

    def test_aislamiento(self):
        for inst, estado in [(self.otra, 'asignado'), (self.sin, 'asignado'),
                             (self.inst, 'cargado'), (self.inst, 'respondido')]:
            otro = Oficio.objects.create(institucion=inst, estado=estado)
            respuesta = reverse('oficios:responder', args=[otro.pk])
            self.assertEqual(self.client.get(respuesta).status_code, 404)
            self.assertEqual(self.client.post(respuesta, self.datos).status_code, 404)
        vista = self.client.get(self.bandeja)
        self.assertEqual(list(vista.context['page_obj']), [self.oficio])
        self.assertNotContains(vista, 'Norte')
        self.assertNotContains(vista, 'Sur')
        for ruta in ['/admin/', '/casos/', '/oficios/instituciones/', '/oficios/api/ninos/buscar/',
                     '/oficios/profesionales/', '/perfil/']:
            self.assertEqual(self.client.get(ruta).status_code, 403, ruta)
        for accion in ('validar-coord', 'asignar-caso', 'enviar', 'editar'):
            self.assertEqual(self.client.post(f'/oficios/{self.oficio.pk}/{accion}/').status_code, 403)

    def test_adjuntos(self):
        def abrir(tipo, pk):
            response = self.client.get(reverse('oficios:adjunto', args=[self.oficio.pk, tipo, pk]))
            if response.streaming:
                self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))
            return response
        self.assertEqual(abrir('original', self.oficio.pk).status_code, 200)
        self.assertEqual(abrir('movimiento', self.mov.pk).status_code, 200)
        self.assertEqual(abrir('respuesta', 1).status_code, 404)
        anterior = MovimientoOficio.objects.create(
            oficio=self.oficio, estado_nuevo='cargado', institucion=self.otra,
            archivo_pdf=SimpleUploadedFile('anterior.pdf', b'%PDF-1.4'))
        self.assertEqual(abrir('movimiento', anterior.pk).status_code, 404)
        self.perfil.instituciones.clear()
        self.assertEqual(abrir('original', self.oficio.pk).status_code, 404)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 404)

    def test_compartido_sin_suplantacion_ni_duplicado(self):
        self.assertContains(self.client.get(self.url), 'Abrir adjunto de la asignación')
        self.client.force_login(self.par)
        self.assertContains(self.client.get(self.bandeja), self.oficio.codigo)
        self.client.force_login(self.user)
        datos = dict(self.datos, id_profesional=self.par.pk,
                     fecha_hora='2000-01-01T00:00', id_institucion=self.otra.pk)
        self.assertRedirects(self.client.post(self.url, datos), self.bandeja)
        resp = Respuesta.objects.get()
        self.assertEqual((resp.id_usuario, resp.id_profesional, resp.id_institucion),
                         (self.user, self.user, self.inst))
        self.assertNotEqual(resp.fecha_hora.year, 2000)
        self.oficio.refresh_from_db()
        self.assertEqual(self.oficio.estado, 'respondido')
        self.assertTrue(self.oficio.movimientos.filter(usuario=self.user, estado_nuevo='respondido').exists())
        self.client.force_login(self.par)
        self.assertNotContains(self.client.get(self.bandeja), self.oficio.codigo)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 404)
        self.assertEqual(Respuesta.objects.count(), 1)

    def test_opciones_excluyentes(self):
        vista = self.client.get(self.url)
        for nombre in ('devolver', 'derivar'):
            self.assertContains(vista, f'name="{nombre}"', count=1)
        datos = dict(self.datos, devolver='on', derivar='on')
        self.assertContains(self.client.post(self.url, datos), 'Selecciona solo una opción')
        self.assertFalse(Respuesta.objects.exists())
        self.oficio.refresh_from_db()
        self.assertEqual(self.oficio.estado, 'asignado')

    def comprobar_retorno(self, opcion, estado):
        datos = {**self.datos, opcion: 'on', 'id_profesional': self.par.pk}
        resultado = self.client.post(self.url, datos, follow=True)
        self.assertContains(resultado, f'{estado} a Coordinación OPD')
        self.assertNotContains(resultado, 'enviada a validación')
        self.oficio.refresh_from_db()
        self.assertEqual(self.oficio.estado, estado)
        self.assertTrue(self.oficio.movimientos.filter(usuario=self.user, estado_nuevo=estado).exists())
        self.assertEqual(self.oficio.respuestas.get().id_profesional, self.user)
        self.client.force_login(self.par)
        self.assertNotContains(self.client.get(self.bandeja), self.oficio.codigo)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 404)
        opd = get_user_model().objects.create_user('opd')
        UsuarioPerfil.objects.create(usuario=opd, id_sector=Sector.objects.create(nombre='Coordinación OPD'))
        self.client.force_login(opd)
        inicio = self.client.get(reverse('core:home'))
        self.assertContains(inicio, self.oficio.codigo)
        self.assertIn(self.oficio, inicio.context[f'ultimos_{estado}s'])
        self.client.post(reverse('oficios:enviar', args=[self.oficio.pk]),
                         {'nuevo_estado': 'asignado', 'institucion': self.otra.pk})
        self.oficio.refresh_from_db()
        self.assertEqual((self.oficio.estado, self.oficio.institucion), ('asignado', self.otra))

    def test_devolver_a_opd(self):
        self.comprobar_retorno('devolver', 'devuelto')

    def test_derivar_a_opd(self):
        self.comprobar_retorno('derivar', 'derivado')

    def test_desactivar_internet(self):
        self.inst.tiene_internet = False
        self.inst.save()
        self.assertContains(self.client.get(self.bandeja), 'No tenés instituciones')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 404)

    def test_reasignacion_entre_instituciones_propias(self):
        self.perfil.instituciones.add(self.otra)
        self.oficio.institucion = self.otra
        self.oficio.save()
        self.assertRedirects(self.client.post(self.url, self.datos), self.bandeja)
        self.assertFalse(Respuesta.objects.exists())

    def test_activar_y_asignar_desde_opd(self):
        opd = get_user_model().objects.create_user('opd')
        UsuarioPerfil.objects.create(usuario=opd, id_sector=Sector.objects.create(nombre='Coordinación OPD'))
        self.client.force_login(opd)
        editar = reverse('oficios:institucion_update', args=[self.sin.pk])
        self.assertContains(self.client.get(editar), 'Cuenta con internet')
        self.assertEqual(self.client.post(editar, {'nombre': self.sin.nombre, 'tiene_internet': 'on'}).status_code, 302)
        nuevo = Oficio.objects.create(institucion=self.sin)
        self.client.post(reverse('oficios:enviar', args=[nuevo.pk]), {'nuevo_estado': 'asignado'})
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.bandeja), nuevo.codigo)
        self.client.force_login(self.par)
        self.assertNotContains(self.client.get(self.bandeja), nuevo.codigo)

    def test_pdf(self):
        datos = dict(self.datos, respuesta='')
        self.assertContains(self.client.post(self.url, datos), 'Ingrese observaciones')
        datos['respuesta_pdf'] = SimpleUploadedFile('falso.pdf', b'datos')
        self.assertContains(self.client.post(self.url, datos), 'PDF válido')
        datos['respuesta_pdf'] = SimpleUploadedFile('informe.pdf', b'%PDF-1.4')
        self.assertRedirects(self.client.post(self.url, datos), self.bandeja)
        self.assertTrue(Respuesta.objects.get().respuesta_pdf)
