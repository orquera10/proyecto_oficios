from datetime import timedelta
from unittest.mock import patch

from django.test import RequestFactory, TestCase
from django.utils import timezone

from oficios.models import Oficio
from .views import DashboardView


class DashboardTests(TestCase):
    def setUp(self):
        self.now = timezone.now()

    def panel(self):
        view = DashboardView()
        view.setup(RequestFactory().get('/'))
        with patch('reportes.views.timezone.now', return_value=self.now):
            return view.get_context_data()

    def test_vencimientos_por_hora_y_estado(self):
        for dias in (-1, 2):
            Oficio.objects.create(estado='enviado', fecha_vencimiento=self.now + timedelta(days=dias))
        Oficio.objects.create(estado='derivado', fecha_vencimiento=self.now - timedelta(seconds=1))
        Oficio.objects.create(estado='incompetencia')
        Oficio.objects.create(fecha_vencimiento=self.now + timedelta(days=7, seconds=1))
        inicio = Oficio.objects.create(fecha_vencimiento=self.now)
        fin = Oficio.objects.create(estado='respondido', fecha_vencimiento=self.now + timedelta(days=7))
        ctx = self.panel()
        self.assertEqual(ctx['kpis']['vencidos'], 1)
        self.assertEqual(ctx['kpis']['proximos'], 2)
        self.assertEqual(ctx['kpis']['pendientes'], 4)
        self.assertEqual(list(ctx['oficios_proximos_vencer']), [inicio, fin])

    def test_listado_muestra_solo_los_cinco_mas_urgentes(self):
        oficios = [Oficio.objects.create(fecha_vencimiento=self.now + timedelta(hours=h))
                   for h in range(6, 0, -1)]
        ctx = self.panel()
        self.assertEqual(ctx['kpis']['proximos'], 6)
        self.assertEqual(list(ctx['oficios_proximos_vencer']), oficios[:0:-1])
