"""Equivalencias de la carga masiva (DEC-028).

El inventario de la Contadora escribe ubicaciones, tipos de artículo,
resguardantes y estados de muchas formas. La carga masiva primero busca el
valor en el catálogo (nombre o código, sin mayúsculas, acentos ni espacios
extra); si no lo encuentra, busca una equivalencia guardada. Lo que sigue sin
reconocerse se le pregunta al Administrador una vez por texto (no por fila),
con sugerencias; lo que confirma se guarda y la próxima carga ya lo reconoce.

Aquí viven:
- `normalizar`: la misma comparación que usa la carga masiva.
- `Resolutor`: catálogos y equivalencias en memoria para validar un archivo.
- `color_canonico`: "BLANCO NEGRO", "BLANCA" → "Blanco / Negro", "Blanco".
- `guardar`: crea equivalencias (y, si se pide, la ubicación o el tipo nuevo),
  con su registro en la bitácora.
"""
import csv
import difflib
import re
import unicodedata
from pathlib import Path

from django.db import transaction
from rest_framework.exceptions import ValidationError

from auditoria.servicios import datos_de, registrar
from catalogos.models import Categoria, Equivalencia, EstadoOperativo, TipoArticulo, Ubicacion
from personal.models import Personal

SEPARADOR = ' · '
CSV_COLORES = Path(__file__).resolve().parent / 'datos' / 'colores_sugeridos.csv'
# Lo que se guarda cuando la carga masiva trae el color vacío: la base y el
# alta manual siguen exigiendo color (DEC-011); aquí se marca para corregirlo.
COLOR_SIN_ESPECIFICAR = 'Sin especificar'
NOMBRE_CAMPO = dict(Equivalencia.CAMPOS)
# Una sugerencia se deja ya elegida solo si es muy parecida; si no, el
# Administrador tiene que elegir. Así no se acepta "Caja" por "CASETA".
UMBRAL_ELEGIDA = 0.86
UMBRAL_SUGERENCIA = 0.45
MAX_SUGERENCIAS = 3


def normalizar(valor):
    """Sin acentos, sin mayúsculas y con espacios simples."""
    if valor is None:
        return ''
    texto = unicodedata.normalize('NFKD', str(valor))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', texto).strip().casefold()


def _palabras(texto):
    """Palabras de un texto normalizado, sin signos."""
    return [p for p in re.split(r'[^0-9a-zñ]+', normalizar(texto)) if p]


def clave_nombre(texto):
    """Clave para reconocer a una persona escrita en otro orden o con espacios
    dobles: "MARTHA CECILIA AREVALO MENDOZA" = "Arévalo Mendoza Martha Cecilia"."""
    return frozenset(_palabras(texto))


# ----------------------------------------------------------------- colores

def colores_sugeridos():
    if not CSV_COLORES.exists():
        return []
    with open(CSV_COLORES, encoding='utf-8-sig', newline='') as archivo:
        return [fila['color'].strip() for fila in csv.DictReader(archivo) if fila['color'].strip()]


def _clave_color(texto, conocidas):
    claves = []
    for palabra in _palabras(re.sub(r'\by\b', ' ', normalizar(texto))):
        # "BLANCA", "NEGRA", "ROJA" → "blanco", "negro", "rojo"
        if palabra not in conocidas and palabra.endswith('a') and palabra[:-1] + 'o' in conocidas:
            palabra = palabra[:-1] + 'o'
        claves.append(palabra)
    return tuple(claves)


class Colores:
    def __init__(self):
        sugeridos = colores_sugeridos()
        self.conocidas = {p for c in sugeridos for p in _palabras(c)}
        self.por_clave = {}
        for c in sugeridos:
            self.por_clave.setdefault(_clave_color(c, self.conocidas), c)

    def canonico(self, texto):
        """El color de la lista sugerida que corresponde a `texto`, o el mismo texto."""
        return self.por_clave.get(_clave_color(texto, self.conocidas), texto)


# --------------------------------------------------------------- etiquetas

def etiqueta_tipo(t):
    return '%s › %s' % (t.categoria.nombre, t.nombre)


def etiqueta_ubicacion(u):
    return SEPARADOR.join((u.codigo, u.nombre))


def etiqueta_personal(p):
    return SEPARADOR.join((p.numero_empleado, p.nombre_completo))


# --------------------------------------------------------------- resolutor

class Resolutor:
    """Catálogos activos y equivalencias en memoria (una consulta por tabla)."""

    def __init__(self):
        self.tipos = {t.pk: t for t in TipoArticulo.objects.select_related('categoria')}
        self.ubicaciones = {u.pk: u for u in Ubicacion.objects.all()}
        self.personal = {str(p.pk): p for p in Personal.objects.all()}
        self.estados = {e.pk: e for e in EstadoOperativo.objects.all()}
        self.categorias = {c.pk: c for c in Categoria.objects.all()}
        self.colores = Colores()
        destino = {
            Equivalencia.TIPO_ARTICULO: self.tipos, Equivalencia.UBICACION: self.ubicaciones,
            Equivalencia.RESGUARDANTE: self.personal, Equivalencia.ESTADO_OPERATIVO: self.estados,
        }
        self.equivalencias = {campo: {} for campo in destino}
        for e in Equivalencia.objects.filter(activo=True):
            objeto = destino[e.campo].get(e.valor)
            # Si el valor de destino ya no existe o está desactivado, la
            # equivalencia no sirve: se vuelve a preguntar.
            if objeto is not None and getattr(objeto, 'activo', True):
                self.equivalencias[e.campo][e.texto_normalizado] = e.valor
        # Tipos con nombre único entre todas las categorías: se reconocen
        # aunque la categoría del archivo no sea del sistema.
        por_nombre = {}
        for t in self.tipos.values():
            if t.activo:
                por_nombre.setdefault(normalizar(t.nombre), []).append(t.pk)
        self.tipo_unico = {n: pks[0] for n, pks in por_nombre.items() if len(pks) == 1}
        # El código (TIP-001) también: es único.
        self.tipo_unico.update({normalizar(t.pk): t.pk for t in self.tipos.values() if t.activo})
        # Personal por nombre en cualquier orden (solo si no hay dos iguales).
        por_clave = {}
        for p in self.personal.values():
            if p.activo:
                por_clave.setdefault(clave_nombre(p.nombre_completo), []).append(str(p.pk))
        self.persona_por_nombre = {k: v[0] for k, v in por_clave.items() if len(v) == 1}

    # Búsquedas: devuelven la llave del catálogo o None.
    def equivalencia(self, campo, texto):
        return self.equivalencias[campo].get(normalizar(texto))

    def tipo_sin_categoria(self, texto):
        return self.tipo_unico.get(normalizar(texto))

    def persona_por_texto(self, texto):
        return self.persona_por_nombre.get(clave_nombre(texto))

    # Opciones para la pantalla de equivalencias.
    def opciones(self, campo):
        if campo == Equivalencia.TIPO_ARTICULO:
            activos = [t for t in self.tipos.values() if t.activo and t.categoria.activo]
            activos.sort(key=lambda t: (normalizar(t.categoria.nombre), normalizar(t.nombre)))
            return [{'valor': t.pk, 'etiqueta': etiqueta_tipo(t)} for t in activos]
        if campo == Equivalencia.UBICACION:
            activos = sorted((u for u in self.ubicaciones.values() if u.activo),
                             key=lambda u: normalizar(u.nombre))
            return [{'valor': u.pk, 'etiqueta': etiqueta_ubicacion(u)} for u in activos]
        if campo == Equivalencia.RESGUARDANTE:
            activos = sorted((p for p in self.personal.values() if p.activo),
                             key=lambda p: normalizar(p.nombre_completo))
            return [{'valor': str(p.pk), 'etiqueta': etiqueta_personal(p)} for p in activos]
        activos = [e for e in self.estados.values() if e.activo and e.pk != 'NOLOC']
        return [{'valor': e.pk, 'etiqueta': e.nombre} for e in activos]

    def _nombres(self, campo):
        """(valor, textos con los que se le reconoce) para sugerir."""
        if campo == Equivalencia.TIPO_ARTICULO:
            base = {t.pk: [t.nombre] for t in self.tipos.values() if t.activo}
        elif campo == Equivalencia.UBICACION:
            base = {u.pk: [u.nombre] for u in self.ubicaciones.values() if u.activo}
        elif campo == Equivalencia.RESGUARDANTE:
            base = {str(p.pk): [p.nombre_completo] for p in self.personal.values() if p.activo}
        else:
            base = {e.pk: [e.nombre] for e in self.estados.values()
                    if e.activo and e.pk != 'NOLOC'}
        # Los textos ya confirmados también enseñan: "SILLA ESTUDIANTIL" → Silla
        # ayuda a sugerir Silla para "SILLA TIPO TRINEO".
        for texto, valor in self.equivalencias[campo].items():
            if valor in base:
                base[valor].append(texto)
        return base

    def sugerencias(self, campo, texto):
        """Hasta tres valores parecidos, el más parecido primero:
        [(valor, puntaje, parecido)]. `puntaje` ordena; `parecido` es solo la
        semejanza de la escritura y decide si se deja ya elegida."""
        n = normalizar(texto)
        palabras = _palabras(texto)
        puntajes = {}
        for valor, nombres in self._nombres(campo).items():
            mejor = parecido = 0
            for nombre in nombres:
                nn = normalizar(nombre)
                p = difflib.SequenceMatcher(None, n, nn).ratio()
                parecido = max(parecido, p)
                pn = _palabras(nombre)
                if campo == Equivalencia.RESGUARDANTE:
                    comunes = set(palabras) & set(pn)
                    p = max(p, len(comunes) / max(len(set(palabras) | set(pn)), 1))
                elif pn and palabras:
                    # Mismo sustantivo al inicio ("BUTACA CLASS E" ~ Butaca)
                    # o el nombre completo dentro del texto ("MESA DE TRABAJO").
                    if pn[0] == palabras[0] or (len(pn[0]) > 4 and palabras[0].startswith(pn[0][:-1])):
                        p = max(p, 0.8 if len(pn) == 1 else 0.7)
                    if re.search(r'\b%s\b' % re.escape(nn), n):
                        p = max(p, 0.9)
                mejor = max(mejor, p)
            if mejor >= UMBRAL_SUGERENCIA:
                puntajes[valor] = (mejor, parecido)
        orden = sorted(puntajes.items(), key=lambda x: (-x[1][0], -x[1][1]))
        return [(valor, p, parecido) for valor, (p, parecido) in orden[:MAX_SUGERENCIAS]]


# ------------------------------------------------------------------ guardar

def _crear_catalogo(usuario, campo, nuevo, resolutor):
    """Crea la ubicación o el tipo de artículo que pidió el Administrador,
    con el mismo serializador (y la misma bitácora) que Catálogos."""
    from catalogos.serializers import TipoArticuloSerializer, UbicacionSerializer
    nombre = str(nuevo.get('nombre') or '').strip()
    if campo == Equivalencia.UBICACION:
        existente = next((u for u in resolutor.ubicaciones.values()
                          if normalizar(u.nombre) == normalizar(nombre)), None)
        if existente is not None:
            return existente.pk
        serializador, modulo = UbicacionSerializer(data={'nombre': nombre}), 'ubicaciones'
    elif campo == Equivalencia.TIPO_ARTICULO:
        categoria = nuevo.get('categoria')
        existente = next((t for t in resolutor.tipos.values()
                          if t.categoria_id == categoria and normalizar(t.nombre) == normalizar(nombre)),
                         None)
        if existente is not None:
            return existente.pk
        serializador = TipoArticuloSerializer(data={'nombre': nombre, 'categoria': categoria})
        modulo = 'tipos_articulo'
    else:
        raise ValidationError({'nuevo': 'Solo se pueden crear ubicaciones y tipos de artículo.'})
    if not serializador.is_valid():
        errores = serializador.errors
        mensaje = next(iter(errores.values()))
        raise ValidationError({'nuevo': '%s "%s": %s' % (
            NOMBRE_CAMPO[campo], nombre, mensaje[0] if isinstance(mensaje, list) else mensaje)})
    instancia = serializador.save()
    registrar(usuario, modulo, 'INSERT', instancia, nuevo=datos_de(instancia),
              motivo='Creado desde la carga masiva')
    if campo == Equivalencia.UBICACION:
        resolutor.ubicaciones[instancia.pk] = instancia
    else:
        resolutor.tipos[instancia.pk] = instancia
    return instancia.pk


def _valor_valido(resolutor, campo, valor):
    destino = {
        Equivalencia.TIPO_ARTICULO: resolutor.tipos, Equivalencia.UBICACION: resolutor.ubicaciones,
        Equivalencia.RESGUARDANTE: resolutor.personal, Equivalencia.ESTADO_OPERATIVO: resolutor.estados,
    }[campo]
    objeto = destino.get(str(valor))
    if objeto is None or not getattr(objeto, 'activo', True):
        return False
    return not (campo == Equivalencia.ESTADO_OPERATIVO and objeto.pk == 'NOLOC')


def guardar(usuario, entradas):
    """Guarda las equivalencias que confirmó el Administrador, todas o ninguna.

    Cada entrada: {campo, texto, valor} o {campo, texto, nuevo: {nombre, categoria?}}.
    Devuelve [{campo, texto, valor, num, creado}]."""
    if not isinstance(entradas, list) or not entradas:
        raise ValidationError({'equivalencias': 'Indique al menos una equivalencia.'})
    resultado = []
    with transaction.atomic():
        resolutor = Resolutor()
        for i, entrada in enumerate(entradas, start=1):
            if not isinstance(entrada, dict):
                raise ValidationError({'equivalencias': 'Entrada %d no válida.' % i})
            campo = entrada.get('campo')
            texto = re.sub(r'\s+', ' ', str(entrada.get('texto') or '')).strip()
            if campo not in NOMBRE_CAMPO:
                raise ValidationError({'campo': 'Campo no válido en la entrada %d.' % i})
            if not texto or len(texto) > 150:
                raise ValidationError({'texto': 'Texto vacío o de más de 150 caracteres (entrada %d).' % i})
            creado = False
            if entrada.get('nuevo'):
                valor = _crear_catalogo(usuario, campo, entrada['nuevo'], resolutor)
                creado = True
            else:
                valor = str(entrada.get('valor') or '').strip()
                if not _valor_valido(resolutor, campo, valor):
                    raise ValidationError({'valor': 'El valor elegido para "%s" no existe o está '
                                                    'desactivado.' % texto})
            normalizado = normalizar(texto)
            existente = Equivalencia.objects.select_for_update().filter(
                campo=campo, texto_normalizado=normalizado).first()
            if existente is None:
                eq = Equivalencia.objects.create(campo=campo, texto=texto, texto_normalizado=normalizado,
                                                 valor=valor, usuario=usuario)
                registrar(usuario, 'equivalencias', 'INSERT', eq, nuevo=datos_de(eq),
                          motivo='Carga masiva')
            else:
                anterior = datos_de(existente)
                existente.valor, existente.activo = valor, True
                existente.save(update_fields=['valor', 'activo'])
                eq = existente
                if anterior != datos_de(eq):
                    registrar(usuario, 'equivalencias', 'UPDATE', eq, anterior=anterior,
                              nuevo=datos_de(eq), motivo='Carga masiva')
            resolutor.equivalencias[campo][normalizado] = valor
            resultado.append({'campo': campo, 'texto': texto, 'valor': valor, 'num': eq.num,
                              'creado': creado})
    return resultado
