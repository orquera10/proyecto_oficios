from django.contrib.auth import get_user_model
from django.views.generic import ListView, CreateView, DetailView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.contrib import messages
from django.shortcuts import redirect
from django.db.models import Q

from .permissions import SectorRequeridoMixin
from .models import Respuesta
from django.db import transaction
from .forms_profesional import ProfesionalForm


User = get_user_model()


class ProfesionalListView(SectorRequeridoMixin, ListView):
    model = User
    template_name = 'oficios/profesional_list.html'
    context_object_name = 'profesionales'
    paginate_by = 10

    def get_queryset(self):
        qs = (
            User.objects.filter(perfil__es_profesional=True)
            .select_related('perfil', 'perfil__id_institucion')
            .prefetch_related('perfil__instituciones')
            .order_by('first_name', 'last_name', 'username')
        )
        q = (self.request.GET.get('q') or '').strip()
        if q:
            qs = qs.filter(
                Q(username__icontains=q) |
                Q(first_name__icontains=q) |
                Q(last_name__icontains=q) |
                Q(perfil__id_institucion__nombre__icontains=q) |
                Q(perfil__instituciones__nombre__icontains=q)
            ).distinct()
        return qs


class ProfesionalCreateView(SectorRequeridoMixin, CreateView):
    permiso = 'gestion'
    model = User
    form_class = ProfesionalForm
    template_name = 'oficios/profesional_form.html'
    success_url = reverse_lazy('oficios:profesional_list')

    def form_valid(self, form):
        messages.success(self.request, 'El profesional fue creado correctamente.')
        return super().form_valid(form)


class ProfesionalUpdateView(SectorRequeridoMixin, UpdateView):
    permiso = 'gestion'
    model = User
    form_class = ProfesionalForm
    template_name = 'oficios/profesional_form.html'
    success_url = reverse_lazy('oficios:profesional_list')

    def get_queryset(self):
        return User.objects.filter(perfil__es_profesional=True)

    def form_valid(self, form):
        messages.success(self.request, 'El profesional fue actualizado correctamente.')
        return super().form_valid(form)


class ProfesionalDetailView(SectorRequeridoMixin, DetailView):
    model = User
    template_name = 'oficios/profesional_detail.html'
    context_object_name = 'profesional'

    def get_queryset(self):
        return User.objects.filter(perfil__es_profesional=True).select_related('perfil', 'perfil__id_institucion').prefetch_related('perfil__instituciones')


class ProfesionalDeleteView(SectorRequeridoMixin, DeleteView):
    permiso = 'eliminar'
    model = User
    template_name = 'oficios/profesional_confirm_delete.html'
    success_url = reverse_lazy('oficios:profesional_list')

    def get_queryset(self):
        return User.objects.filter(perfil__es_profesional=True)

    http_method_names = ['get', 'post', 'head', 'options']

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        total = Respuesta.objects.filter(id_profesional=self.object).count()
        if total > 0:
            messages.error(request, f'No se puede eliminar porque tiene {total} respuesta(s) asociada(s).')
            return redirect('oficios:profesional_detail', pk=self.object.pk)
        messages.success(request, 'El profesional fue eliminado correctamente.')
        return super().post(request, *args, **kwargs)
