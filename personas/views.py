from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from oficios.permissions import permisos, SectorRequeridoMixin

from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, DetailView
from .filters import NinoFilter, ParteFilter
from oficios.models import Oficio
from oficios.filters import OficioFilter
from .models import Nino, Parte
from .forms import NinoForm, ParteForm


class GestionPersonasMixin(SectorRequeridoMixin):
    permiso = 'gestion'
    http_method_names = ['get', 'post', 'head', 'options']


@login_required
def personas_home(request):
    if not permisos(request.user)['lectura']:
        raise PermissionDenied
    context = {
        'ninos_url': reverse_lazy('personas:nino_list'),
        'partes_url': reverse_lazy('personas:parte_list'),
        'can_manage_personas': permisos(request.user)['gestion'],
    }
    return render(request, 'personas/home.html', context)

# Vistas para el modelo Nino
class NinoListView(SectorRequeridoMixin, ListView):
    model = Nino
    template_name = 'personas/nino_list.html'
    context_object_name = 'ninos'
    paginate_by = 10
    ordering = ['apellido', 'nombre']

    def get_queryset(self):
        base_qs = super().get_queryset().order_by('apellido', 'nombre')
        self.filterset = NinoFilter(self.request.GET, queryset=base_qs)
        return self.filterset.qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter'] = getattr(self, 'filterset', NinoFilter(self.request.GET, queryset=self.get_queryset()))
        context['can_manage_personas'] = permisos(self.request.user)['gestion']
        return context

class NinoCreateView(GestionPersonasMixin, SuccessMessageMixin, CreateView):
    model = Nino
    form_class = NinoForm
    template_name = 'personas/nino_form.html'
    success_url = reverse_lazy('personas:nino_list')
    success_message = _("El niño ha sido creado exitosamente.")

class NinoUpdateView(GestionPersonasMixin, SuccessMessageMixin, UpdateView):
    model = Nino
    form_class = NinoForm
    template_name = 'personas/nino_form.html'
    success_url = reverse_lazy('personas:nino_list')
    success_message = _("El niño ha sido actualizado exitosamente.")

class NinoDetailView(SectorRequeridoMixin, DetailView):
    model = Nino
    template_name = 'personas/nino_detail.html'
    context_object_name = 'nino'
    
    def get_queryset(self):
        return super().get_queryset().prefetch_related('casos')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Obtener los casos relacionados con el niño
        casos = self.object.casos.all().select_related('usuario').order_by('-creado')
        
        context['casos'] = casos
        
        # Agregar parámetros para la paginación si es necesario
        get_copy = self.request.GET.copy()
        if 'page' in get_copy:
            del get_copy['page']
        context['get_copy'] = get_copy
        context['can_manage_personas'] = permisos(self.request.user)['gestion']
        
        return context

class NinoDeleteView(GestionPersonasMixin, DeleteView):
    model = Nino
    template_name = 'personas/nino_confirm_delete.html'
    success_url = reverse_lazy('personas:nino_list')
    success_message = _("El ni??o ha sido eliminado exitosamente.")

    def _tiene_caso(self, obj):
        try:
            from casos.models import CasoNino
            return CasoNino.objects.filter(nino=obj).exists()
        except Exception:
            return obj.casos.exists()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        self.object = self.get_object()
        context['tiene_caso'] = self._tiene_caso(self.object)
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self._tiene_caso(self.object):
            messages.error(self.request, 'No se puede eliminar el nino porque esta asociado a un caso.')
            return redirect('personas:nino_detail', pk=self.object.pk)
        messages.success(self.request, self.success_message)
        return super().post(request, *args, **kwargs)

# Vistas para el modelo Parte
class ParteListView(SectorRequeridoMixin, ListView):
    model = Parte
    template_name = 'personas/parte_list.html'
    context_object_name = 'partes'
    paginate_by = 10
    ordering = ['apellido', 'nombre']

    def get_queryset(self):
        base_qs = super().get_queryset().order_by('apellido', 'nombre')
        self.filterset = ParteFilter(self.request.GET, queryset=base_qs)
        return self.filterset.qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter'] = getattr(self, 'filterset', ParteFilter(self.request.GET, queryset=self.get_queryset()))
        context['can_manage_personas'] = permisos(self.request.user)['gestion']
        return context

class ParteCreateView(GestionPersonasMixin, SuccessMessageMixin, CreateView):
    model = Parte
    form_class = ParteForm
    template_name = 'personas/parte_form.html'
    success_url = reverse_lazy('personas:parte_list')
    success_message = _("La parte ha sido creada exitosamente.")

class ParteUpdateView(GestionPersonasMixin, SuccessMessageMixin, UpdateView):
    model = Parte
    form_class = ParteForm
    template_name = 'personas/parte_form.html'
    success_url = reverse_lazy('personas:parte_list')
    success_message = _("La parte ha sido actualizada exitosamente.")

class ParteDetailView(SectorRequeridoMixin, DetailView):
    model = Parte
    template_name = 'personas/parte_detail.html'
    context_object_name = 'parte'
    
    def get_queryset(self):
        return super().get_queryset().prefetch_related('casos')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Obtener los casos relacionados con la parte
        casos = self.object.casos.all().select_related('usuario').order_by('-creado')
        
        context['casos'] = casos
        
        # Agregar parámetros para la paginación si es necesario
        get_copy = self.request.GET.copy()
        if 'page' in get_copy:
            del get_copy['page']
        context['get_copy'] = get_copy
        context['can_manage_personas'] = permisos(self.request.user)['gestion']
        
        return context

class ParteDeleteView(GestionPersonasMixin, DeleteView):
    model = Parte
    template_name = 'personas/parte_confirm_delete.html'
    success_url = reverse_lazy('personas:parte_list')
    success_message = _("La parte ha sido eliminada exitosamente.")

    def _tiene_caso(self, obj):
        try:
            from casos.models import CasoParte
            return CasoParte.objects.filter(parte=obj).exists()
        except Exception:
            return obj.casos.exists()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        self.object = self.get_object()
        context['tiene_caso'] = self._tiene_caso(self.object)
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self._tiene_caso(self.object):
            messages.error(self.request, 'No se puede eliminar la parte porque esta asociada a un caso.')
            return redirect('personas:parte_detail', pk=self.object.pk)
        messages.success(self.request, self.success_message)
        return super().post(request, *args, **kwargs)
