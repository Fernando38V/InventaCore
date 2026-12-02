"""Carga masiva de artículos desde una plantilla de Excel (RF-24, RF-25, DEC-017).

El libro trae una hoja por origen, como la Contadora ya trabaja: Activos,
Comodatos y Enseres. El origen sale del nombre de la hoja (no hay columna
"Origen"). Categoría y tipo de artículo van en columnas separadas; el
desplegable del tipo depende de la categoría elegida.

Flujo:
  1. `generar_plantilla()` arma el .xlsx con listas desplegables tomadas de los
     catálogos del sistema.
  2. `validar_archivo()` lee el archivo que subió el Administrador y valida cada
     fila con el MISMO serializador del alta manual (no hay dos reglas
     distintas), además de buscar duplicados dentro del archivo y contra la
     base. No guarda nada: devuelve la vista previa.
  3. `cargar_archivo()` vuelve a validar y guarda solo las filas válidas, todas
     en una transacción. Cada artículo genera su ALTA con motivo "Carga masiva",
     sin resguardo pendiente (DEC-007, DEC-017). El estado de registro lo calcula
     el sistema (DEC-008): la plantilla solo trae "¿Donado?".

Diseño técnico de PEND-013 (propuesta): resguardante por número de empleado;
coincidencia sin distinguir mayúsculas, acentos ni espacios extra; una
transacción por archivo con las filas válidas; duplicados dentro del archivo y
contra la base; bitácora del lote.
"""
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from rest_framework.exceptions import ValidationError

from articulos.models import Articulo
from articulos.serializers import ArticuloCrearSerializer
from articulos.servicios import alta_articulo
from auditoria.models import Bitacora
from catalogos import equivalencias as eqv
from catalogos.folios import MAXIMO_POR_MES
from catalogos.models import (Categoria, ContadorFolio, Equivalencia, EstadoOperativo, Origen,
                              TipoArticulo, Ubicacion)
from personal.models import Personal

MAX_FILAS = 2000
MAX_BYTES = 5 * 1024 * 1024
SEPARADOR = ' · '

# Colores sugeridos para la columna Color: lista con aviso (errorStyle='warning'),
# así que se puede escribir otro color. Mismo archivo que usa el catálogo inicial.
CSV_COLORES = Path(__file__).resolve().parent.parent / 'catalogos' / 'datos' / 'colores_sugeridos.csv'


# Fecha de adquisición: la plantilla solo deja escribir fechas desde esta (propuesta, se puede
# cambiar aquí) hasta hoy. Un "20" escrito a mano es la fecha 20/01/1900 para Excel.
FECHA_MINIMA = date(1980, 1, 1)


def colores_sugeridos():
    if not CSV_COLORES.exists():
        return []
    with open(CSV_COLORES, encoding='utf-8-sig', newline='') as archivo:
        return [fila['color'].strip() for fila in csv.DictReader(archivo) if fila['color'].strip()]


def clave_natural(texto):
    """Orden natural sin acentos ni mayúsculas: Salón 2 antes que Salón 10."""
    plano = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().casefold()
    return [(0, int(parte), '') if parte.isdigit() else (1, 0, parte)
            for parte in re.split(r'(\d+)', plano) if parte]

# Una hoja por origen. El primer dato de cada hoja es el identificador del bien:
# marbete en Activos; folio (el que ya tiene, o vacío para que lo asigne el
# sistema) en Comodatos y Enseres.
HOJAS = [
    ('Activos', 'ACT', 'Marbete'),
    ('Comodatos', 'COM', 'Folio'),
    ('Enseres', 'ENS', 'Folio'),
]

# (clave, encabezado, ancho, obligatoria). El encabezado de `identificador`
# depende de la hoja (Marbete o Folio).
COLUMNAS = [
    ('identificador', 'Marbete o folio', 22, False),
    ('categoria', 'Categoría', 28, False),
    ('tipo_articulo', 'Tipo de artículo', 30, True),
    ('marca', 'Marca', 16, False),
    ('modelo', 'Modelo', 18, False),
    ('num_serie', 'Número de serie', 20, False),
    ('color', 'Color', 14, False),
    ('descripcion', 'Descripción', 42, False),
    ('ubicacion', 'Ubicación', 34, True),
    ('resguardante', 'Resguardante', 38, True),
    ('estado_operativo', 'Estado operativo', 18, False),
    ('fecha_adquisicion', 'Fecha de adquisición', 20, False),
    ('costo_adquisicion', 'Costo de adquisición', 20, False),
    ('donado', '¿Donado?', 12, False),
]
ENCABEZADOS = {clave: encabezado for clave, encabezado, _, _ in COLUMNAS}
ALIAS_IDENTIFICADOR = {'marbete', 'folio', 'marbete o folio', 'folio interno', 'folio (si ya tiene)'}
CAMPO_DEL_SERIALIZADOR = {'marbete_oficial': 'identificador'}


def encabezado_de(clave, hoja_nombre):
    if clave == 'identificador':
        return {h: e for h, _, e in HOJAS}[hoja_nombre]
    return ENCABEZADOS[clave]


class ArchivoInvalido(Exception):
    """El archivo no se puede leer como plantilla."""


# ------------------------------------------------------------------ utilidades

def _n(valor):
    """Para comparar: sin acentos, sin mayúsculas y con espacios simples."""
    if valor is None:
        return ''
    texto = unicodedata.normalize('NFKD', str(valor))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip().casefold()


def _hoja_conocida(nombre):
    """Nombre canónico de la hoja (Activos, Comodatos, Enseres) o None. Acepta
    singular, mayúsculas y acentos distintos."""
    n = _n(nombre)
    for hoja, _, _ in HOJAS:
        if n in (_n(hoja), _n(hoja)[:-1], _n(hoja)[:-2]):
            return hoja
    return None


# Marcadores que la Contadora usa para "no tiene": se toman como vacío (DEC-011, PEND-021).
MARCADORES_VACIOS = {'s/s', 's/m', 's/n', 'n/a', 'na', '-', '--', '---', '—', '–',
                     # También como vienen en el inventario de la Contadora (DEC-028).
                     'ss', 'sm', 'sn', 's/mod', 'sin serie', 'sin marca', 'sin modelo', '*'}


def _texto(valor):
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, (datetime, date)):
        return valor.strftime('%d/%m/%Y')
    valor = re.sub(r'\s+', ' ', str(valor)).strip()
    return valor or None


def _fecha(valor):
    if valor is None or valor == '':
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor).strip()
    for formato in ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%y'):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError


def _costo(valor):
    if valor is None or valor == '':
        return None
    if isinstance(valor, (int, float)):
        return Decimal(str(valor))
    texto = re.sub(r'[\s$,]', '', str(valor))
    try:
        return Decimal(texto)
    except InvalidOperation:
        raise ValueError


def _si_no(valor):
    n = _n(valor)
    if n in ('', 'no', 'n', 'false', '0'):
        return False
    if n in ('si', 's', 'true', '1', 'x'):
        return True
    raise ValueError


# ------------------------------------------------------------------- plantilla


def _etiqueta_ubicacion(u):
    return SEPARADOR.join((u.codigo, u.nombre))


def _etiqueta_personal(p):
    return SEPARADOR.join((p.numero_empleado, p.nombre_completo))


INSTRUCCIONES = [
    'PLANTILLA DE CARGA MASIVA DE ARTÍCULOS — InventaCore',
    '',
    'Antes de cargar deben existir en el sistema las categorías, los tipos de artículo, las '
    'ubicaciones y el personal: las listas desplegables salen de esos catálogos.',
    '',
    '1. ELIJA LA HOJA. El libro trae una hoja por origen: "Activos", "Comodatos" y "Enseres". '
    'Capture cada bien en la hoja que le corresponde, una fila por artículo. Las hojas que no use '
    'pueden quedar vacías. No cambie los encabezados ni los nombres de las hojas.',
    '2. CAPTURE LOS DATOS OBLIGATORIOS (encabezado en rojo): Tipo de artículo, Ubicación y '
    'Resguardante; en Activos, también el Marbete. En Comodatos y Enseres la primera columna es el '
    'Folio que el bien ya tiene (se respeta aunque tenga otro formato); si no tiene, déjela vacía y el '
    'sistema le asigna uno nuevo. Si no escribe la categoría, o no es una del sistema, se toma la del '
    'tipo. Sin color se guarda "Sin especificar" y sin descripción se guarda el texto del tipo de '
    'artículo; los puede corregir después en la ficha.',
    '3. USE LAS LISTAS. Elija primero la categoría y luego el tipo: la lista del Tipo de artículo solo '
    'muestra los tipos de la categoría elegida. Ubicación, Resguardante, Estado operativo y ¿Donado? '
    'también se eligen de la lista; el resguardante se reconoce por su número de empleado o por su '
    'nombre completo, en cualquier orden. Color '
    'trae una lista de sugerencias, pero puede escribir otro: Excel le avisará y basta con aceptar. '
    'La fecha de adquisición se escribe día/mes/año (por ejemplo 15/03/2024); no se aceptan fechas '
    'futuras ni anteriores a 1980.',
    '4. SI PEGA DATOS DE OTRO EXCEL, use Pegado especial > Valores (solo valores), para no perder las '
    'listas. Fecha de adquisición: DD/MM/AAAA. Costo: un número (12500.50), opcional también en bienes '
    'donados (se redondea a centavos). En marca, modelo y número de serie, "S/S", "SS", "S/M", "N/A" o un '
    'guion se toman como vacío. '
    'El estado de registro lo calcula el sistema; no se captura. Estado operativo vacío = Útil.',
    '5. SUBA EL ARCHIVO. Si hay textos que el sistema no reconoce (por ejemplo "BODEGA CANCHAS"), primero '
    'le pregunta a qué valor equivalen, una vez por texto, y lo recuerda para las siguientes cargas. '
    'Después muestra una vista previa con las filas válidas y las filas con error (y avisos, por ejemplo '
    'posibles duplicados); al confirmar solo entran las válidas. Un marbete o folio '
    'que ya existe se rechaza; una serie repetida solo se avisa (un lote puede compartirla). No suba dos veces el mismo archivo. Máximo '
    f'{MAX_FILAS} filas entre las tres hojas. Cargue primero el inventario más reciente (2026) y después '
    'los años anteriores.',
    '6. HOJAS DE CONSULTA. "Listas" y "Tipos" muestran los valores de los desplegables ("Tipos" tiene '
    'los tipos de artículo de cada categoría). Están protegidas para que no se modifiquen por accidente: '
    'puede seleccionar y copiar, pero no editar. Si falta un valor, agréguelo en el sistema y descargue '
    'la plantilla de nuevo.',
    '',
    'EJEMPLO (no lo copie: es solo para ver el formato)',
]

EJEMPLO = [
    ('Hoja Activos', ['Marbete', 'Categoría', 'Tipo de artículo', 'Marca', 'Modelo', 'Número de serie',
                      'Color', 'Descripción']),
    ('', ['02-520-00001', 'EQUIPO DE CÓMPUTO', 'Laptop', 'Dell', 'Latitude 5420', 'SN12345',
          'Negro', 'Laptop de oficina']),
    ('', ['Ubicación', 'Resguardante', 'Estado operativo', 'Fecha de adquisición',
          'Costo de adquisición', '¿Donado?']),
    ('', ['Oficina de Informática', '1234 · Nombre del empleado', 'Útil', '15/01/2024',
          '12500.50', 'No']),
]


def generar_plantilla():
    """Bytes del .xlsx de la plantilla (RF-24)."""
    libro = Workbook()
    ayuda = libro.active
    ayuda.title = 'Instrucciones'
    for i, linea in enumerate(INSTRUCCIONES, start=1):
        celda = ayuda.cell(row=i, column=1, value=linea)
        celda.alignment = Alignment(wrap_text=True, vertical='top')
    ayuda['A1'].font = Font(bold=True, size=13)
    ayuda.column_dimensions['A'].width = 120
    for numero in range(5, 11):          # los puntos 1 a 6
        ayuda.row_dimensions[numero].height = 48
    fila_ejemplo = len(INSTRUCCIONES) + 1
    ayuda.cell(row=len(INSTRUCCIONES), column=1).font = Font(bold=True)
    for desplazamiento, (_, valores) in enumerate(EJEMPLO):
        ayuda.cell(row=fila_ejemplo + desplazamiento, column=1,
                   value='   ' + '  |  '.join(valores)).font = Font(
            italic=True, bold=(desplazamiento % 2 == 0))

    hojas = [libro.create_sheet(nombre) for nombre, _, _ in HOJAS]
    listas = libro.create_sheet('Listas')
    tipos_hoja = libro.create_sheet('Tipos')

    categorias = list(Categoria.objects.filter(activo=True).order_by('nombre'))
    ubicaciones = [_etiqueta_ubicacion(u) for u in sorted(
        Ubicacion.objects.filter(activo=True), key=lambda u: clave_natural(u.nombre))]
    personal = [_etiqueta_personal(p) for p in Personal.objects.filter(
        activo=True).order_by('primer_apellido', 'segundo_apellido', 'nombre_pila')]
    estados = [e.nombre for e in EstadoOperativo.objects.filter(activo=True).exclude(
        pk='NOLOC').order_by('codigo')]
    listas_datos = [('Categoría', [c.nombre for c in categorias]), ('Ubicación', ubicaciones),
                    ('Resguardante', personal), ('Estado operativo', estados),
                    ('¿Donado?', ['Sí', 'No']), ('Color', colores_sugeridos())]
    rangos = {}
    for columna, (titulo, valores) in enumerate(listas_datos, start=1):
        listas.cell(row=1, column=columna, value=titulo).font = Font(bold=True)
        for fila, valor in enumerate(valores, start=2):
            listas.cell(row=fila, column=columna, value=valor)
        letra = get_column_letter(columna)
        listas.column_dimensions[letra].width = 44
        rangos[titulo] = "=Listas!$%s$2:$%s$%d" % (letra, letra, max(len(valores) + 1, 2))

    # Tipos por categoría: una columna por categoría en "Tipos" y un nombre
    # definido por columna; "Listas" guarda la correspondencia categoría -> nombre
    # para que el desplegable del tipo se arme con INDIRECT.
    columna_mapa = len(listas_datos) + 2
    listas.cell(row=1, column=columna_mapa, value='Categoría (tipos)').font = Font(bold=True)
    listas.cell(row=1, column=columna_mapa + 1, value='Nombre del rango').font = Font(bold=True)
    letra_cat, letra_rango = get_column_letter(columna_mapa), get_column_letter(columna_mapa + 1)
    listas.column_dimensions[letra_cat].width = 44
    listas.column_dimensions[letra_rango].width = 18
    for numero, categoria in enumerate(categorias, start=1):
        nombres = [t.nombre for t in TipoArticulo.objects.filter(
            categoria=categoria, activo=True).order_by('nombre')]
        letra = get_column_letter(numero)
        tipos_hoja.cell(row=1, column=numero, value=categoria.nombre).font = Font(bold=True)
        for fila, nombre in enumerate(nombres, start=2):
            tipos_hoja.cell(row=fila, column=numero, value=nombre)
        tipos_hoja.column_dimensions[letra].width = 34
        rango = 'tip_%d' % numero
        libro.defined_names[rango] = DefinedName(
            rango, attr_text="Tipos!$%s$2:$%s$%d" % (letra, letra, max(len(nombres) + 1, 2)))
        listas.cell(row=numero + 1, column=columna_mapa, value=categoria.nombre)
        listas.cell(row=numero + 1, column=columna_mapa + 1, value=rango)
    ultimo_mapa = max(len(categorias) + 1, 2)
    mapa = "Listas!$%s$2:$%s$%d" % (letra_cat, letra_rango, ultimo_mapa)

    colores_sugeridos_hoja = bool(dict(listas_datos)['Color'])
    relleno = PatternFill('solid', fgColor='1F4E78')
    relleno_obligatorio = PatternFill('solid', fgColor='9C2F2F')
    ultima = MAX_FILAS + 1
    columna_de = {clave: get_column_letter(i) for i, (clave, *_) in enumerate(COLUMNAS, start=1)}
    for hoja, (nombre, _, _) in zip(hojas, HOJAS):
        for i, (clave, _, ancho, obligatoria) in enumerate(COLUMNAS, start=1):
            celda = hoja.cell(row=1, column=i, value=encabezado_de(clave, nombre))
            celda.font = Font(bold=True, color='FFFFFF')
            celda.fill = relleno_obligatorio if (obligatoria or (
                clave == 'identificador' and nombre == 'Activos')) else relleno
            celda.alignment = Alignment(vertical='center', wrap_text=True)
            hoja.column_dimensions[get_column_letter(i)].width = ancho
        hoja.freeze_panes = 'A2'
        validaciones = [('categoria', rangos['Categoría']), ('ubicacion', rangos['Ubicación']),
                        ('resguardante', rangos['Resguardante']),
                        ('estado_operativo', rangos['Estado operativo']),
                        ('donado', rangos['¿Donado?']),
                        ('tipo_articulo', '=INDIRECT(VLOOKUP($%s2,%s,2,FALSE))' % (
                            columna_de['categoria'], mapa))]
        if colores_sugeridos_hoja:
            # Lista con aviso: si el color no está, Excel pregunta y permite continuar.
            validacion = DataValidation(
                type='list', formula1=rangos['Color'], allow_blank=True, showErrorMessage=True,
                errorStyle='warning', errorTitle='Color fuera de la lista',
                error='Este color no está en la lista de sugerencias. ¿Desea usarlo de todos modos?')
            hoja.add_data_validation(validacion)
            validacion.add('%s2:%s%d' % (columna_de['color'], columna_de['color'], ultima))
        # Fecha de adquisición: Excel de escritorio no trae calendario en la celda; esta validación
        # rechaza lo que no sea fecha (por ejemplo "20"), las futuras y las anteriores a 1980.
        validacion = DataValidation(
            type='date', operator='between', formula1='DATE(%d,%d,%d)' % (
                FECHA_MINIMA.year, FECHA_MINIMA.month, FECHA_MINIMA.day),
            formula2='TODAY()', allow_blank=True, showErrorMessage=True, showInputMessage=True,
            promptTitle='Fecha de adquisición',
            prompt='Escriba día/mes/año, por ejemplo 15/03/2024. Con Ctrl+; pone la fecha de hoy.',
            errorTitle='Fecha no válida',
            error='Escriba una fecha completa como 15/03/2024, no futura y posterior a 1980.')
        hoja.add_data_validation(validacion)
        validacion.add('%s2:%s%d' % (columna_de['fecha_adquisicion'], columna_de['fecha_adquisicion'], ultima))
        for clave, formula in validaciones:
            validacion = DataValidation(
                type='list', formula1=formula, allow_blank=True, showErrorMessage=True,
                errorTitle='Valor no válido',
                error='Elija un valor de la lista (primero la categoría y luego el tipo).'
                if clave == 'tipo_articulo' else 'Elija un valor de la lista.')
            hoja.add_data_validation(validacion)
            validacion.add('%s2:%s%d' % (columna_de[clave], columna_de[clave], ultima))
        posicion = {clave: i for i, (clave, *_) in enumerate(COLUMNAS)}
        for fila in hoja.iter_rows(min_row=2, max_row=min(ultima, 300)):
            fila[posicion['fecha_adquisicion']].number_format = 'DD/MM/YYYY'
            fila[posicion['costo_adquisicion']].number_format = '#,##0.00'

    # Las hojas que alimentan los desplegables quedan visibles como consulta, pero
    # protegidas (sin contraseña): se pueden seleccionar y copiar, no editar, para
    # que nadie ordene o borre por accidente los rangos de los que dependen.
    for consulta in (listas, tipos_hoja):
        consulta.freeze_panes = 'A2'
        proteccion = consulta.protection
        proteccion.sheet = True
        proteccion.selectLockedCells = False      # False = permitido
        proteccion.selectUnlockedCells = False
        proteccion.formatColumns = False          # puede ensanchar columnas

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


# ------------------------------------------------------------------- lectura

def leer_archivo(contenido):
    """Lee las hojas Activos, Comodatos y Enseres.

    Devuelve (filas, hojas_ignoradas) con filas = [(hoja, número_de_fila,
    {clave: valor_de_celda})] en el orden Activos, Comodatos, Enseres."""
    if len(contenido) > MAX_BYTES:
        raise ArchivoInvalido('El archivo pesa más de %d MB.' % (MAX_BYTES // (1024 * 1024)))
    if not contenido.startswith(b'PK'):
        raise ArchivoInvalido('El archivo no es un Excel (.xlsx) válido.')
    try:
        libro = load_workbook(BytesIO(contenido), read_only=True, data_only=True)
    except Exception:
        raise ArchivoInvalido('El archivo no es un Excel (.xlsx) válido.')
    try:
        encontradas, ignoradas = {}, []
        for nombre in libro.sheetnames:
            canonica = _hoja_conocida(nombre)
            if canonica and canonica not in encontradas:
                encontradas[canonica] = libro[nombre]
            elif _n(nombre) not in ('instrucciones', 'listas', 'tipos'):
                ignoradas.append(nombre)
        if not encontradas:
            raise ArchivoInvalido(
                'No se encontró ninguna de las hojas "Activos", "Comodatos" o "Enseres". '
                'Use la plantilla del sistema.')
        resultado = []
        for hoja_nombre, _, _ in HOJAS:
            hoja = encontradas.get(hoja_nombre)
            if hoja is None:
                continue
            filas = hoja.iter_rows(values_only=True)
            encabezados = next(filas, None)
            if encabezados is None:
                continue
            columnas = {}
            for posicion, texto in enumerate(encabezados):
                columnas.setdefault(_n(str(texto or '').rstrip('* ').strip()), posicion)
            posiciones, faltan = {}, []
            for clave, _, _, _ in COLUMNAS:
                if clave == 'identificador':
                    candidatos = [columnas[a] for a in ALIAS_IDENTIFICADOR if a in columnas]
                    posicion = min(candidatos) if candidatos else None
                else:
                    posicion = columnas.get(_n(ENCABEZADOS[clave]))
                if posicion is None:
                    faltan.append(encabezado_de(clave, hoja_nombre))
                posiciones[clave] = posicion
            if faltan:
                raise ArchivoInvalido(
                    'Faltan columnas en la hoja "%s": %s. Use la plantilla del sistema.'
                    % (hoja_nombre, ', '.join(faltan)))
            for numero, fila in enumerate(filas, start=2):
                datos = {clave: (fila[pos] if pos < len(fila) else None)
                         for clave, pos in posiciones.items()}
                if all(v is None or str(v).strip() == '' for v in datos.values()):
                    continue
                resultado.append((hoja_nombre, numero, datos))
                if len(resultado) > MAX_FILAS:
                    raise ArchivoInvalido(
                        'El archivo tiene más de %d filas entre las tres hojas. Divídalo en '
                        'archivos más pequeños.' % MAX_FILAS)
        if not resultado:
            raise ArchivoInvalido('El archivo no tiene filas con datos.')
        return resultado, ignoradas
    finally:
        libro.close()


# ---------------------------------------------------------------- validación

class _Catalogos:
    """Catálogos en memoria para no consultar la base por cada fila."""

    def __init__(self):
        def mapa(pares):
            resultado = {}
            for texto, pk in pares:
                resultado.setdefault(_n(texto), pk)
            return resultado

        categorias = list(Categoria.objects.all())
        self.categorias = mapa([(c.codigo, c.pk) for c in categorias]
                               + [(c.nombre, c.pk) for c in categorias])
        self.nombre_categoria = {c.pk: c.nombre for c in categorias}
        self.estados = mapa([(e.codigo, e.pk) for e in EstadoOperativo.objects.all()]
                            + [(e.nombre, e.pk) for e in EstadoOperativo.objects.all()])
        # Tipos de cada categoría (por nombre o código) y, aparte, en qué
        # categorías existe cada nombre, para decir "pertenece a otra categoría".
        self.tipos = {}
        self.tipo_en_categorias = {}
        for t in TipoArticulo.objects.all():
            self.tipos.setdefault(t.categoria_id, {})
            self.tipos[t.categoria_id].setdefault(_n(t.codigo), t.pk)
            self.tipos[t.categoria_id].setdefault(_n(t.nombre), t.pk)
            self.tipo_en_categorias.setdefault(_n(t.nombre), set()).add(t.categoria_id)
            self.tipo_en_categorias.setdefault(_n(t.codigo), set()).add(t.categoria_id)
        ubicaciones = list(Ubicacion.objects.all())
        nombres = {}
        for u in ubicaciones:
            nombres[_n(u.nombre)] = nombres.get(_n(u.nombre), 0) + 1
        pares = [(u.codigo, u.pk) for u in ubicaciones]
        pares += [(_etiqueta_ubicacion(u), u.pk) for u in ubicaciones]
        pares += [(u.nombre, u.pk) for u in ubicaciones if nombres[_n(u.nombre)] == 1]
        self.ubicaciones = mapa(pares)
        personal = list(Personal.objects.all())
        self.personal = mapa([(p.numero_empleado, p.pk) for p in personal]
                             + [(_etiqueta_personal(p), p.pk) for p in personal])
        # Equivalencias, nombres de personal en otro orden y colores (DEC-028).
        self.res = eqv.Resolutor()

    @staticmethod
    def buscar(mapa, texto):
        n = _n(texto)
        if n in mapa:
            return mapa[n]
        return mapa.get(_n(str(texto).split('·')[0]))


def _primer_mensaje(errores):
    resultado = {}
    for campo, mensajes in errores.items():
        if isinstance(mensajes, (list, tuple)):
            mensajes = [m for m in mensajes if m]
            mensaje = str(mensajes[0]) if mensajes else 'Dato no válido.'
        else:
            mensaje = str(mensajes)
        if mensaje.startswith('Este campo es requerido') or mensaje.startswith(
                'This field is required') or 'no puede estar en blanco' in mensaje:
            mensaje = 'Este dato es obligatorio.'
        resultado[CAMPO_DEL_SERIALIZADOR.get(campo, campo)] = mensaje
    return resultado


def _fila_previa(hoja, numero, crudo, errores, alta=None, folio=None, avisos=None):
    resumen = {clave: _texto(crudo.get(clave)) for clave in ENCABEZADOS}
    resumen['origen'] = ORIGEN_NOMBRE[hoja]
    return {'hoja': hoja, 'fila': numero, 'estado': 'error' if errores else 'valida',
            'errores': errores, 'avisos': avisos if avisos is not None else {}, 'datos': resumen,
            '_alta': alta, '_folio': folio, '_pendientes': []}


ORIGEN_DE_HOJA = {hoja: origen for hoja, origen, _ in HOJAS}
ORIGEN_NOMBRE = {'Activos': 'Activo', 'Comodatos': 'Comodato', 'Enseres': 'Enser'}


def _validar_fila(hoja, numero, crudo, cat):
    errores = {}
    avisos = {}
    # (campo, texto) que no se reconocieron y se pueden resolver con una
    # equivalencia (paso "Equivalencias", DEC-028).
    pendientes = []
    origen = ORIGEN_DE_HOJA[hoja]
    crudo = dict(crudo)
    for clave in ('marca', 'modelo', 'num_serie', 'color', 'descripcion'):
        texto = _texto(crudo.get(clave))
        if texto is not None and _n(texto) in MARCADORES_VACIOS:
            if clave in ('marca', 'modelo', 'num_serie'):
                avisos[clave] = '"%s" se tomó como vacío y no se guardó.' % texto
            crudo[clave] = None

    # DEC-029: en los Activos de la Contadora la columna MARCA trae el número de
    # serie. Si marca y serie son iguales, la marca se deja vacía (la serie se guarda).
    marca, serie = _texto(crudo.get('marca')), _texto(crudo.get('num_serie'))
    if marca and serie and _n(marca) == _n(serie):
        crudo['marca'] = None
        avisos['marca'] = 'La marca era igual al número de serie: se dejó vacía.'

    def pedir(clave):
        if _texto(crudo.get(clave)) is None:
            errores[clave] = 'Este dato es obligatorio.'
            return None
        return _texto(crudo.get(clave))

    def sin_reconocer(clave, nombre, texto):
        errores[clave] = ('No se reconoce %s "%s". Indique su equivalencia o elija un valor '
                          'de la lista.' % (nombre, texto))
        pendientes.append((clave, texto))

    def catalogo(clave, mapa, nombre, obligatorio=True, equivalente=True):
        texto = pedir(clave) if obligatorio else _texto(crudo.get(clave))
        if texto is None:
            return None
        pk = cat.buscar(mapa, texto)
        if pk is None and clave == 'resguardante':
            pk = cat.res.persona_por_texto(texto)
            if pk is not None:
                pk = int(pk)
        if pk is None and equivalente:
            pk = cat.res.equivalencia(clave, texto)
            if pk is not None and clave == 'resguardante':
                pk = int(pk)
        if pk is None:
            if equivalente:
                sin_reconocer(clave, nombre, texto)
            else:
                errores[clave] = 'No se reconoce %s "%s". Elija un valor de la lista.' % (nombre, texto)
        return pk

    # Categoría y tipo. El tipo puede venir en "Tipo de artículo" o, si está
    # vacío, en "Descripción" (así lo escribe la Contadora). La categoría del
    # archivo solo se usa si es del sistema; si no, sale del tipo.
    texto_categoria = _texto(crudo.get('categoria'))
    categoria = cat.buscar(cat.categorias, texto_categoria) if texto_categoria else None
    texto_tipo = _texto(crudo.get('tipo_articulo')) or _texto(crudo.get('descripcion'))
    tipo = None
    if texto_tipo is None:
        errores['tipo_articulo'] = 'Este dato es obligatorio.'
    else:
        if categoria is not None:
            tipo = cat.tipos.get(categoria, {}).get(_n(texto_tipo))
        if tipo is None:
            tipo = cat.res.equivalencia('tipo_articulo', texto_tipo)
            if tipo is None and categoria is None:
                tipo = cat.res.tipo_sin_categoria(texto_tipo)
            if tipo is not None and categoria is not None and \
                    cat.res.tipos[tipo].categoria_id != categoria:
                errores['tipo_articulo'] = 'El tipo "%s" no pertenece a la categoría "%s".' % (
                    texto_tipo, cat.nombre_categoria[categoria])
                tipo = None
            elif tipo is None:
                otras = cat.tipo_en_categorias.get(_n(texto_tipo))
                if otras and categoria is not None:
                    errores['tipo_articulo'] = 'El tipo "%s" no pertenece a la categoría "%s".' % (
                        texto_tipo, cat.nombre_categoria[categoria])
                else:
                    sin_reconocer('tipo_articulo', 'el tipo de artículo', texto_tipo)
        # Si la categoría no es del sistema (la Contadora pega su "nombre de la
        # cuenta"), se usa la del tipo sin avisar: pasa en casi todas sus filas.
    ubicacion = catalogo('ubicacion', cat.ubicaciones, 'la ubicación')
    resguardante = catalogo('resguardante', cat.personal, 'al resguardante')
    estado = catalogo('estado_operativo', cat.estados, 'el estado operativo', obligatorio=False)

    # Color y descripción: obligatorios en el alta manual (DEC-011), pero en la
    # carga masiva un vacío no detiene la fila (DEC-028).
    color = _texto(crudo.get('color'))
    if color is None:
        color = eqv.COLOR_SIN_ESPECIFICAR
        avisos['color'] = 'Sin color: se guardó "%s".' % eqv.COLOR_SIN_ESPECIFICAR
    else:
        canonico = cat.res.colores.canonico(color)
        if canonico != color and _n(canonico) != _n(color):
            avisos['color'] = '"%s" se guardó como "%s".' % (color, canonico)
        color = canonico
    descripcion = _texto(crudo.get('descripcion'))
    if descripcion is None and texto_tipo is not None:
        descripcion = texto_tipo      # sin aviso, por la misma razón
    if descripcion is not None and len(descripcion) > 150:
        errores['descripcion'] = 'La descripción no puede tener más de 150 caracteres.'

    try:
        donado = _si_no(crudo.get('donado'))
    except ValueError:
        donado = False
        errores['donado'] = 'Escriba Sí o No.'
    try:
        fecha = _fecha(crudo.get('fecha_adquisicion'))
    except ValueError:
        fecha = None
        errores['fecha_adquisicion'] = 'Fecha no válida. Use DD/MM/AAAA.'
    else:
        if fecha and fecha < FECHA_MINIMA:
            errores['fecha_adquisicion'] = 'Fecha no válida (anterior al %s). Use DD/MM/AAAA.' % (
                FECHA_MINIMA.strftime('%d/%m/%Y'))
            fecha = None
    try:
        costo = _costo(crudo.get('costo_adquisicion'))
    except ValueError:
        costo = None
        errores['costo_adquisicion'] = 'El costo debe ser un número.'
    else:
        # Excel guarda 884.0016 o 331.4394: se redondea a centavos (DEC-028).
        if costo is not None and costo != costo.quantize(Decimal('0.01')):
            redondeado = costo.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if abs(costo - redondeado) >= Decimal('0.0001'):
                avisos['costo_adquisicion'] = 'El costo %s se redondeó a %s.' % (
                    _texto(crudo.get('costo_adquisicion')), redondeado)
            costo = redondeado

    identificador = _texto(crudo.get('identificador'))
    folio = None
    if origen == 'ACT':
        if identificador is None:
            errores['identificador'] = 'Los activos llevan marbete oficial.'
    elif identificador is not None:
        folio, identificador = identificador, None
        if len(folio) > 25:
            errores['identificador'] = 'El folio no puede tener más de 25 caracteres.'

    if errores:
        fila = _fila_previa(hoja, numero, crudo, errores, avisos=avisos)
        fila['_pendientes'] = pendientes
        return fila

    entrada = {'origen': origen, 'tipo_articulo': tipo, 'ubicacion': ubicacion,
               'resguardante': resguardante, 'color': color, 'descripcion': descripcion,
               'marbete_oficial': identificador, 'marca': _texto(crudo.get('marca')),
               'modelo': _texto(crudo.get('modelo')), 'num_serie': _texto(crudo.get('num_serie')),
               'fecha_adquisicion': fecha.isoformat() if fecha else None,
               'costo_adquisicion': str(costo) if costo is not None else None,
               'donado': donado}
    if estado:
        entrada['estado_operativo'] = estado
    serializador = ArticuloCrearSerializer(data=entrada)
    if not serializador.is_valid():
        return _fila_previa(hoja, numero, crudo, _primer_mensaje(serializador.errors), avisos=avisos)
    return _fila_previa(hoja, numero, crudo, {}, alta=serializador.validated_data, folio=folio,
                        avisos=avisos)


def _revisar_duplicados(filas):
    """Marca como error los identificadores repetidos en el archivo o que ya
    existen en el sistema. Las series repetidas solo se avisan (DEC-029)."""
    def clave_identificador(fila):
        alta = fila['_alta']
        return fila['_folio'] or alta.get('marbete_oficial')

    candidatos = [f for f in filas if f['estado'] == 'valida']
    marbetes = [f['_alta'].get('marbete_oficial') for f in candidatos if f['_alta'].get('marbete_oficial')]
    folios = [f['_folio'] for f in candidatos if f['_folio']]
    series = [f['_alta'].get('num_serie') for f in candidatos if f['_alta'].get('num_serie')]
    en_base = {
        'marbete': {_n(x) for x in Articulo.objects.filter(
            marbete_oficial__in=marbetes).values_list('marbete_oficial', flat=True)},
        'folio': {_n(x) for x in Articulo.objects.filter(
            folio_interno__in=folios).values_list('folio_interno', flat=True)},
        'serie': {_n(x) for x in Articulo.objects.filter(
            num_serie__in=series).values_list('num_serie', flat=True)},
    }
    vistos_id = {}
    repetidas = Counter(_n(s) for s in series)

    def donde(f):
        return 'la fila %d de la hoja %s' % (f['fila'], f['hoja'])

    for fila in filas:
        if fila['estado'] != 'valida':
            # Las filas con error también "ocupan" su identificador para avisar
            # de repetidos, pero solo si lo tienen capturado.
            continue
        alta = fila['_alta']
        identificador = clave_identificador(fila)
        serie = alta.get('num_serie')
        errores = {}
        if identificador:
            n = _n(identificador)
            tipo = 'marbete' if alta.get('marbete_oficial') else 'folio'
            if n in en_base[tipo]:
                errores['identificador'] = 'Duplicado: ese %s ya está registrado en el sistema.' % tipo
            elif n in vistos_id:
                errores['identificador'] = 'Repetido: ya aparece en %s.' % donde(vistos_id[n])
            else:
                vistos_id[n] = fila
        if serie:
            # DEC-029: la serie puede repetirse (un lote comparte serie): aviso, no error.
            n = _n(serie)
            if n in en_base['serie']:
                fila['avisos']['num_serie'] = 'Esta serie ya la tiene otro artículo del sistema.'
            elif repetidas[n] > 1:
                fila['avisos']['num_serie'] = 'Esta serie se repite en %d filas del archivo.' % repetidas[n]
        if errores:
            fila['estado'], fila['errores'] = 'error', errores


def _clave_parecido(tipo, descripcion, marca, modelo, color, ubicacion, resguardante):
    return (tipo, _n(descripcion), _n(marca), _n(modelo), _n(color), ubicacion, resguardante)


def _avisar_posibles_duplicados(filas):
    """Aviso (no rechazo) en las filas sin marbete, folio ni serie —que no se pueden reconocer
    como repetidas por un identificador— cuando coinciden tipo, descripción, marca, modelo,
    color, ubicación y resguardante con un artículo existente o con otra fila del archivo."""
    candidatos = [f for f in filas if f['estado'] == 'valida' and not f['_folio']
                  and not f['_alta'].get('marbete_oficial') and not f['_alta'].get('num_serie')]
    if not candidatos:
        return
    tipos = {f['_alta']['tipo_articulo'].pk for f in candidatos}
    en_base = {}
    for a in Articulo.objects.filter(tipo_articulo_id__in=tipos).values_list(
            'num', 'tipo_articulo_id', 'descripcion', 'marca', 'modelo', 'color',
            'ubicacion_id', 'resguardante_id'):
        en_base.setdefault(_clave_parecido(*a[1:]), a[0])
    vistos = {}
    for fila in candidatos:
        alta = fila['_alta']
        clave = _clave_parecido(alta['tipo_articulo'].pk, alta['descripcion'], alta.get('marca'),
                                alta.get('modelo'), alta['color'], alta['ubicacion'].pk,
                                alta['resguardante'].pk)
        if clave in en_base:
            fila['avisos']['posible_duplicado'] = (
                'Posible duplicado: se parece al artículo %d que ya está en el sistema.'
                % en_base[clave])
        elif clave in vistos:
            fila['avisos']['posible_duplicado'] = (
                'Posible duplicado: se parece a la fila %d de la hoja %s de este archivo.'
                % (vistos[clave]['fila'], vistos[clave]['hoja']))
        else:
            vistos[clave] = fila


def _asigna_folio(fila):
    return fila['estado'] == 'valida' and fila['_alta']['origen'].pk in ('COM', 'ENS') \
        and not fila['_folio']


def _revisar_folios_disponibles(filas):
    """Los folios que asigna el sistema (Comodato y Enser sin folio) caben en
    el máximo de 999 del mes (RF-06)."""
    periodo = timezone.localtime(timezone.now()).strftime('%m%y')
    contador = ContadorFolio.objects.filter(clave='FI-%s' % periodo).first()
    libres = MAXIMO_POR_MES - (contador.ultimo if contador else 0)
    for fila in filas:
        if fila['estado'] != 'valida':
            continue
        if fila['_alta']['origen'].pk in ('COM', 'ENS') and not fila['_folio']:
            if libres <= 0:
                fila['estado'] = 'error'
                fila['errores'] = {'identificador': (
                    'Se alcanzó el máximo de %d folios internos de este mes: escriba el '
                    'folio que ya tiene el bien o cargue esta fila el mes siguiente.'
                    % MAXIMO_POR_MES)}
            else:
                libres -= 1


def _lote_previo(huella):
    """El mismo archivo (mismo contenido) ya cargado antes, o None. Evita que
    volver a subirlo duplique las filas que no tienen marbete, folio ni serie."""
    return Bitacora.objects.filter(
        modulo='carga_masiva', registro_id='lote-%s' % huella[:12]).select_related('usuario').first()


CAMPOS_PENDIENTES = [Equivalencia.TIPO_ARTICULO, Equivalencia.UBICACION,
                     Equivalencia.RESGUARDANTE, Equivalencia.ESTADO_OPERATIVO]


def _pendientes(filas, cat):
    """Textos sin reconocer, una vez cada uno, con cuántas filas los usan y
    hasta tres sugerencias (DEC-028)."""
    juntos = {}
    for fila in filas:
        for campo, texto in fila.get('_pendientes') or []:
            clave = (campo, _n(texto))
            if clave not in juntos:
                juntos[clave] = {'campo': campo, 'texto': texto, 'filas': 0, 'hojas': []}
            juntos[clave]['filas'] += 1
            if fila['hoja'] not in juntos[clave]['hojas']:
                juntos[clave]['hojas'].append(fila['hoja'])
    etiquetas = {campo: {o['valor']: o['etiqueta'] for o in cat.res.opciones(campo)}
                 for campo in CAMPOS_PENDIENTES}
    resultado = []
    for (campo, _), p in sorted(juntos.items(), key=lambda x: (
            CAMPOS_PENDIENTES.index(x[0][0]), -x[1]['filas'], x[0][1])):
        sugeridas = [(v, pu, pa) for v, pu, pa in cat.res.sugerencias(campo, p['texto'])
                     if v in etiquetas[campo]]
        sugerencias = [{'valor': v, 'etiqueta': etiquetas[campo][v], 'puntaje': round(pu, 2)}
                       for v, pu, _ in sugeridas]
        p['campo_nombre'] = eqv.NOMBRE_CAMPO[campo]
        p['sugerencias'] = sugerencias
        # Solo se deja elegida una sugerencia muy parecida.
        p['elegida'] = (sugeridas[0][0] if sugeridas
                        and sugeridas[0][2] >= eqv.UMBRAL_ELEGIDA else None)
        p['puede_crear'] = campo in (Equivalencia.UBICACION, Equivalencia.TIPO_ARTICULO)
        resultado.append(p)
    return resultado


def _opciones_equivalencias(cat, pendientes):
    if not pendientes:
        return {}
    campos = {p['campo'] for p in pendientes}
    opciones = {campo: cat.res.opciones(campo) for campo in CAMPOS_PENDIENTES if campo in campos}
    if Equivalencia.TIPO_ARTICULO in campos:
        opciones['categorias'] = [{'valor': c.pk, 'etiqueta': c.nombre} for c in sorted(
            (c for c in cat.res.categorias.values() if c.activo), key=lambda c: _n(c.nombre))]
    return opciones


def validar_archivo(contenido):
    """Vista previa: no guarda nada. Devuelve el resumen y todas las filas."""
    crudas, ignoradas = leer_archivo(contenido)
    catalogos = _Catalogos()
    filas = [_validar_fila(hoja, numero, crudo, catalogos) for hoja, numero, crudo in crudas]
    _revisar_duplicados(filas)
    _revisar_folios_disponibles(filas)
    _avisar_posibles_duplicados(filas)
    for f in filas:
        f['folio_nuevo'] = _asigna_folio(f)
    validas = sum(1 for f in filas if f['estado'] == 'valida')
    pendientes = _pendientes(filas, catalogos)
    huella = hashlib.sha256(contenido).hexdigest()
    previo = _lote_previo(huella)
    hojas = []
    for hoja, origen, _ in HOJAS:
        de_hoja = [f for f in filas if f['hoja'] == hoja]
        if de_hoja:
            buenas = sum(1 for f in de_hoja if f['estado'] == 'valida')
            hojas.append({'hoja': hoja, 'origen': ORIGEN_NOMBRE[hoja], 'filas': len(de_hoja),
                          'validas': buenas, 'con_error': len(de_hoja) - buenas})
    return {
        'hash': huella,
        'total': len(filas), 'validas': validas, 'con_error': len(filas) - validas,
        # Filas válidas de Comodatos/Enseres sin folio: el sistema les asignará uno nuevo al confirmar.
        'folios_nuevos': sum(1 for f in filas if f['folio_nuevo']),
        'con_aviso': sum(1 for f in filas if f['avisos']),
        # Si este mismo archivo ya se cargó: cuándo y quién (confirmar lo rechaza).
        'ya_cargado': None if previo is None else {
            'fecha': timezone.localtime(previo.fecha_hora).strftime('%Y-%m-%d %H:%M'),
            'usuario': previo.usuario.username},
        'hojas': hojas, 'hojas_ignoradas': ignoradas,
        'columnas': dict(ENCABEZADOS, identificador='Marbete o folio'), 'filas': filas,
        # Textos sin reconocer, para el paso "Equivalencias" (DEC-028).
        'pendientes': pendientes,
        'opciones_equivalencias': _opciones_equivalencias(catalogos, pendientes),
    }


def publicas(filas):
    """Quita los datos internos para responder por la API."""
    return [{k: v for k, v in f.items() if not k.startswith('_')} for f in filas]


# ------------------------------------------------------------------- carga

def cargar_archivo(contenido, nombre, usuario, hash_revisado):
    """Vuelve a validar y guarda solo las filas válidas, en una transacción."""
    if hash_revisado != hashlib.sha256(contenido).hexdigest():
        raise ValidationError({'archivo': (
            'El archivo no es el mismo que se revisó. Súbalo de nuevo para ver la vista previa.')})
    resultado = validar_archivo(contenido)
    if resultado['ya_cargado']:
        raise ValidationError({'archivo': (
            'Este mismo archivo ya se cargó el %(fecha)s (usuario %(usuario)s). '
            'Para cargar filas nuevas use un archivo distinto.' % resultado['ya_cargado'])})
    validas = [f for f in resultado['filas'] if f['estado'] == 'valida']
    if not validas:
        raise ValidationError({'archivo': 'No hay filas válidas que cargar.'})

    nombre = (nombre or 'archivo.xlsx')[:120]
    hoy = timezone.localdate().strftime('%d/%m/%Y')
    motivo = 'Carga masiva (%s, %s)' % (nombre, hoy)
    cargados = []
    with transaction.atomic():
        for fila in validas:
            try:
                articulo = alta_articulo(
                    fila['_alta'], usuario, requiere_resguardo=False,
                    folio_interno=fila['_folio'], motivo=motivo)
            except ValidationError as error:
                raise ValidationError({'archivo': 'No se pudo cargar la fila %d de %s (%s). No se guardó nada.' % (
                    fila['fila'], fila['hoja'], '; '.join(str(v) for v in _aplanar(error.detail)))})
            cargados.append({'hoja': fila['hoja'], 'fila': fila['fila'], 'num': articulo.num,
                             'identificador': articulo.identificador,
                             'folio_nuevo': fila['folio_nuevo']})
        Bitacora.objects.create(
            usuario=usuario, modulo='carga_masiva', accion='INSERT', tabla_afectada='articulo',
            registro_id='lote-%s' % resultado['hash'][:12],
            valor_nuevo=json.dumps({
                'archivo': nombre, 'hash': resultado['hash'], 'filas_en_archivo': resultado['total'],
                'cargados': len(cargados), 'rechazados': resultado['con_error'],
                'folios_asignados': sum(1 for c in cargados if c['folio_nuevo']),
                'por_hoja': {h['hoja']: sum(1 for c in cargados if c['hoja'] == h['hoja'])
                             for h in resultado['hojas']}},
                ensure_ascii=False),
            motivo=motivo[:255])
    rechazadas = [f for f in resultado['filas'] if f['estado'] == 'error']
    return {
        'archivo': nombre, 'hash': resultado['hash'], 'total': resultado['total'],
        'cargados': len(cargados), 'rechazados': len(rechazadas),
        'folios_nuevos': sum(1 for c in cargados if c['folio_nuevo']),
        'hojas': resultado['hojas'], 'articulos': cargados, 'filas_rechazadas': publicas(rechazadas),
    }


def _aplanar(detalle):
    if isinstance(detalle, dict):
        for valor in detalle.values():
            yield from _aplanar(valor)
    elif isinstance(detalle, (list, tuple)):
        for valor in detalle:
            yield from _aplanar(valor)
    else:
        yield detalle
