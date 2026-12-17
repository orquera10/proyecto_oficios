from pathlib import Path

from django.conf import settings
from django.db.models import Max
from django.db.models.functions import Coalesce
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.http import FileResponse, Http404
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.text import slugify

from .models import UsuarioPerfil
from oficios.models import Oficio
from oficios.permissions import sector, OPD, DESPACHO, DIRECTOR, COORD


@login_required
def perfil(request):
    user = request.user
    perfil = None
    try:
        perfil = user.perfil
    except Exception:
        perfil = None
    return render(request, 'core/perfil.html', {
        'user_obj': user,
        'perfil': perfil,
    })


@login_required
def home(request):
    rol = sector(request.user)
    is_coordinacion_opd = rol == OPD
    is_despacho_ninez = rol == DESPACHO
    is_director_ninez = rol == DIRECTOR
    is_coordinador = rol == COORD
    ultimos_cargados = []
    ultimos_asignados = []
    ultimos_devueltos = []
    ultimos_derivados = []
    ultimos_incompetencia = []
    ultimos_enviados = []
    ultimos_respondidos_un_check = []
    ultimos_respondidos_sin_check = []
    ultimos_respondidos_para_director = []
    if is_coordinacion_opd:
        ultimos_cargados = list(
            Oficio.objects.filter(estado='cargado')
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
        ultimos_asignados = list(
            Oficio.objects.filter(estado='asignado')
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
        retornos = (
            Oficio.objects.select_related('institucion', 'caso')
            .annotate(fecha_retorno=Coalesce(Max('respuestas__creacion'), 'creado'))
            .order_by('-fecha_retorno', '-pk')
        )
        ultimos_devueltos = list(retornos.filter(estado='devuelto')[:8])
        ultimos_derivados = list(retornos.filter(estado='derivado')[:8])
        ultimos_incompetencia = list(
            Oficio.objects.filter(estado='incompetencia')
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
    elif is_despacho_ninez:
        ultimos_asignados = list(
            Oficio.objects.filter(
                estado='respondido',
                validado_coord=True,
                validado_director=True,
            )
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
        ultimos_enviados = list(
            Oficio.objects.filter(estado='enviado')
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
    elif is_director_ninez:
        ultimos_respondidos_un_check = list(
            Oficio.objects.filter(
                estado='respondido',
                validado_coord=True,
                validado_director=False,
            )
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
        ultimos_enviados = list(
            Oficio.objects.filter(estado='enviado')
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
    elif is_coordinador:
        ultimos_respondidos_sin_check = list(
            Oficio.objects.filter(
                estado='respondido',
                validado_coord=False,
                validado_director=False,
            )
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )
        ultimos_respondidos_para_director = list(
            Oficio.objects.filter(
                estado='respondido',
                validado_coord=True,
                validado_director=False,
            )
            .select_related('institucion', 'juzgado', 'caso')
            .order_by('-creado')[:8]
        )

    return render(request, 'core/home.html', {
        'is_coordinacion_opd': is_coordinacion_opd,
        'is_despacho_ninez': is_despacho_ninez,
        'is_director_ninez': is_director_ninez,
        'is_coordinador': is_coordinador,
        'ultimos_cargados': ultimos_cargados,
        'ultimos_asignados': ultimos_asignados,
        'ultimos_devueltos': ultimos_devueltos,
        'ultimos_derivados': ultimos_derivados,
        'ultimos_incompetencia': ultimos_incompetencia,
        'ultimos_enviados': ultimos_enviados,
        'ultimos_respondidos_un_check': ultimos_respondidos_un_check,
        'ultimos_respondidos_sin_check': ultimos_respondidos_sin_check,
        'ultimos_respondidos_para_director': ultimos_respondidos_para_director,
    })


def _render_manual_md(text):
    lines = (text or '').splitlines()
    html_parts = []
    toc = []
    in_list = False
    used_ids = {}

    def _unique_id(base):
        base = base or 'seccion'
        count = used_ids.get(base, 0) + 1
        used_ids[base] = count
        return base if count == 1 else f"{base}-{count}"

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if in_list:
                html_parts.append('</ul>')
                in_list = False
            continue

        if stripped.startswith('### '):
            if in_list:
                html_parts.append('</ul>')
                in_list = False
            title = stripped[4:]
            anchor = _unique_id(slugify(title))
            html_parts.append(f'<h3 id="{anchor}">{escape(title)}</h3>')
            toc.append({'level': 3, 'title': title, 'anchor': anchor})
            continue
        if stripped.startswith('## '):
            if in_list:
                html_parts.append('</ul>')
                in_list = False
            title = stripped[3:]
            anchor = _unique_id(slugify(title))
            html_parts.append(f'<h2 id="{anchor}">{escape(title)}</h2>')
            toc.append({'level': 2, 'title': title, 'anchor': anchor})
            continue
        if stripped.startswith('# '):
            if in_list:
                html_parts.append('</ul>')
                in_list = False
            title = stripped[2:]
            anchor = _unique_id(slugify(title))
            html_parts.append(f'<h1 id="{anchor}">{escape(title)}</h1>')
            continue

        if stripped.startswith('- '):
            if not in_list:
                html_parts.append('<ul>')
                in_list = True
            html_parts.append(f'<li>{escape(stripped[2:])}</li>')
            continue

        if in_list:
            html_parts.append('</ul>')
            in_list = False
        html_parts.append(f'<p>{escape(stripped)}</p>')

    if in_list:
        html_parts.append('</ul>')

    return mark_safe('\n'.join(html_parts)), toc


GUIAS = {
    DESPACHO: 'despacho',
    OPD: 'opd',
    COORD: 'coordinadora',
    DIRECTOR: 'directora',
}


@login_required
def manual_usuario(request):
    profesional = getattr(request, 'es_profesional', False)
    propia = 'profesionales' if profesional else GUIAS.get(sector(request.user), 'manual')
    disponibles = {'profesionales'} if profesional else {'manual', 'profesionales', *GUIAS.values()}
    guia = request.GET.get('guia', propia)
    if guia not in disponibles:
        raise Http404
    directorio = Path(settings.BASE_DIR) / 'docs' / 'usuario'
    if request.GET.get('pdf') == '1':
        nombre = 'manuales-oficios' if guia == 'manual' else guia
        archivo = directorio / f'{nombre}.pdf'
        return FileResponse(archivo.open('rb'), as_attachment=True, filename=archivo.name)
    texto = (directorio / f'{guia}.md').read_text(encoding='utf-8')
    manual_html, manual_toc = _render_manual_md(texto)
    return render(request, 'core/manual_usuario.html', {
        'manual_html': manual_html,
        'manual_toc': manual_toc,
        'guia': guia,
        'hide_navbar': profesional,
    })
