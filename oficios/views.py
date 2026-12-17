from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, CreateView, DetailView, UpdateView, DeleteView, View
from django.urls import reverse_lazy, reverse
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse, HttpResponseRedirect, FileResponse, Http404
from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.views.decorators.cache import never_cache
from personas.models import Nino
from django.conf import settings
from django.core.mail import EmailMessage
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction, IntegrityError
import uuid
from django.db.models import Q, F
from django.views.decorators.http import require_http_methods
import logging
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.shortcuts import render

from .models import (
    Oficio, OficioMPA, OficioJudicial, Nota, Institucion, Caratula, Juzgado, MovimientoOficio, Respuesta
)
from casos.models import Caso
from .forms import OficioForm, OficioUpdateForm, OficioMPAForm, OficioJudicialForm, NotaForm
from .forms_respuesta import RespuestaForm
from .filters import OficioFilter
from .permissions import (
    acciones, permisos, SectorRequeridoMixin, instituciones_en_linea, pendientes_profesional,
)

logger = logging.getLogger(__name__)


def registrar_cambio(oficio, user, detalle, archivo=None):
    MovimientoOficio.objects.create(
        oficio=oficio, usuario=user, estado_anterior=oficio.estado, estado_nuevo=oficio.estado,
        validado_coord=oficio.validado_coord, validado_director=oficio.validado_director,
        institucion=oficio.institucion, detalle=detalle, archivo_pdf=archivo,
    )


@login_required
@require_http_methods(['GET'])
def bandeja_profesional(request):
    if not getattr(request, 'es_profesional', False):
        raise PermissionDenied
    pendientes = pendientes_profesional(request.user).select_related('institucion').order_by(
        F('fecha_vencimiento').asc(nulls_last=True), '-pk')
    return render(request, 'oficios/bandeja_profesional.html', {
        'hide_navbar': True,
        'instituciones': instituciones_en_linea(request.user),
        'page_obj': Paginator(pendientes, 20).get_page(request.GET.get('page')),
        'ahora': timezone.now(),
    })


def ultima_asignacion(oficio):
    return oficio.movimientos.filter(
        estado_nuevo='asignado', institucion=oficio.institucion
    ).exclude(estado_anterior='asignado').order_by('-pk').first()


@login_required
@never_cache
@require_http_methods(['GET'])
def adjunto(request, pk, tipo, referencia):
    """Resolver el archivo por su relación con el oficio, nunca desde una ruta del cliente."""
    if getattr(request, 'es_profesional', False):
        oficio = get_object_or_404(pendientes_profesional(request.user), pk=pk)
        if tipo == 'movimiento':
            asignacion = ultima_asignacion(oficio)
            if not asignacion or asignacion.pk != referencia:
                raise Http404
        elif tipo != 'original':
            raise Http404
    elif permisos(request.user)['lectura']:
        oficio = get_object_or_404(Oficio, pk=pk)
    else:
        raise PermissionDenied
    if tipo == 'original' and referencia == oficio.pk:
        archivo = oficio.archivo_pdf
    elif tipo == 'movimiento':
        archivo = get_object_or_404(oficio.movimientos, pk=referencia).archivo_pdf
    elif tipo == 'respuesta':
        archivo = get_object_or_404(oficio.respuestas, pk=referencia).respuesta_pdf
    else:
        raise Http404
    if not archivo:
        raise Http404
    pdf = archivo.name.lower().endswith('.pdf')
    descargar = not pdf or request.GET.get('descargar') == '1'
    try:
        flujo = archivo.open('rb')
    except FileNotFoundError:
        raise Http404 from None
    try:
        # Acción 4 distingue una consulta de un alta, modificación o baja.
        evento = 'Descarga' if descargar else 'Consulta'
        LogEntry.objects.create(
            user=request.user, content_type=ContentType.objects.get_for_model(Oficio),
            object_id=str(pk), object_repr=str(oficio), action_flag=4,
            change_message=f'{evento} de adjunto {tipo} #{referencia}',
        )
        return FileResponse(flujo, as_attachment=descargar,
                            content_type='application/pdf' if pdf else 'application/octet-stream')
    except Exception:
        flujo.close()
        raise


@login_required
def buscar_ninos(request):
    """
    Vista para buscar niños por nombre, apellido o documento.
    Devuelve resultados en formato JSON para ser usados en autocompletado.
    """
    if not permisos(request.user)['lectura']:
        raise PermissionDenied
    query = request.GET.get('q', '').strip()
    
    if not query or len(query) < 2:
        return JsonResponse([], safe=False)
    
    # Buscar por nombre, apellido o documento
    ninos = Nino.objects.filter(
        Q(nombre__icontains=query) |
        Q(apellido__icontains=query) |
        Q(dni__icontains=query)
    ).distinct()[:10]  # Limitar a 10 resultados
    
    # Preparar los datos para la respuesta JSON
    results = [{
        'id': nino.pk,
        'nombres': nino.nombre,
        'apellidos': nino.apellido,
        'documento_identidad': nino.dni or '',
        'fecha_nacimiento': nino.fecha_nac.strftime('%d/%m/%Y') if nino.fecha_nac else ''
    } for nino in ninos]
    
    return JsonResponse(results, safe=False)


@login_required
def referencias_home(request):
    if not permisos(request.user)['lectura']:
        raise PermissionDenied
    context = {
        'juzgados_url': reverse_lazy('oficios:juzgado_list'),
        'instituciones_url': reverse_lazy('oficios:institucion_list'),
        'categorias_url': reverse_lazy('oficios:categoria_list'),
        'profesionales_url': reverse_lazy('oficios:profesional_list'),
        'can_manage_referencias': permisos(request.user)['gestion'],
    }
    return render(request, 'oficios/referencias_home.html', context)

# Vista de listado de oficios
class OficioListView(SectorRequeridoMixin, ListView):
    model = Oficio
    template_name = 'oficios/oficio_list.html'
    context_object_name = 'oficios'
    paginate_by = 20
    
    def get_queryset(self):
        queryset = super().get_queryset()
        self.filterset = OficioFilter(self.request.GET, queryset=queryset)
        # Orden por fecha de vencimiento ascendente (nulos al final), luego por emisiÃƒÂ³n desc
        return (
            self.filterset.qs
            .select_related('institucion', 'juzgado', 'usuario')
            .order_by(F('fecha_vencimiento').asc(nulls_last=True), '-fecha_emision')
        )
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        context['now'] = now
        context['filter'] = getattr(self, 'filterset', OficioFilter(queryset=self.get_queryset()))
        try:
            qs = self.filterset.qs if hasattr(self, 'filterset') else self.get_queryset()
            context['total_vencidos'] = qs.filter(fecha_vencimiento__lt=now).exclude(estado='enviado').count()
            context['total_asignados'] = qs.filter(estado='asignado').count()
            context['total_respondidos'] = qs.filter(estado='respondido').count()
            context['total_enviados'] = qs.filter(estado='enviado').count()
        except Exception:
            context['total_vencidos'] = 0
            context['total_asignados'] = 0
            context['total_respondidos'] = 0
            context['total_enviados'] = 0
        return context


class OficioEstadoListView(SectorRequeridoMixin, ListView):
    model = Oficio
    template_name = 'oficios/oficio_list.html'
    context_object_name = 'oficios'
    paginate_by = 20

    def get_queryset(self):
        estado = self.kwargs.get('estado')
        base_qs = Oficio.objects.select_related('institucion', 'juzgado', 'usuario').filter(estado=estado)
        # Aplicar filtros enviados por GET sobre el queryset ya filtrado por estado
        self.filterset = OficioFilter(self.request.GET, queryset=base_qs)
        return self.filterset.qs.order_by(F('fecha_vencimiento').asc(nulls_last=True), '-fecha_emision')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        context['now'] = now
        # Reusar el mismo formulario de filtros, mostrando el filterset aplicado
        estado = self.kwargs.get('estado')
        context['filter'] = getattr(self, 'filterset', OficioFilter(self.request.GET, queryset=self.get_queryset()))
        context['estado_actual'] = estado
        try:
            qs = self.filterset.qs if hasattr(self, 'filterset') else self.get_queryset()
            context['total_vencidos'] = qs.filter(fecha_vencimiento__lt=now).exclude(estado='enviado').count()
            context['total_asignados'] = qs.filter(estado='asignado').count()
            context['total_respondidos'] = qs.filter(estado='respondido').count()
            context['total_enviados'] = qs.filter(estado='enviado').count()
        except Exception:
            context['total_vencidos'] = 0
            context['total_asignados'] = 0
            context['total_respondidos'] = 0
            context['total_enviados'] = 0
        return context

class DocumentoTipoSelectView(LoginRequiredMixin, View):
    template_name = 'oficios/documento_tipo_select.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not permisos(request.user)['gestion']:
            messages.error(request, 'No tiene permisos para crear documentos.')
            return redirect('oficios:list')
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        caso_id = request.GET.get('caso')
        tipos = [
            {
                'key': 'mpa',
                'label': 'Oficio MPA',
                'icon': 'fas fa-scale-balanced',
                'enabled': True,
                'url': self._tipo_url('mpa', caso_id),
            },
            {
                'key': 'judicial',
                'label': 'Oficio Judicial',
                'icon': 'fas fa-gavel',
                'enabled': True,
                'url': self._tipo_url('judicial', caso_id),
            },
            {
                'key': 'nacional',
                'label': 'Oficio Nacional',
                'icon': 'fas fa-landmark',
                'enabled': False,
                'url': '#',
            },
            {
                'key': 'nota',
                'label': 'Nota',
                'icon': 'fas fa-file-lines',
                'enabled': True,
                'url': self._tipo_url('nota', caso_id),
            },
        ]
        return render(request, self.template_name, {'tipos': tipos, 'caso_id': caso_id})

    def _tipo_url(self, tipo, caso_id=None):
        url = reverse('oficios:create_tipo', kwargs={'tipo': tipo})
        if caso_id:
            url = f'{url}?caso={caso_id}'
        return url


class OficioCreateView(LoginRequiredMixin, CreateView):
    model = Oficio
    form_class = OficioForm
    template_name = 'oficios/oficio_form.html'
    tipo_config = {
        'mpa': {
            'model': OficioMPA,
            'form': OficioMPAForm,
            'titulo': 'Nuevo Oficio MPA',
            'detalle': 'OFICIO MPA CREADO',
            'success': 'El oficio MPA se ha creado correctamente.',
        },
        'judicial': {
            'model': OficioJudicial,
            'form': OficioJudicialForm,
            'titulo': 'Nuevo Oficio Judicial',
            'detalle': 'OFICIO JUDICIAL CREADO',
            'success': 'El oficio judicial se ha creado correctamente.',
        },
        'nota': {
            'model': Nota,
            'form': NotaForm,
            'titulo': 'Nueva Nota',
            'detalle': 'NOTA CREADA',
            'success': 'La nota se ha creado correctamente.',
        },
    }
    
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not permisos(request.user)['gestion']:
            messages.error(request, 'No tiene permisos para crear oficios.')
            return redirect('oficios:list')
        if self.get_tipo_documento() not in self.tipo_config:
            return redirect(self.get_tipo_selector_url())
        return super().dispatch(request, *args, **kwargs)

    def get_tipo_documento(self):
        return self.kwargs.get('tipo')

    def get_tipo_selector_url(self):
        url = reverse('oficios:create')
        caso_id = self.request.GET.get('caso')
        if caso_id:
            url = f'{url}?caso={caso_id}'
        return url

    def get_model_config(self):
        return self.tipo_config[self.get_tipo_documento()]

    def get_form_class(self):
        return self.get_model_config()['form']
    
    def get_initial(self):
        initial = super().get_initial()
        caso_id = self.request.GET.get('caso')
        if caso_id:
            initial['caso'] = caso_id
        return initial
    
    def get_success_url(self):
        return reverse_lazy('oficios:detail', kwargs={'pk': self.object.pk})
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['titulo'] = self.get_model_config()['titulo']
        context['tipo_documento'] = self.get_tipo_documento()
        context['selector_url'] = self.get_tipo_selector_url()
        return context
    @transaction.atomic
    def form_valid(self, form):
        instituciones = list(form.cleaned_data.get("instituciones") or [])
        creados = []
        archivo = form.cleaned_data.get("archivo_pdf")
        plantilla = form.save(commit=False)
        if len(instituciones) > 1:
            plantilla.grupo_creacion = uuid.uuid4()
        # Each destination needs a fresh parent and child row, not a reused
        # multi-table inheritance instance with only its child PK cleared.
        datos = {
            field.attname: getattr(plantilla, field.attname)
            for field in plantilla._meta.concrete_fields
            if not field.primary_key and not field.auto_created
            and field.name not in ('codigo', 'creado', 'actualizado', 'archivo_pdf')
        }
        for institucion in instituciones or [None]:
            obj = type(plantilla)(**datos)
            obj.usuario = self.request.user
            obj.institucion = institucion
            obj._plazo_unidad = plantilla._plazo_unidad
            obj._fecha_vencimiento_manual = plantilla._fecha_vencimiento_manual
            if archivo:
                archivo.seek(0)
                obj.archivo_pdf = archivo
            obj.save()
            MovimientoOficio.objects.create(
                oficio=obj,
                usuario=self.request.user,
                estado_anterior=None,
                estado_nuevo='cargado',
                validado_coord=obj.validado_coord,
                validado_director=obj.validado_director,
                detalle=self.get_model_config()['detalle'] + (f' · Caso {obj.caso.codigo}' if obj.caso_id else ''),
                institucion=institucion,
            )
            creados.append(obj)

        if len(creados) == 1:
            self.object = creados[0]
            messages.success(self.request, self.get_model_config()['success'])
            return HttpResponseRedirect(reverse('oficios:detail', kwargs={'pk': self.object.pk}))
        else:
            # Redirigir al caso si existe, si no al listado
            caso = None
            try:
                caso = creados[0].caso if creados and getattr(creados[0], 'caso', None) else None
            except Exception:
                caso = None
            messages.success(self.request, f'Se crearon {len(creados)} oficios correctamente.')
            if caso:
                return HttpResponseRedirect(reverse('casos:detail', kwargs={'pk': caso.pk}))
            return HttpResponseRedirect(reverse('oficios:list'))
class OficioDetailView(SectorRequeridoMixin, DetailView):
    model = Oficio
    template_name = 'oficios/oficio_detail.html'
    context_object_name = 'oficio'
    
    def get_queryset(self):
        return super().get_queryset().select_related('institucion', 'juzgado', 'usuario')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Agregar la fecha actual para comparar con la fecha de vencimiento
        from django.utils import timezone
        from .models import Institucion
        
        context.update({
            'now': timezone.now(),
            'instituciones': Institucion.objects.all().order_by('nombre'),
            # Casos para asignar desde modal (últimos 50)
            'casos_opciones': Caso.objects.all().order_by('-creado')[:50],
        })
        context['acciones'] = acciones(self.request.user, self.object)
        context['correccion_en_curso'] = self.object.revision_pendiente or self.object.estado == 'en_revision'
        context['ultima_revision'] = self.object.movimientos.filter(estado_nuevo='en_revision').first()
        return context


class OficioAsignarCasoView(LoginRequiredMixin, View):
    desvincular = False

    @transaction.atomic
    def post(self, request, pk):
        oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=pk)
        if 'vincular' not in acciones(request.user, oficio):
            messages.error(request, 'No puede modificar el vínculo en este estado.')
            return redirect('oficios:detail', pk=pk)
        caso = None
        if not self.desvincular:
            valor = request.POST.get('caso_id', '')
            if not valor.isdecimal() or len(valor) > 18:
                messages.error(request, 'Seleccione un caso válido.')
                return redirect('oficios:detail', pk=pk)
            caso = get_object_or_404(Caso, pk=valor)
        anterior = oficio.caso
        if caso != anterior:
            oficio.caso = caso
            oficio.save(update_fields=['caso'])
            registrar_cambio(oficio, request.user, f'Caso: {anterior or "sin caso"} → {caso or "sin caso"}')
            messages.success(request, 'Vínculo actualizado.')
        return redirect('oficios:detail', pk=pk)


class OficioDesvincularCasoView(OficioAsignarCasoView):
    desvincular = True


class OficioUpdateView(LoginRequiredMixin, UpdateView):
    model = Oficio
    form_class = OficioUpdateForm
    template_name = 'oficios/oficio_form.html'

    def get_queryset(self):
        queryset = super().get_queryset()
        return queryset.select_for_update() if self.request.method == 'POST' else queryset

    @transaction.atomic
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            oficio = self.get_object()
            if 'editar' not in acciones(request.user, oficio):
                messages.error(request, 'No puede editar este oficio en su estado actual.')
                return redirect('oficios:detail', pk=oficio.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        return reverse_lazy('oficios:detail', kwargs={'pk': self.object.pk})
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['titulo'] = 'Editar Oficio'
        return context
    def form_valid(self, form):
        try:
            with transaction.atomic():
                anterior = Oficio.objects.get(pk=form.instance.pk)
                self.object = form.save()
                if form.changed_data:
                    cambios = [str(form.fields[k].label or k) for k in form.changed_data]
                    detalle = 'Edición: ' + ', '.join(cambios)
                    archivo = None
                    if anterior.institucion_id != self.object.institucion_id:
                        detalle += f'. Institución: {anterior.institucion} → {self.object.institucion}'
                    if anterior.archivo_pdf and anterior.archivo_pdf != self.object.archivo_pdf:
                        archivo = anterior.archivo_pdf.name
                        detalle = 'Adjunto anterior conservado. ' + detalle
                    registrar_cambio(self.object, self.request.user, detalle, archivo)
        except ValidationError as exc:
            form.add_error(None, '; '.join(exc.messages))
            return self.form_invalid(form)
        except IntegrityError:
            if not (form.instance.grupo_creacion and form.instance.institucion_id and
                    Oficio.objects.filter(grupo_creacion=form.instance.grupo_creacion,
                                          institucion_id=form.instance.institucion_id)
                    .exclude(pk=form.instance.pk).exists()):
                raise
            form.add_error('institucion', 'Otro oficio de la misma carga ya tiene esta institución. Seleccione otra.')
            return self.form_invalid(form)
        messages.success(self.request, 'El oficio se ha actualizado correctamente.')
        return HttpResponseRedirect(self.get_success_url())


class OficioEnviarView(LoginRequiredMixin, View):
    """
    Vista para manejar el movimiento de un oficio a un nuevo estado.
    """
    def enviar_asignacion_email(self, oficio, destinatario, asunto, cuerpo):
        try:
            if oficio.numero_interno:
                cuerpo = f'{cuerpo}\n\nNúmero interno: {oficio.numero_interno}'
            correo = EmailMessage(
                subject=asunto,
                body=cuerpo,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', None),
                to=[destinatario],
            )
            with oficio.archivo_pdf.open('rb') as adjunto:
                correo.attach(oficio.archivo_pdf.name.rsplit('/', 1)[-1], adjunto.read())
            if correo.send(fail_silently=False) != 1:
                raise RuntimeError('El servidor no aceptó el correo.')
        except Exception:
            messages.warning(self.request, 'El oficio quedó asignado, pero no se pudo enviar el correo a la institución.')
        else:
            messages.success(self.request, f'Copia del oficio enviada a {destinatario}.')

    @method_decorator(login_required)
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=kwargs['pk'])
        nuevo_estado = request.POST.get('nuevo_estado')
        institucion_id = request.POST.get('institucion')
        detalle = request.POST.get('detalle', '').strip()
        archivo_pdf = request.FILES.get('archivo_pdf')
        incompetencia = request.POST.get('incompetencia')
        enviar_email = request.POST.get('enviar_email') == 'on'
        asunto_email = (request.POST.get('asunto_email') or '').strip()
        cuerpo_email = request.POST.get('cuerpo_email', f'Se adjunta una copia del oficio {oficio.codigo}.').strip()

        marcado = str(incompetencia).lower() in ('1', 'true', 'on', 'yes', 'si')
        if marcado and nuevo_estado == 'asignado':
            nuevo_estado = 'incompetencia'
        accion = {'asignado': 'asignar', 'incompetencia': 'incompetencia', 'enviado': 'enviar'}.get(nuevo_estado)
        if accion not in acciones(request.user, oficio) or (marcado and accion != 'incompetencia'):
            messages.error(request, 'El sector o el estado actual no permiten este movimiento.')
            return redirect('oficios:detail', pk=oficio.pk)
        if accion == 'enviar' and oficio.institucion_id and institucion_id not in (
                None, '', str(oficio.institucion_id)):
            messages.error(request, 'No se puede cambiar la institución al enviar.')
            return redirect('oficios:detail', pk=oficio.pk)
        if archivo_pdf and (not archivo_pdf.name.lower().endswith('.pdf') or archivo_pdf.size > 10 * 1024 * 1024):
            messages.error(request, 'Adjunte un PDF de hasta 10 MB.')
            return redirect('oficios:detail', pk=oficio.pk)
        if (oficio.revision_pendiente or oficio.estado == 'en_revision') and not detalle:
            revision = oficio.movimientos.filter(estado_nuevo='en_revision').first()
            detalle = revision.detalle if revision else 'Corregir informe'

        try:
            if nuevo_estado == 'incompetencia':
                detalle = 'EL OFICIO SE MARCO COMO INCOMPETENCIA'
                try:
                    institucion = Institucion.objects.get(nombre__iexact='O.P.D.N.N.A. SEDE')
                except Institucion.DoesNotExist:
                    messages.error(request, 'No se encontro la institucion O.P.D.N.N.A. SEDE.')
                    return redirect('oficios:detail', pk=oficio.pk)
            else:
                # Obtener la institucion (si no viene, usar la del oficio)
                if institucion_id:
                    institucion = Institucion.objects.get(pk=institucion_id)
                else:
                    institucion = oficio.institucion

            if not institucion and nuevo_estado in ('asignado', 'enviado', 'incompetencia'):
                messages.error(request, 'Debe seleccionar una institucion.')
                return redirect('oficios:detail', pk=oficio.pk)

            if enviar_email:
                error = None
                destinatario = ((institucion.email or '').strip() if institucion else '')
                if not destinatario:
                    destinatario = (request.POST.get('email_institucion') or '').strip()
                if nuevo_estado not in ('asignado', 'incompetencia'):
                    error = 'El envío por correo está disponible al asignar el oficio.'
                elif not asunto_email or len(asunto_email) > 200 or '\n' in asunto_email or '\r' in asunto_email:
                    error = 'Ingrese un asunto de hasta 200 caracteres, en una sola línea.'
                elif not cuerpo_email or len(cuerpo_email) > 10000:
                    error = 'Ingrese el mensaje del correo (hasta 10000 caracteres).'
                elif not oficio.archivo_pdf:
                    error = 'Adjunte el archivo del oficio antes de solicitar su envío por correo.'
                else:
                    try:
                        validate_email(destinatario)
                    except ValidationError:
                        error = 'Complete un correo válido para la institución seleccionada.'
                if error:
                    messages.error(request, error)
                    return redirect('oficios:detail', pk=oficio.pk)
            
            detalle_final = detalle or {
                'asignado': 'Se asignó a institución',
                'incompetencia': 'El oficio se marcó como incompetencia',
                'enviado': 'Oficio enviado a agente',
            }[nuevo_estado]

            # Crear registro del movimiento (guardar PDF si se adjunta)
            MovimientoOficio.objects.create(
                oficio=oficio,
                usuario=request.user,
                estado_anterior=oficio.estado,
                estado_nuevo=nuevo_estado,
                validado_coord=oficio.validado_coord,
                validado_director=oficio.validado_director,
                institucion=institucion,
                detalle=detalle_final,
                archivo_pdf=archivo_pdf if archivo_pdf else None,
            )
            
            # Actualizar estado del oficio (y fecha de envío si corresponde)
            oficio.estado = nuevo_estado
            oficio.institucion = institucion
            update_fields = ['estado', 'institucion']
            if accion != 'enviar':
                oficio.incompetencia = accion == 'incompetencia'
                oficio.validado_coord = oficio.validado_director = False
                update_fields.extend(['incompetencia', 'validado_coord', 'validado_director'])
            if nuevo_estado == 'enviado' and not getattr(oficio, 'fecha_envio', None):
                oficio.fecha_envio = timezone.now()
                update_fields.append('fecha_envio')
            oficio.save(update_fields=update_fields)

            if nuevo_estado == 'enviado':
                messages.success(request, 'Se envió correctamente.')

            if enviar_email:
                transaction.on_commit(lambda: self.enviar_asignacion_email(
                    oficio, destinatario, asunto_email, cuerpo_email,
                ))
            if nuevo_estado in ('asignado', 'incompetencia'):
                messages.success(request, 'El oficio fue asignado correctamente.')

        except Institucion.DoesNotExist:
            messages.error(request, 'La institucion seleccionada no es valida.')
        except Exception:
            transaction.set_rollback(True)
            logger.exception('No se pudo registrar el movimiento del oficio %s', oficio.pk)
            messages.error(request, 'No se guardó el movimiento. Revise los datos e intente nuevamente.')
        
        return redirect('oficios:detail', pk=oficio.pk)


class OficioEnviarRevisionView(LoginRequiredMixin, View):
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=kwargs['pk'])
        if 'revisar' not in acciones(request.user, oficio):
            messages.error(request, 'No tiene permisos para enviar este oficio a revisión en su estado actual.')
            return redirect('oficios:detail', pk=oficio.pk)
        detalle = (request.POST.get('detalle') or '').strip()
        if not detalle:
            messages.error(request, 'Indique las correcciones solicitadas.')
            return redirect('oficios:detail', pk=oficio.pk)
        oficio.estado = 'en_revision'
        oficio.revision_pendiente = True
        oficio.validado_coord = False
        oficio.validado_director = False
        oficio.save(update_fields=['estado', 'revision_pendiente', 'validado_coord', 'validado_director'])
        MovimientoOficio.objects.create(
            oficio=oficio, usuario=request.user, institucion=oficio.institucion,
            estado_anterior='respondido', estado_nuevo='en_revision',
            detalle=detalle, validado_coord=False, validado_director=False,
        )
        messages.success(request, 'Oficio enviado a revisión. Coordinación OPD podrá reasignarlo.')
        return redirect('oficios:detail', pk=oficio.pk)


class OficioValidarCoordView(LoginRequiredMixin, View):
    accion = 'validar_coord'
    campo = 'validado_coord'
    nombre = 'coordinación'

    @transaction.atomic
    def post(self, request, pk):
        oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=pk)
        if self.accion not in acciones(request.user, oficio):
            messages.error(request, 'No puede validar este oficio en su estado actual.')
            return redirect('oficios:detail', pk=pk)
        actual = getattr(oficio, self.campo)
        operacion = 'revocar' if actual else 'validar'
        if request.POST.get('accion', 'validar') != operacion:
            messages.warning(request, 'La validación ya cambió. Revise el estado actualizado.')
            return redirect('oficios:detail', pk=pk)
        setattr(oficio, self.campo, not actual)
        if not oficio.validado_coord:
            oficio.validado_director = False
        oficio.save(update_fields=['validado_coord', 'validado_director'])
        resultado = 'revocada' if actual else 'aprobada'
        detalle = request.POST.get('detalle', '').strip()
        etiqueta = 'COORDINACION' if self.campo == 'validado_coord' else 'DIRECCION'
        marca = 'REVOCADA' if actual else 'OK'
        registrar_cambio(oficio, request.user, f'VALIDACION {etiqueta}: {marca} {detalle}'.strip())
        messages.success(request, f'Validación de {self.nombre} {resultado}.')
        return redirect('oficios:detail', pk=pk)


class OficioValidarDirectorView(OficioValidarCoordView):
    accion = 'validar_director'
    campo = 'validado_director'
    nombre = 'dirección'


class OficioDeleteView(LoginRequiredMixin, DeleteView):
    model = Oficio
    template_name = 'oficios/oficio_confirm_delete.html'
    success_url = reverse_lazy('oficios:list')
    http_method_names = ['get', 'post', 'head', 'options']

    @transaction.atomic
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=kwargs['pk'])
            if 'eliminar' not in acciones(request.user, oficio) or oficio.respuestas.exists():
                messages.error(request, 'Solo Informática puede eliminar una carga sin respuestas.')
                return redirect('oficios:detail', pk=oficio.pk)
        return super().dispatch(request, *args, **kwargs)


class RespuestaCreateView(LoginRequiredMixin, CreateView):
    model = Respuesta
    form_class = RespuestaForm
    template_name = 'oficios/respuesta_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['oficio'] = self.oficio
        kwargs['directa'] = self.directa
        return kwargs

    def dispatch(self, request, *args, **kwargs):
        self.directa = getattr(request, 'es_profesional', False)
        if self.directa:
            self.oficio = get_object_or_404(pendientes_profesional(request.user), pk=kwargs['pk'])
            self.template_name = 'oficios/respuesta_profesional.html'
        elif request.user.is_authenticated:
            self.oficio = get_object_or_404(Oficio, pk=kwargs['pk'])
            if 'responder' not in acciones(request.user, self.oficio):
                messages.error(request, 'No puede responder este oficio en su estado actual.')
                return redirect('oficios:detail', pk=self.oficio.pk)
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        # Preseleccionar instituciÃƒÂ³n del oficio si estÃƒÂ¡ disponible
        if self.oficio and self.oficio.institucion_id:
            initial['id_institucion'] = self.oficio.institucion_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['oficio'] = self.oficio
        if self.directa:
            context.update(hide_navbar=True, asignacion=ultima_asignacion(self.oficio))
        return context

    @transaction.atomic
    def form_valid(self, form):
        self.oficio = get_object_or_404(Oficio.objects.select_for_update(), pk=self.oficio.pk)
        if self.directa:
            asignacion = ultima_asignacion(self.oficio)
            if (self.oficio.estado != 'asignado' or
                    self.request.POST.get('institucion') != str(self.oficio.institucion_id) or
                    self.request.POST.get('asignacion') != str(asignacion.pk if asignacion else 0)):
                messages.error(self.request, 'La asignación cambió. Revise los pendientes antes de responder.')
                return redirect('oficios:bandeja')
        if 'responder' not in acciones(self.request.user, self.oficio):
            messages.error(self.request, 'El oficio cambió mientras completaba la respuesta.')
            return redirect('oficios:detail', pk=self.oficio.pk)
        obj = form.save(commit=False)
        obj.id_oficio = self.oficio
        obj.id_usuario = self.request.user
        if self.directa:
            obj.id_profesional = self.request.user
            obj.fecha_hora = timezone.now()
        obj.id_institucion = obj.id_institucion or self.oficio.institucion
        obj.save()
        nuevo_estado = ('derivado' if form.cleaned_data.get('derivar') else
                        'devuelto' if form.cleaned_data.get('devolver') else 'respondido')
        anterior = self.oficio.estado
        self.oficio.estado = nuevo_estado
        self.oficio.validado_coord = False
        self.oficio.validado_director = False
        if nuevo_estado == 'respondido':
            self.oficio.revision_pendiente = False
        if obj.id_institucion:
            self.oficio.institucion = obj.id_institucion
        self.oficio.save(update_fields=[
            'estado', 'institucion', 'validado_coord', 'validado_director', 'revision_pendiente',
        ])
        MovimientoOficio.objects.create(
            oficio=self.oficio, usuario=self.request.user,
            estado_anterior=anterior, estado_nuevo=nuevo_estado,
            validado_coord=False, validado_director=False,
            institucion=self.oficio.institucion,
            detalle=(obj.respuesta or 'Se respondio el oficio').strip()[:200],
        )
        if self.directa:
            if nuevo_estado == 'respondido':
                mensaje = f'Respuesta de {self.oficio.codigo} registrada y enviada a validación.'
            else:
                mensaje = f'Oficio {self.oficio.codigo} {nuevo_estado} a Coordinación OPD.'
            messages.success(self.request, mensaje)
            return redirect('oficios:bandeja')
        messages.success(self.request, 'Respuesta registrada. Estado: ' + self.oficio.get_estado_display())
        return HttpResponseRedirect(reverse('oficios:detail', kwargs={'pk': self.oficio.pk}))
