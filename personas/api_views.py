from django.views import View
from oficios.permissions import permisos
from django.http import JsonResponse
from django.db.models import Q
from django.urls import reverse
from .models import Nino, Parte
from .forms import NinoForm, ParteForm

class PersonasAPIView(View):
    def dispatch(self, request, *args, **kwargs):
        permiso = 'lectura' if request.method in ('GET', 'HEAD') else 'gestion'
        if not permisos(request.user)[permiso]:
            return JsonResponse({'error': 'Acceso no permitido.'}, status=403)
        return super().dispatch(request, *args, **kwargs)


class NinoAPIView(PersonasAPIView):
    """API view para obtener la lista de niños con búsqueda"""
    def get(self, request, *args, **kwargs):
        search = request.GET.get('search', '').strip()
        exclude_caso_id = request.GET.get('exclude_caso_id', '').strip()
        exclude_pk = int(exclude_caso_id) if exclude_caso_id.isdigit() else None
        
        # Construir la consulta de búsqueda
        query = Q()
        if search:
            query &= (
                Q(nombre__icontains=search) |
                Q(apellido__icontains=search) |
                Q(dni__icontains=search)
            )
        
        # Obtener los niños que coincidan con la búsqueda y sus casos existentes
        ninos = (
            Nino.objects.filter(query)
            .prefetch_related('casos')
            .order_by('apellido', 'nombre')
        )
        
        # Preparar los datos para la respuesta JSON
        data = []
        for nino in ninos:
            casos_nino = sorted(nino.casos.all(), key=lambda c: c.creado, reverse=True)
            if exclude_pk is not None:
                casos_nino = [c for c in casos_nino if c.pk != exclude_pk]
            data.append({
                'id': nino.id_ninos,  # Usamos id_ninos en lugar de id
                'nombre': nino.nombre,
                'apellido': nino.apellido,
                'dni': nino.dni or '',
                'casos_existentes': [
                    {
                        'id': caso.pk,
                        'codigo': caso.codigo or f'Caso {caso.pk}',
                        'estado': caso.get_estado_display(),
                        'url': reverse('casos:detail', kwargs={'pk': caso.pk}),
                    }
                    for caso in casos_nino
                ],
            })
        
        return JsonResponse(data, safe=False)

    def post(self, request, *args, **kwargs):
        form = NinoForm(request.POST)
        if not form.is_valid():
            return JsonResponse({'ok': False, 'errors': form.errors}, status=400)

        nino = form.save()
        return JsonResponse({
            'ok': True,
            'item': {
                'id': nino.id_ninos,
                'nombre': nino.nombre,
                'apellido': nino.apellido,
                'dni': nino.dni or '',
                'casos_existentes': [],
            }
        }, status=201)

class ParteAPIView(PersonasAPIView):
    """API view para obtener la lista de partes con búsqueda"""
    def get(self, request, *args, **kwargs):
        search = request.GET.get('search', '').strip()

        query = Q()
        if search:
            query &= (
                Q(nombre__icontains=search) |
                Q(apellido__icontains=search) |
                Q(dni__icontains=search)
            )

        partes = Parte.objects.filter(query).order_by('apellido', 'nombre')

        data = [{
            'id': parte.id_partes,
            'nombre': parte.nombre,
            'apellido': parte.apellido,
            'dni': parte.dni or '',
        } for parte in partes]

        return JsonResponse(data, safe=False)

    def post(self, request, *args, **kwargs):
        form = ParteForm(request.POST)
        if not form.is_valid():
            return JsonResponse({'ok': False, 'errors': form.errors}, status=400)

        parte = form.save()
        return JsonResponse({
            'ok': True,
            'item': {
                'id': parte.id_partes,
                'nombre': parte.nombre,
                'apellido': parte.apellido,
                'dni': parte.dni or '',
            }
        }, status=201)
