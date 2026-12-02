"""Carga masiva de artículos desde Excel (RF-24, RF-25, DEC-017). Solo Administrador.

Pasos: descargar la plantilla, subir el archivo lleno (la API lo valida y
devuelve la vista previa sin guardar nada) y confirmar (la API vuelve a
validar y guarda solo las filas válidas).

La API pide el mismo archivo otra vez al confirmar, junto con la huella
(`hash`) de la vista previa. Para no obligar a subirlo dos veces, el cliente
guarda una copia temporal en disco y en la sesión solo la ruta, el nombre y
la huella. La copia se borra al confirmar o al subir otro archivo.
"""
import os
import tempfile
import time
import uuid

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from client.api import ApiError, SesionVencida, descargar, enviar_archivo, llamar
from client.utils import errores_api, es_admin

SESION = 'carga_masiva'
MAX_BYTES = 5 * 1024 * 1024          # mismo límite que la API (carga_masiva.MAX_BYTES)
CADUCIDAD = 24 * 60 * 60              # copias temporales olvidadas se borran al día
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

# Nombre de cada columna para los mensajes. La vista previa trae `columnas`
# de la API; la respuesta de confirmar no, y se usan estos.
ETIQUETAS = {
    'identificador': 'Marbete o folio', 'categoria': 'Categoría',
    'tipo_articulo': 'Tipo de artículo', 'marca': 'Marca', 'modelo': 'Modelo',
    'num_serie': 'Número de serie', 'color': 'Color', 'descripcion': 'Descripción',
    'ubicacion': 'Ubicación', 'resguardante': 'Resguardante',
    'estado_operativo': 'Estado operativo', 'fecha_adquisicion': 'Fecha de adquisición',
    'costo_adquisicion': 'Costo de adquisición', 'donado': '¿Donado?',
}

# Columnas que se muestran en la tabla y las claves de la API que cubren:
# una celda se marca en rojo si alguna de sus claves trae error.
COLUMNAS_TABLA = [
    ('identificador', ('identificador',)),
    ('articulo', ('categoria', 'tipo_articulo', 'marca', 'modelo')),
    ('num_serie', ('num_serie',)),
    ('ubicacion', ('ubicacion', 'estado_operativo')),
    ('resguardante', ('resguardante',)),
    ('adquisicion', ('fecha_adquisicion', 'costo_adquisicion', 'donado')),
]


# --- copia temporal del archivo ------------------------------------------

def _carpeta():
    carpeta = getattr(settings, 'CARGA_MASIVA_DIR', None) or os.path.join(
        tempfile.gettempdir(), 'inventacore_carga')
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def _limpiar_viejos(carpeta):
    limite = time.time() - CADUCIDAD
    for nombre in os.listdir(carpeta):
        ruta = os.path.join(carpeta, nombre)
        try:
            if os.path.getmtime(ruta) < limite:
                os.remove(ruta)
        except OSError:
            pass


def _olvidar(request):
    datos = request.session.pop(SESION, None)
    if datos:
        try:
            os.remove(datos['ruta'])
        except OSError:
            pass


def _guardar(request, nombre, contenido, huella, sin_folio=()):
    _olvidar(request)
    carpeta = _carpeta()
    _limpiar_viejos(carpeta)
    ruta = os.path.join(carpeta, uuid.uuid4().hex + '.xlsx')
    with open(ruta, 'wb') as f:
        f.write(contenido)
    # `sin_folio`: filas válidas de Comodatos o Enseres que no traen folio; el
    # sistema les asignará uno (DEC-017). Se guardan para exigir la casilla al
    # confirmar y para listar los folios en el resultado.
    request.session[SESION] = {'ruta': ruta, 'nombre': nombre, 'hash': huella,
                               'sin_folio': [list(c) for c in sin_folio]}


def _recuperar(request):
    """(nombre, contenido, hash, sin_folio) del archivo revisado, o None."""
    datos = request.session.get(SESION)
    if not datos:
        return None
    try:
        with open(datos['ruta'], 'rb') as f:
            return (datos['nombre'], f.read(), datos['hash'],
                    [tuple(c) for c in datos.get('sin_folio', [])])
    except OSError:
        request.session.pop(SESION, None)
        return None


# --- auxiliares ----------------------------------------------------------

def _mensaje(error):
    """Los errores del archivo llegan como {'archivo': mensaje}."""
    datos = error.datos if isinstance(error.datos, dict) else {}
    if datos.get('archivo'):
        valor = datos['archivo']
        return ' '.join(valor) if isinstance(valor, list) else str(valor)
    return errores_api(error)[1]


def _sin_permiso(request):
    messages.error(request, 'Solo el Administrador puede hacer la carga masiva.')
    return redirect('equipos:listado')


def _filas(filas, columnas):
    """Prepara las filas de la API para la tabla."""
    columnas = dict(ETIQUETAS, **(columnas or {}))
    resultado = []
    for f in filas:
        d = f.get('datos') or {}
        errores = f.get('errores') or {}
        avisos = f.get('avisos') or {}      # no bloquean la fila (PEND-021)
        marcadas = {col for col, claves in COLUMNAS_TABLA if any(c in errores for c in claves)}
        resultado.append({
            'hoja': f['hoja'], 'fila': f['fila'], 'valida': f['estado'] == 'valida',
            'origen': d.get('origen'),
            'identificador': d.get('identificador'),
            'categoria': d.get('categoria'), 'tipo': d.get('tipo_articulo'),
            'marca_modelo': ' '.join(p for p in (d.get('marca'), d.get('modelo')) if p),
            'num_serie': d.get('num_serie'),
            'ubicacion': d.get('ubicacion'), 'estado_operativo': d.get('estado_operativo'),
            'resguardante': d.get('resguardante'),
            'fecha': d.get('fecha_adquisicion'), 'costo': d.get('costo_adquisicion'),
            'donado': (d.get('donado') or '').strip().lower() in ('sí', 'si', 's', 'x'),
            'errores': [(columnas.get(c, c.replace('_', ' ').capitalize()), m)
                        for c, m in errores.items()],
            'avisos': [(columnas.get(c, c.replace('_', ' ').capitalize()), m)
                       for c, m in avisos.items()],
            'marcadas': marcadas,
        })
    return resultado


def _sin_folio(filas):
    """(hoja, fila) de las filas válidas de Comodatos o Enseres sin folio."""
    return [(f['hoja'], f['fila']) for f in filas
            if f['estado'] == 'valida' and f['hoja'] in ('Comodatos', 'Enseres')
            and not (f.get('datos') or {}).get('identificador')]


NUEVO = '__nuevo__'


def _pendientes(previa, elegidas=None):
    """Textos sin reconocer agrupados por campo, con las opciones de cada uno
    (DEC-028). `elegidas`: lo que el usuario ya había elegido (si hubo error)."""
    opciones = previa.get('opciones_equivalencias') or {}
    elegidas = elegidas or {}
    grupos = []
    for i, p in enumerate(previa.get('pendientes') or []):
        sugeridas = {s['valor'] for s in p.get('sugerencias') or []}
        anterior = elegidas.get(p['campo'], {}).get(p['texto'], {})
        item = dict(p, i=i,
                    elegida=anterior.get('valor', p.get('elegida') or ''),
                    nuevo_nombre=anterior.get('nombre', p['texto'].strip().capitalize()),
                    nuevo_categoria=anterior.get('categoria', ''),
                    opciones=[o for o in opciones.get(p['campo'], []) if o['valor'] not in sugeridas])
        if grupos and grupos[-1]['campo'] == p['campo']:
            grupos[-1]['items'].append(item)
            grupos[-1]['filas'] += p['filas']
        else:
            grupos.append({'campo': p['campo'], 'nombre': p['campo_nombre'], 'items': [item],
                           'filas': p['filas']})
    return grupos


def _mostrar(request, nombre, contenido, previa, ver_previa=False, elegidas=None):
    """Guarda la copia del archivo y muestra el paso Equivalencias (si hay textos
    sin reconocer y no se pidió ver la vista previa) o la vista previa."""
    crudas = previa.get('filas') or []
    sin_folio = _sin_folio(crudas)
    _guardar(request, nombre, contenido, previa['hash'], sin_folio)
    pendientes = previa.get('pendientes') or []
    if pendientes and not ver_previa:
        grupos = _pendientes(previa, elegidas)
        return render(request, 'equipos/carga_masiva.html', {
            'paso': 'equivalencias', 'previa': previa, 'grupos': grupos,
            'total_pendientes': len(pendientes),
            'filas_pendientes': sum(1 for f in crudas if any(
                'Indique su equivalencia' in str(m) for m in (f.get('errores') or {}).values())),
            'categorias': (previa.get('opciones_equivalencias') or {}).get('categorias', []),
            'NUEVO': NUEVO,
        })
    filas = _filas(crudas, previa.get('columnas') or {})
    return render(request, 'equipos/carga_masiva.html', {
        'paso': 'previa', 'previa': previa, 'filas': filas,
        'folios_nuevos': len(sin_folio),
        'con_avisos': sum(1 for f in filas if f['avisos']),
        'puede_confirmar': previa['validas'] > 0 and not previa.get('ya_cargado'),
        'total_pendientes': len(pendientes),
    })


def _revalidar(request):
    """(nombre, contenido, vista previa) del archivo guardado, o None si ya no está."""
    guardado = _recuperar(request)
    if guardado is None:
        return None
    nombre, contenido, _, _ = guardado
    previa = enviar_archivo(request, 'carga-masiva/validar/', nombre, contenido)
    previa['archivo'] = previa.get('archivo') or nombre
    return nombre, contenido, previa


# --- vistas --------------------------------------------------------------

def carga_masiva(request):
    """GET: paso 1 (plantilla y subir). POST: valida el archivo y muestra la vista previa."""
    if not es_admin(request):
        return _sin_permiso(request)

    error = ''
    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if archivo is None:
            error = 'Elige el archivo de Excel con la plantilla llena.'
        elif not archivo.name.lower().endswith('.xlsx'):
            error = 'El archivo debe ser de Excel (.xlsx). Usa la plantilla del sistema.'
        elif archivo.size > MAX_BYTES:
            error = 'El archivo pesa más de 5 MB. Divídelo en archivos más pequeños.'
        else:
            contenido = archivo.read()
            try:
                previa = enviar_archivo(request, 'carga-masiva/validar/', archivo.name, contenido)
            except SesionVencida:
                raise
            except ApiError as e:
                error = _mensaje(e)
            else:
                return _mostrar(request, archivo.name, contenido, previa)

    return render(request, 'equipos/carga_masiva.html', {'paso': 'subir', 'error': error})


def plantilla_carga(request):
    """Descarga la plantilla que arma la API con los catálogos vigentes."""
    if not es_admin(request):
        return _sin_permiso(request)
    try:
        contenido = descargar(request, 'carga-masiva/plantilla/')
    except SesionVencida:
        raise
    except ApiError as e:
        messages.error(request, 'No se pudo descargar la plantilla: ' + _mensaje(e))
        return redirect('equipos:carga_masiva')
    respuesta = HttpResponse(contenido, content_type=XLSX)
    respuesta['Content-Disposition'] = 'attachment; filename="plantilla_carga_masiva.xlsx"'
    return respuesta


@require_POST
def confirmar_carga(request):
    """Manda el archivo revisado y su huella; la API guarda solo las filas válidas."""
    if not es_admin(request):
        return _sin_permiso(request)
    guardado = _recuperar(request)
    if guardado is None:
        messages.warning(request, 'La vista previa ya no está disponible. Sube el archivo de nuevo.')
        return redirect('equipos:carga_masiva')
    nombre, contenido, huella, sin_folio = guardado
    if sin_folio and request.POST.get('acepto_folios') != 'on':
        # Se vuelve a pedir la vista previa: el archivo sigue guardado.
        messages.error(request, 'Marca la casilla que confirma la asignación de %d folio%s nuevo%s '
                       'antes de cargar. Sube el archivo de nuevo para verlo.' % (len(sin_folio), '' if len(sin_folio) == 1 else 's',
                                             '' if len(sin_folio) == 1 else 's'))
        return redirect('equipos:carga_masiva')
    try:
        resultado = enviar_archivo(request, 'carga-masiva/confirmar/', nombre, contenido,
                                   {'hash': huella})
    except SesionVencida:
        raise
    except ApiError as e:
        _olvidar(request)
        if e.status == 0:
            messages.error(request, _mensaje(e) + ' Revisa en el listado si los artículos se '
                           'cargaron antes de intentarlo otra vez.')
        else:
            messages.error(request, _mensaje(e))
        return redirect('equipos:carga_masiva')
    _olvidar(request)
    rechazadas = _filas(resultado.get('filas_rechazadas') or [], {})
    asignados = set(sin_folio)
    articulos = [dict(a, folio_nuevo=(a['hoja'], a['fila']) in asignados)
                 for a in resultado.get('articulos') or []]
    return render(request, 'equipos/carga_masiva.html', {
        'paso': 'resultado', 'resultado': resultado, 'rechazadas': rechazadas,
        'articulos': articulos, 'folios_asignados': [a for a in articulos if a['folio_nuevo']],
    })


def revisar_carga(request):
    """Vuelve a revisar el archivo guardado. ?ver=previa salta el paso Equivalencias."""
    if not es_admin(request):
        return _sin_permiso(request)
    try:
        revisado = _revalidar(request)
    except SesionVencida:
        raise
    except ApiError as e:
        messages.error(request, _mensaje(e))
        return redirect('equipos:carga_masiva')
    if revisado is None:
        messages.warning(request, 'La vista previa ya no está disponible. Sube el archivo de nuevo.')
        return redirect('equipos:carga_masiva')
    return _mostrar(request, *revisado, ver_previa=request.GET.get('ver') == 'previa')


@require_POST
def equivalencias_carga(request):
    """Guarda las equivalencias elegidas en el paso Equivalencias (DEC-028) y
    vuelve a revisar el archivo con ellas."""
    if not es_admin(request):
        return _sin_permiso(request)
    entradas, elegidas, faltan = [], {}, []
    for i in range(int(request.POST.get('total') or 0)):
        campo = request.POST.get('campo_%d' % i, '')
        texto = request.POST.get('texto_%d' % i, '')
        valor = request.POST.get('valor_%d' % i, '').strip()
        nombre = request.POST.get('nombre_%d' % i, '').strip()
        categoria = request.POST.get('categoria_%d' % i, '').strip()
        elegidas.setdefault(campo, {})[texto] = {'valor': valor, 'nombre': nombre,
                                                 'categoria': categoria}
        if not valor or not campo or not texto:
            continue                       # "Decidir después"
        if valor == NUEVO:
            if not nombre or (campo == 'tipo_articulo' and not categoria):
                faltan.append(texto)
                continue
            nuevo = {'nombre': nombre}
            if campo == 'tipo_articulo':
                nuevo['categoria'] = categoria
            entradas.append({'campo': campo, 'texto': texto, 'nuevo': nuevo})
        else:
            entradas.append({'campo': campo, 'texto': texto, 'valor': valor})
    error = None
    if faltan:
        error = ('Para crear uno nuevo escribe su nombre (y, en tipos de artículo, elige la '
                 'categoría): ' + ', '.join('"%s"' % t for t in faltan) + '.')
    elif entradas:
        try:
            respuesta = llamar(request, 'POST', 'carga-masiva/equivalencias/',
                               {'equivalencias': entradas})
        except SesionVencida:
            raise
        except ApiError as e:
            error = errores_api(e)[1] or 'No se pudieron guardar las equivalencias.'
        else:
            guardadas = respuesta.get('guardadas') or []
            creadas = sum(1 for g in guardadas if g.get('creado'))
            texto = 'Se guardaron %d equivalencia%s.' % (len(guardadas), '' if len(guardadas) == 1 else 's')
            if creadas:
                texto += (' Se creó 1 registro nuevo en los catálogos.' if creadas == 1 else
                          ' Se crearon %d registros nuevos en los catálogos.' % creadas)
            messages.success(request, texto + ' El sistema las recordará en las siguientes cargas.')
    try:
        revisado = _revalidar(request)
    except SesionVencida:
        raise
    except ApiError as e:
        messages.error(request, _mensaje(e))
        return redirect('equipos:carga_masiva')
    if revisado is None:
        messages.warning(request, 'La vista previa ya no está disponible. Sube el archivo de nuevo.')
        return redirect('equipos:carga_masiva')
    if error:
        messages.error(request, error)
        return _mostrar(request, *revisado, elegidas=elegidas)
    # Lo que quedó en "Decidir después" se ve como error en la vista previa.
    return _mostrar(request, *revisado, ver_previa=True)
