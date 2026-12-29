from django.views.generic import ListView, CreateView, DetailView, UpdateView, DeleteView, View
from django.urls import reverse_lazy
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect

from .models import Institucion
from .forms_institucion import InstitucionForm
from .permissions import SECTORES, sector, CoordinacionOPDWriteBlockMixin, CoordinacionOPDContextMixin, permisos


class InstitucionListView(CoordinacionOPDContextMixin, LoginRequiredMixin, ListView):
    model = Institucion
    template_name = 'oficios/institucion_list.html'
    context_object_name = 'instituciones'
    paginate_by = 10
    ordering = ['nombre']

    def get_queryset(self):
        qs = super().get_queryset().order_by('nombre')
        q = (self.request.GET.get('q') or '').strip()
        if q:
            qs = qs.filter(
                Q(nombre__icontains=q) |
                Q(email__icontains=q) |
                Q(direccion__icontains=q)
            )
        return qs


class InstitucionCreateView(CoordinacionOPDWriteBlockMixin, LoginRequiredMixin, CreateView):
    model = Institucion
    form_class = InstitucionForm
    template_name = 'oficios/institucion_form.html'
    success_url = reverse_lazy('oficios:institucion_list')
    redirect_url_name = 'oficios:institucion_list'

    def form_valid(self, form):
        messages.success(self.request, 'La institucion fue creada correctamente.')
        return super().form_valid(form)


class InstitucionUpdateView(LoginRequiredMixin, UpdateView):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and sector(request.user) not in SECTORES:
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)

    model = Institucion
    form_class = InstitucionForm
    template_name = 'oficios/institucion_form.html'
    success_url = reverse_lazy('oficios:institucion_list')
    redirect_url_name = 'oficios:institucion_list'

    def form_valid(self, form):
        messages.success(self.request, 'La institucion fue actualizada correctamente.')
        return super().form_valid(form)


class InstitucionDetailView(CoordinacionOPDContextMixin, LoginRequiredMixin, DetailView):
    model = Institucion
    template_name = 'oficios/institucion_detail.html'
    context_object_name = 'institucion'


class InstitucionDeleteView(CoordinacionOPDWriteBlockMixin, LoginRequiredMixin, DeleteView):
    model = Institucion
    template_name = 'oficios/institucion_confirm_delete.html'
    success_url = reverse_lazy('oficios:institucion_list')
    redirect_url_name = 'oficios:institucion_list'

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        # Evitar intentar borrar si hay oficios asociados (FK PROTECT)
        try:
            from .models import Oficio
            total = Oficio.objects.filter(institucion=self.object).count()
        except Exception:
            total = 0
        if total > 0:
            messages.error(request, f'No se puede eliminar porque tiene {total} oficio(s) asociado(s).')
            return redirect('oficios:institucion_detail', pk=self.object.pk)
        return super().post(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        self.object = self.get_object()
        try:
            response = super().delete(request, *args, **kwargs)
            messages.success(self.request, 'La institucion fue eliminada correctamente.')
            return response
        except ProtectedError:
            try:
                from .models import Oficio
                total = Oficio.objects.filter(institucion=self.object).count()
            except Exception:
                total = 0
            messages.error(
                request,
                f'No se puede eliminar porque tiene {total} oficio(s) asociado(s).'
            )
            return redirect('oficios:institucion_detail', pk=self.object.pk)


class InstitucionQuickCreateAPIView(View):
    """Crea una institución por AJAX desde el formulario de oficio."""

    def post(self, request, *args, **kwargs):
        if not request.user.is_authenticated or not permisos(request.user)['gestion']:
            return JsonResponse({'ok': False, 'error': 'Acceso no permitido.'}, status=403)
        form = InstitucionForm(request.POST)
        if not form.is_valid():
            return JsonResponse({'ok': False, 'errors': form.errors}, status=400)
        institucion = form.save()
        return JsonResponse({
            'ok': True,
            'item': {
                'id': institucion.pk,
                'nombre': institucion.nombre,
            },
        }, status=201)
