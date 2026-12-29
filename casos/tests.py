from pathlib import Path

from django.test import SimpleTestCase, TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from personas.models import Nino
from oficios.models import Oficio
from core.models import Sector, UsuarioPerfil
from .models import Caso
from .filters import CasoFilter


class CasoFilterTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='filtros_casos')
        UsuarioPerfil.objects.create(usuario=self.user, id_sector=Sector.objects.create(nombre='Despacho Niñez'))
        self.caso = Caso.objects.create(usuario=self.user)
        self.caso.ninos.add(
            Nino.objects.create(nombre='Ana', apellido='Prueba', dni='51.108.431'),
            Nino.objects.create(nombre='Luis', apellido='Prueba', dni='52123456'),
        )
        self.otro = Caso.objects.create(usuario=self.user)

    def test_search_by_case_identifier(self):
        for value in (self.caso.codigo, self.caso.codigo.lower()):
            with self.subTest(value=value):
                self.assertEqual(list(CasoFilter({'busqueda': value}).qs), [self.caso])

    def test_filter_by_dni_with_or_without_separators(self):
        for value in ('51108431', '51.108.431', '51 108 431', '52.123.456'):
            with self.subTest(value=value):
                self.assertEqual(list(CasoFilter({'dni_nino': value}).qs), [self.caso])

    def test_empty_unknown_and_combined_filters(self):
        self.assertEqual(CasoFilter({'dni_nino': ''}).qs.count(), 2)
        for value in ('51108', '99999999', '...'):
            self.assertFalse(CasoFilter({'dni_nino': value}).qs.exists())
        self.assertFalse(CasoFilter({'dni_nino': '51108431', 'estado': 'CERRADO'}).qs.exists())

    def test_filtered_list(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('casos:list'), {'dni_nino': '51108431'})
        self.assertContains(response, 'name="dni_nino"')
        self.assertContains(response, '<legend>Niño/a relacionado</legend>', html=True)
        self.assertContains(response, self.caso.codigo)
        self.assertNotContains(response, self.otro.codigo)

    def test_related_office_filters_match_same_document_without_duplicate_cases(self):

        oficio = Oficio.objects.create(caso=self.caso, codigo='OF-00010-2026', numero_interno='007543')
        Oficio.objects.create(caso=self.caso, numero_interno='007543')
        Oficio.objects.create(caso=self.otro, numero_interno='9999')
        Oficio.objects.create(caso=self.otro, numero_interno='007543')
        Oficio.objects.create(numero_interno='007543')
        self.assertEqual(set(CasoFilter({'numero_interno': '7543'}).qs), {self.caso, self.otro})
        for codigo in (oficio.codigo, oficio.codigo.lower(), '00010'):
            self.assertEqual(list(CasoFilter({'codigo_oficio': codigo}).qs), [self.caso])
        data = {'codigo_oficio': oficio.codigo, 'numero_interno': '007543'}
        self.assertEqual(list(CasoFilter(data).qs), [self.caso])
        Oficio.objects.create(caso=self.caso, numero_interno='9999')
        self.assertFalse(CasoFilter({**data, 'numero_interno': '9999'}).qs.exists())
        self.assertFalse(CasoFilter({**data, 'estado': 'CERRADO'}).qs.exists())
        self.assertFalse(CasoFilter({'codigo_oficio': 'no-existe'}).qs.exists())
        self.client.force_login(self.user)
        response = self.client.get(reverse('casos:list'), data)
        self.assertContains(response, 'name="codigo_oficio"')
        self.assertContains(response, 'name="numero_interno"')
        self.assertContains(response, self.caso.codigo)
        self.assertNotContains(response, self.otro.codigo)



class CasoFormTemplateTests(SimpleTestCase):
    def test_create_case_template_uses_observaciones_for_referente_resguardo(self):
        template_path = Path(__file__).resolve().parent / 'templates' / 'casos' / 'caso_form.html'
        content = template_path.read_text(encoding='utf-8')

        self.assertIn('name="partes-${index}-observaciones"', content)
        self.assertIn("value=\"${parte.observaciones || ''}\"", content)

    def test_case_detail_template_shows_relation_and_observaciones_separately(self):
        template_path = Path(__file__).resolve().parent / 'templates' / 'casos' / 'caso_detail.html'
        content = template_path.read_text(encoding='utf-8')

        self.assertIn('{{ relacion.tipo_relacion|default:"-" }}', content)
        self.assertIn('{{ relacion.observaciones|default:"-" }}', content)


class EstadoCasoTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='estado')
        self.caso = Caso.objects.create(usuario=self.user)

    def assertEstado(self, caso, estado):
        caso.refresh_from_db()
        self.assertEqual(caso.estado, estado)

    def test_mover_y_desvincular_actualiza_ambos_casos(self):
        otro = Caso.objects.create(usuario=self.user)
        Oficio.objects.create(caso=self.caso, estado='enviado')
        self.assertEstado(self.caso, 'CERRADO')
        pendiente = Oficio.objects.create(caso=self.caso, estado='asignado')
        self.assertEstado(self.caso, 'EN_PROCESO')
        pendiente.caso = otro
        pendiente.save(update_fields=['caso'])
        self.assertEstado(self.caso, 'CERRADO')
        self.assertEstado(otro, 'EN_PROCESO')
        pendiente.caso = None
        pendiente.save(update_fields=['caso'])
        self.assertEstado(otro, 'ABIERTO')

    def test_enviar_y_eliminar(self):
        oficio = Oficio.objects.create(caso=self.caso)
        self.assertEstado(self.caso, 'EN_PROCESO')
        oficio.estado = 'enviado'
        oficio.save()
        self.assertEstado(self.caso, 'CERRADO')
        Oficio.objects.filter(caso=self.caso).delete()
        self.assertEstado(self.caso, 'ABIERTO')


class NinoCasoExistenteAPITests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='nino_caso_api')
        UsuarioPerfil.objects.create(
            usuario=self.user,
            id_sector=Sector.objects.create(nombre='Despacho Niñez'),
        )
        self.caso = Caso.objects.create(usuario=self.user)
        self.nino_con_caso = Nino.objects.create(nombre='Mateo', apellido='Gomez', dni='50111222')
        self.nino_sin_caso = Nino.objects.create(nombre='Sofia', apellido='Gomez', dni='50333444')
        self.caso.ninos.add(self.nino_con_caso)

    def test_api_ninos_informa_casos_existentes_y_excluye_caso_actual(self):
        self.client.force_login(self.user)
        url = reverse('personas:api_ninos')

        response = self.client.get(url, {'search': 'Gomez'})
        self.assertEqual(response.status_code, 200)
        items = {item['id']: item for item in response.json()}

        self.assertEqual(items[self.nino_sin_caso.id_ninos]['casos_existentes'], [])
        self.assertEqual(
            items[self.nino_con_caso.id_ninos]['casos_existentes'],
            [{
                'id': self.caso.pk,
                'codigo': self.caso.codigo,
                'estado': self.caso.get_estado_display(),
                'url': reverse('casos:detail', kwargs={'pk': self.caso.pk}),
            }],
        )

        response_excluido = self.client.get(url, {'search': 'Gomez', 'exclude_caso_id': self.caso.pk})
        self.assertEqual(response_excluido.status_code, 200)
        items_excluido = {item['id']: item for item in response_excluido.json()}
        self.assertEqual(items_excluido[self.nino_con_caso.id_ninos]['casos_existentes'], [])

    def test_caso_form_template_incluye_dialog_nino_con_caso(self):
        template_path = Path(__file__).resolve().parent / 'templates' / 'casos' / 'caso_form.html'
        content = template_path.read_text(encoding='utf-8')
        self.assertIn('<dialog id="ninoCasoExistenteDialog"', content)
        self.assertIn('ninoCasoExistenteDialog.showModal()', content)

