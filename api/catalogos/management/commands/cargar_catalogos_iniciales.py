"""Carga los catálogos base del CONALEP Tijuana II (categorías, tipos,
ubicaciones y equivalencias de la carga masiva, DEC-028) desde los CSV de
catalogos/datos/. Es idempotente: lo que ya
existe (mismo nombre) se omite, y nunca modifica ni desactiva registros.
Los códigos los genera el sistema (DEC-015).

Uso:  python manage.py cargar_catalogos_iniciales [--simular]
"""
import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalogos.codigos import siguiente_codigo
from catalogos.equivalencias import normalizar
from catalogos.models import Categoria, Equivalencia, EstadoOperativo, TipoArticulo, Ubicacion

DATOS = Path(__file__).resolve().parents[2] / 'datos'


def _leer(nombre):
    ruta = DATOS / nombre
    if not ruta.exists():
        raise CommandError('Falta el archivo %s' % ruta)
    with open(ruta, newline='', encoding='utf-8-sig') as f:
        return [{k: (v or '').strip() for k, v in fila.items()} for fila in csv.DictReader(f)]


class Command(BaseCommand):
    help = ('Carga categorías, tipos de artículo, ubicaciones y equivalencias iniciales '
            '(idempotente).')

    def add_arguments(self, parser):
        parser.add_argument('--simular', action='store_true',
                            help='Muestra qué se crearía y deshace todo al final.')

    def handle(self, *args, **opciones):
        resumen = {}
        with transaction.atomic():
            creadas = existentes = 0
            categorias = {}
            for f in _leer('categorias.csv'):
                obj = Categoria.objects.filter(nombre__iexact=f['nombre']).first()
                if obj:
                    existentes += 1
                else:
                    obj = Categoria.objects.create(
                        codigo=siguiente_codigo(Categoria, 'CAT'), nombre=f['nombre'])
                    creadas += 1
                categorias[f['nombre']] = obj
            resumen['Categorías'] = (creadas, existentes)

            creadas = existentes = 0
            for f in _leer('tipos_articulo.csv'):
                cat = categorias.get(f['categoria']) or \
                    Categoria.objects.filter(nombre__iexact=f['categoria']).first()
                if not cat:
                    raise CommandError('Categoría inexistente: %s' % f['categoria'])
                if TipoArticulo.objects.filter(categoria=cat, nombre__iexact=f['nombre']).exists():
                    existentes += 1
                else:
                    TipoArticulo.objects.create(
                        codigo=siguiente_codigo(TipoArticulo, 'TIP'),
                        nombre=f['nombre'], categoria=cat)
                    creadas += 1
            resumen['Tipos de artículo'] = (creadas, existentes)

            creadas = existentes = 0
            for f in _leer('ubicaciones.csv'):
                if Ubicacion.objects.filter(nombre__iexact=f['nombre']).exists():
                    existentes += 1
                else:
                    Ubicacion.objects.create(
                        codigo=siguiente_codigo(Ubicacion, 'UBI'), nombre=f['nombre'])
                    creadas += 1
            resumen['Ubicaciones'] = (creadas, existentes)

            creadas, existentes, sin_destino = self._equivalencias()
            resumen['Equivalencias'] = (creadas, existentes)

            if opciones['simular']:
                transaction.set_rollback(True)

        for nombre, (c, e) in resumen.items():
            self.stdout.write('%s: %d creadas, %d ya existían' % (nombre, c, e))
        for texto in sin_destino:
            self.stdout.write(self.style.WARNING('Equivalencia omitida (no existe el destino): ' + texto))
        if opciones['simular']:
            self.stdout.write(self.style.WARNING('Simulación: no se guardó nada.'))

    def _equivalencias(self):
        """Textos del inventario de la Contadora y el valor del catálogo que les
        corresponde. El destino va por nombre (los códigos cambian en cada
        instalación); en tipos, "Categoría|Tipo". Nunca cambia una que ya existe."""
        creadas = existentes = 0
        sin_destino = []
        for f in _leer('equivalencias_iniciales.csv'):
            campo, texto, destino = f['campo'], f['texto'], f['valor']
            if campo == Equivalencia.TIPO_ARTICULO:
                categoria, _, nombre = destino.partition('|')
                obj = TipoArticulo.objects.filter(categoria__nombre__iexact=categoria,
                                                  nombre__iexact=nombre).first()
            elif campo == Equivalencia.UBICACION:
                obj = Ubicacion.objects.filter(nombre__iexact=destino).first()
            elif campo == Equivalencia.ESTADO_OPERATIVO:
                obj = EstadoOperativo.objects.filter(nombre__iexact=destino).first()
            else:
                raise CommandError('Campo no válido en equivalencias_iniciales.csv: %s' % campo)
            if obj is None:
                sin_destino.append('%s "%s" → %s' % (campo, texto, destino))
                continue
            _, creada = Equivalencia.objects.get_or_create(
                campo=campo, texto_normalizado=normalizar(texto),
                defaults={'texto': texto, 'valor': obj.pk})
            if creada:
                creadas += 1
            else:
                existentes += 1
        return creadas, existentes, sin_destino
