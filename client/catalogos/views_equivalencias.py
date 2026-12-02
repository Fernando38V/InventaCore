"""Equivalencias de la carga masiva (DEC-028): consultar y corregir.

Las equivalencias se crean en el paso "Equivalencias" de la carga masiva. Aquí
el Administrador las consulta, cambia el valor al que apuntan o las desactiva
(siempre con motivo; queda en la bitácora). No se borran.
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from catalogos.config import CATALOGOS
from client.api import ApiError, SesionVencida, llamar
from client.utils import contexto_paginacion, errores_api, es_admin, numero_de_pagina

CAMPOS = [('tipo_articulo', 'Tipo de artículo'), ('ubicacion', 'Ubicación'),
          ('resguardante', 'Resguardante'), ('estado_operativo', 'Estado operativo')]


def pestanas(activa_equivalencias=False):
    """Pestañas de Catálogos más la de Equivalencias."""
    lista = [{'titulo': c['titulo'], 'url': reverse('catalogos:lista', args=(c['slug'],)),
              'activa': False} for c in CATALOGOS.values()]
    lista.append({'titulo': 'Equivalencias', 'url': reverse('catalogos:equivalencias'),
                  'activa': activa_equivalencias})
    return lista


def _sin_permiso(request):
    messages.error(request, 'Solo el Administrador puede ver y corregir las equivalencias.')
    return redirect('catalogos:listado')


def lista(request):
    if not es_admin(request):
        return _sin_permiso(request)
    pagina = numero_de_pagina(request)
    actuales = {'campo': request.GET.get('campo', ''), 'activo': request.GET.get('activo', ''),
                'q': request.GET.get('q', '').strip()}
    if actuales['campo'] not in dict(CAMPOS):
        actuales['campo'] = ''
    if actuales['activo'] not in ('true', 'false'):
        actuales['activo'] = ''
    params = {k: v for k, v in actuales.items() if v}
    error, datos = '', {'count': 0, 'results': []}
    try:
        datos = llamar(request, 'GET', 'equivalencias/?' + urlencode(dict(params, page=pagina)))
    except SesionVencida:
        raise
    except ApiError as e:
        if e.status == 404 and pagina > 1:
            return redirect(reverse('catalogos:equivalencias') + ('?' + urlencode(params) if params else ''))
        error = errores_api(e)[1]
    contexto = {
        'filas': datos['results'], 'f': actuales, 'campos': CAMPOS,
        'hay_filtros': bool(params), 'pestanas': pestanas(True), 'error_api': error,
    }
    contexto.update(contexto_paginacion(request, datos['count'], pagina))
    return render(request, 'catalogos/equivalencias.html', contexto)


def editar(request, num):
    if not es_admin(request):
        return _sin_permiso(request)
    try:
        registro = llamar(request, 'GET', 'equivalencias/%d/' % num)
        opciones = llamar(request, 'GET', 'equivalencias/opciones/?campo=' + registro['campo'])
    except SesionVencida:
        raise
    except ApiError as e:
        messages.error(request, errores_api(e)[1])
        return redirect('catalogos:equivalencias')
    # El valor actual se ofrece aunque ya esté desactivado, para no cambiarlo sin querer.
    if registro['valor'] not in {o['valor'] for o in opciones}:
        opciones.insert(0, {'valor': registro['valor'],
                            'etiqueta': (registro['valor_etiqueta'] or registro['valor']) + ' (desactivado)'})
    valor, activo, motivo = registro['valor'], registro['activo'], ''
    errores = {}
    if request.method == 'POST':
        valor = request.POST.get('valor', '').strip()
        activo = request.POST.get('activo') == 'on'
        motivo = request.POST.get('motivo', '').strip()
        if not motivo:
            errores['motivo'] = 'Indica el motivo del cambio.'
        cambios = {}
        if valor != registro['valor']:
            cambios['valor'] = valor
        if activo != registro['activo']:
            cambios['activo'] = activo
        if not cambios and not errores:
            messages.info(request, 'No hubo cambios.')
            return redirect('catalogos:equivalencias')
        if not errores:
            try:
                llamar(request, 'PATCH', 'equivalencias/%d/' % num, dict(cambios, motivo=motivo))
            except SesionVencida:
                raise
            except ApiError as e:
                errores, general = errores_api(e, campos=('valor', 'activo', 'motivo'))
                if general:
                    errores['general'] = general
            else:
                messages.success(request, 'Se actualizó la equivalencia de "%s".' % registro['texto'])
                return redirect('catalogos:equivalencias')
    return render(request, 'catalogos/equivalencia_form.html', {
        'registro': registro, 'opciones': opciones, 'valor': valor, 'activo': activo,
        'motivo': motivo, 'errores': errores, 'pestanas': pestanas(True),
    })
