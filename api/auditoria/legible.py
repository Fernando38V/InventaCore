"""Valores de la bitácora en forma legible (solo al mostrar; lo guardado no cambia).

La bitácora guarda las llaves foráneas tal como están en la base: el número del
empleado (1), el código de un catálogo (TIP-001, UBI-OFI), el folio de un
movimiento. Aquí se traducen a texto para quien lee la bitácora, con el código
entre paréntesis. Si un registro ya no se encuentra, se deja el valor original.

Una sola pasada por página: se juntan los valores de todas las filas y se
consulta cada tabla una vez, sin importar cuántas filas haya.
"""
import json
from collections import defaultdict

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist, ValidationError


def _modelos_por_tabla():
    return {m._meta.db_table: m for m in apps.get_models()}


def _como_dict(texto):
    if not texto:
        return None
    try:
        valor = json.loads(texto)
    except ValueError:
        return None
    return valor if isinstance(valor, dict) else None


def _modelo_relacionado(modelo, campo):
    """Modelo al que apunta `campo` si es una llave foránea; si no, None.
    Acepta el nombre con o sin el sufijo `_id`."""
    for nombre in (campo, campo[:-3] if campo.endswith('_id') else None):
        if not nombre:
            continue
        try:
            f = modelo._meta.get_field(nombre)
        except FieldDoesNotExist:
            continue
        if f.concrete and f.is_relation and (f.many_to_one or f.one_to_one):
            return f.related_model
    return None


def _pk_valido(modelo, valor):
    try:
        return modelo._meta.pk.to_python(valor)
    except (ValidationError, TypeError, ValueError):
        return None


def texto_de(obj):
    """Cómo se nombra un registro al leer la bitácora."""
    nombre = obj.__class__.__name__
    if nombre == 'Personal':
        return '%s (%s)' % (obj.nombre_completo, obj.numero_empleado)
    if nombre == 'Usuario':
        return '%s (%s)' % (obj.personal.nombre_completo, obj.username)
    if nombre == 'Articulo':
        return '%s (%s)' % (obj.tipo_articulo.nombre, obj.identificador)
    if nombre == 'Equivalencia':
        return '"%s" (%s)' % (obj.texto, obj.get_campo_display())
    if hasattr(obj, 'folio'):
        return obj.folio
    if hasattr(obj, 'nombre'):
        return '%s (%s)' % (obj.nombre, obj.pk)
    return str(obj)


def _optimizar(modelo):
    consulta = modelo._default_manager.all()
    nombre = modelo.__name__
    if nombre == 'Usuario':
        return consulta.select_related('personal')
    if nombre == 'Articulo':
        return consulta.select_related('tipo_articulo')
    return consulta


class Traductor:
    """Traduce los valores de un conjunto de filas de la bitácora."""

    def __init__(self, filas):
        self._tablas = _modelos_por_tabla()
        self._textos = {}
        pendientes = defaultdict(set)
        for b in filas:
            modelo = self._tablas.get(b.tabla_afectada)
            if modelo is None:
                continue
            pk = _pk_valido(modelo, b.registro_id)
            if pk is not None:
                pendientes[modelo].add(pk)
            for texto in (b.valor_anterior, b.valor_nuevo):
                for campo, valor in (_como_dict(texto) or {}).items():
                    destino = _modelo_relacionado(modelo, campo)
                    pk = _pk_valido(destino, valor) if destino and valor is not None else None
                    if pk is not None:
                        pendientes[destino].add(pk)
        for modelo, pks in pendientes.items():
            for obj in _optimizar(modelo).filter(pk__in=pks):
                self._textos[(modelo, str(obj.pk))] = texto_de(obj)

    def _texto(self, modelo, valor):
        return self._textos.get((modelo, str(_pk_valido(modelo, valor))), str(valor))

    def registro(self, fila):
        """Nombre del registro afectado (artículo, usuario…), o None si no se encuentra."""
        modelo = self._tablas.get(fila.tabla_afectada)
        if modelo is None:
            return None
        return self._textos.get((modelo, str(_pk_valido(modelo, fila.registro_id))))

    def valores(self, fila, texto):
        """Los valores guardados con las llaves foráneas ya traducidas, o None."""
        valores = _como_dict(texto)
        if valores is None:
            return None
        modelo = self._tablas.get(fila.tabla_afectada)
        resultado = {}
        for campo, valor in valores.items():
            destino = _modelo_relacionado(modelo, campo) if modelo else None
            if fila.tabla_afectada == 'articulo' and campo == 'foto':
                resultado[campo] = 'Sin foto' if valor is None else 'Con foto (huella %s)' % valor
            elif destino is not None and valor is not None:
                resultado[campo] = self._texto(destino, valor)
            else:
                resultado[campo] = valor
        return resultado
