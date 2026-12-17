import unicodedata

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect


DESPACHO = 'despacho ninez'
OPD = 'coordinacion opd'
COORD = 'coordinador'
DIRECTOR = 'director ninez'
INFO = 'informatica'
GESTION = {DESPACHO, INFO, COORD, DIRECTOR}
SECTORES = GESTION | {OPD}


def sector(user):
    perfil = getattr(user, 'perfil', None)
    if not user.is_authenticated or not user.is_active or getattr(perfil, 'es_profesional', False):
        return None
    nombre = getattr(getattr(perfil, 'id_sector', None), 'nombre', '')
    texto = unicodedata.normalize('NFD', nombre.casefold())
    clave = ' '.join(''.join(c for c in texto if not unicodedata.combining(c)).split())
    return {'director de ninez': DIRECTOR, 'despacho de ninez': DESPACHO}.get(clave, clave)


def permisos(user):
    rol = sector(user)
    return {
        'lectura': rol in SECTORES,
        'gestion': rol in GESTION,
        'editar': rol in (DESPACHO, INFO),
        'eliminar': rol == INFO,
        'reportes': rol in (INFO, COORD, DIRECTOR),
    }


def contexto_permisos(request):
    return {'permisos': permisos(request.user)}


def instituciones_en_linea(user):
    from django.db.models import Q
    from .models import Institucion

    perfil = getattr(user, 'perfil', None)
    if not user.is_active or not getattr(perfil, 'es_profesional', False):
        return Institucion.objects.none()
    return Institucion.objects.filter(
        Q(perfiles=perfil) | Q(perfiles_asignados=perfil), tiene_internet=True
    ).distinct()


def pendientes_profesional(user):
    from .models import Oficio

    return Oficio.objects.filter(estado='asignado', institucion__in=instituciones_en_linea(user))


def acciones(user, oficio):
    """Acciones del circuito para la pantalla y para cada escritura bajo bloqueo."""
    rol = sector(user)
    estado = oficio.estado
    autorizadas = set()
    if getattr(getattr(user, 'perfil', None), 'es_profesional', False):
        if estado == 'asignado' and instituciones_en_linea(user).filter(pk=oficio.institucion_id).exists():
            autorizadas.add('responder')
        return autorizadas
    if rol not in SECTORES or estado == 'enviado':
        return autorizadas
    if oficio.revision_pendiente or estado == 'en_revision':
        if rol == OPD:
            if estado in ('en_revision', 'devuelto', 'derivado'):
                autorizadas.add('asignar')
            elif estado == 'asignado':
                autorizadas.add('responder')
        return autorizadas
    if permisos(user)['editar']:
        autorizadas.add('vincular')
        if estado == 'cargado':
            autorizadas.add('editar')
    if rol == INFO and estado == 'cargado':
        autorizadas.add('eliminar')
    if rol in (OPD, INFO):
        if estado in ('cargado', 'devuelto', 'derivado'):
            autorizadas.update(('asignar', 'incompetencia'))
        if estado in ('asignado', 'incompetencia'):
            autorizadas.add('responder')
    if estado == 'respondido':
        if rol == COORD:
            autorizadas.add('validar_coord')
            if not oficio.validado_coord:
                autorizadas.add('revisar')
        if rol == DIRECTOR and oficio.validado_coord:
            autorizadas.add('validar_director')
            if not oficio.validado_director:
                autorizadas.add('revisar')
        if oficio.validado_coord and oficio.validado_director:
            if rol in (DESPACHO, INFO) or (rol == OPD and oficio.incompetencia):
                autorizadas.add('enviar')
    return autorizadas


class SectorRequeridoMixin(LoginRequiredMixin):
    permiso = 'lectura'

    def dispatch(self, request, *args, **kwargs):
        if not permisos(request.user)[self.permiso]:
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)


class CoordinacionOPDWriteBlockMixin:
    redirect_url_name = None

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not permisos(request.user)["gestion"]:
            messages.error(request, 'No tiene permisos para gestionar referencias.')
            target = self.redirect_url_name or 'oficios:institucion_list'
            return redirect(target)
        return super().dispatch(request, *args, **kwargs)


class CoordinacionOPDContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['can_manage_referencias'] = permisos(self.request.user)['gestion']
        return context
