from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.cache import add_never_cache_headers
from django.utils.deprecation import MiddlewareMixin


class AccesoProfesionalMiddleware(MiddlewareMixin):
    """Los profesionales solo utilizan su bandeja, la respuesta y los adjuntos autorizados."""

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not getattr(getattr(request.user, 'perfil', None), 'es_profesional', False):
            return
        request.es_profesional = True
        match = request.resolver_match
        if match.view_name in {'core:manual_usuario', 'health', 'login', 'logout', 'core:login', 'core:logout'}:
            return
        if match.view_name == 'core:home':
            return redirect('oficios:bandeja')
        if match.namespace in {'core:oficios', 'oficios'}:
            if match.url_name in {'bandeja', 'responder', 'adjunto'}:
                return
            if match.url_name == 'list':
                return redirect('oficios:bandeja')
            if match.url_name == 'detail':
                return redirect('oficios:responder', pk=view_kwargs['pk'])
        raise PermissionDenied

    def process_response(self, request, response):
        if getattr(request, 'es_profesional', False):
            add_never_cache_headers(response)
        return response
