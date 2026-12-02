from rest_framework import serializers

from catalogos.models import (
    Categoria, Equivalencia, EstadoOperativo, EstadoRegistro, Origen, TipoArticulo,
    TipoMovimiento, Ubicacion)
from catalogos.codigos import CodigoAutomatico

UBICACION_NO_LOCALIZADO = 'UBI-NOLOC'


class CategoriaSerializer(CodigoAutomatico, serializers.ModelSerializer):
    prefijo_codigo = 'CAT'

    class Meta:
        model = Categoria
        fields = ['codigo', 'nombre', 'descripcion', 'activo']


class TipoArticuloSerializer(CodigoAutomatico, serializers.ModelSerializer):
    prefijo_codigo = 'TIP'

    categoria_nombre = serializers.CharField(source='categoria.nombre', read_only=True)

    class Meta:
        model = TipoArticulo
        fields = ['codigo', 'nombre', 'descripcion', 'categoria', 'categoria_nombre', 'activo']

    def validate_categoria(self, categoria):
        if self.instance is not None and categoria.pk != self.instance.categoria_id:
            if self.instance.articulos.exists():
                raise serializers.ValidationError(
                    'No se puede cambiar de categoría: ya hay artículos de este tipo.')
        if not categoria.activo and self.instance is None:
            raise serializers.ValidationError('La categoría está desactivada.')
        return categoria

    def validate(self, datos):
        # El modelo ya prohíbe repetir (categoría, nombre); se valida aquí para
        # responder 400 con mensaje en vez de un 500 por IntegrityError.
        categoria = datos.get('categoria', getattr(self.instance, 'categoria', None))
        nombre = datos.get('nombre', getattr(self.instance, 'nombre', None))
        if categoria is not None and nombre is not None:
            repetidos = TipoArticulo.objects.filter(categoria=categoria, nombre=nombre)
            if self.instance is not None:
                repetidos = repetidos.exclude(pk=self.instance.pk)
            if repetidos.exists():
                raise serializers.ValidationError(
                    {'nombre': 'Ya existe un tipo de artículo con ese nombre en esta categoría.'})
        return datos


class UbicacionSerializer(CodigoAutomatico, serializers.ModelSerializer):
    prefijo_codigo = 'UBI'

    responsable_nombre = serializers.CharField(
        source='responsable.nombre_completo', read_only=True, default=None)

    class Meta:
        model = Ubicacion
        fields = ['codigo', 'nombre', 'descripcion', 'responsable',
                  'responsable_nombre', 'activo']

    def validate(self, datos):
        # UBI-NOLOC es del sistema: no se renombra ni se desactiva.
        if self.instance is not None and self.instance.pk == UBICACION_NO_LOCALIZADO:
            if datos.get('activo') is False:
                raise serializers.ValidationError(
                    {'activo': 'La ubicación de no localizados no se puede desactivar.'})
            if 'nombre' in datos and datos['nombre'] != self.instance.nombre:
                raise serializers.ValidationError(
                    {'nombre': 'La ubicación de no localizados no se puede renombrar.'})
        return datos

    def validate_responsable(self, personal):
        if personal is not None and not personal.activo:
            raise serializers.ValidationError('El empleado está dado de baja.')
        return personal


class CatalogoSimpleSerializer(serializers.ModelSerializer):
    """Catálogos fijos de solo lectura: origen, estados y tipos de movimiento."""

    class Meta:
        fields = ['codigo', 'nombre']


def _simple(modelo):
    class _S(CatalogoSimpleSerializer):
        class Meta(CatalogoSimpleSerializer.Meta):
            model = modelo
    return _S


OrigenSerializer = _simple(Origen)
EstadoOperativoSerializer = _simple(EstadoOperativo)
EstadoRegistroSerializer = _simple(EstadoRegistro)
TipoMovimientoSerializer = _simple(TipoMovimiento)


class EquivalenciaSerializer(serializers.ModelSerializer):
    """Equivalencias de la carga masiva (DEC-028). Al crear se indican campo,
    texto y valor; después solo se cambian `valor` y `activo`."""

    campo_nombre = serializers.CharField(source='get_campo_display', read_only=True)
    valor_etiqueta = serializers.SerializerMethodField()
    usuario_nombre = serializers.CharField(source='usuario.username', read_only=True, default=None)

    class Meta:
        model = Equivalencia
        fields = ['num', 'campo', 'campo_nombre', 'texto', 'valor', 'valor_etiqueta', 'activo',
                  'fecha_registro', 'usuario_nombre']
        read_only_fields = ['num', 'fecha_registro']

    def get_valor_etiqueta(self, obj):
        destinos = self.context.setdefault('_destinos', {})
        if obj.campo not in destinos:
            destinos[obj.campo] = {o['valor']: o['etiqueta'] for o in _opciones_todas(obj.campo)}
        return destinos[obj.campo].get(obj.valor)

    def validate(self, datos):
        from catalogos.equivalencias import Resolutor, _valor_valido, normalizar
        if self.instance is not None:
            for campo in ('campo', 'texto'):
                if campo in datos and datos[campo] != getattr(self.instance, campo):
                    raise serializers.ValidationError(
                        {campo: 'No se cambia: desactive esta equivalencia y cree otra.'})
        campo = datos.get('campo', getattr(self.instance, 'campo', None))
        valor = datos.get('valor', getattr(self.instance, 'valor', None))
        if 'valor' in datos and not _valor_valido(Resolutor(), campo, valor):
            raise serializers.ValidationError({'valor': 'Ese valor no existe o está desactivado.'})
        if self.instance is None:
            texto = ' '.join(str(datos.get('texto') or '').split())
            datos['texto'] = texto
            datos['texto_normalizado'] = normalizar(texto)
            if Equivalencia.objects.filter(campo=campo, texto_normalizado=datos['texto_normalizado']).exists():
                raise serializers.ValidationError({'texto': 'Ese texto ya tiene una equivalencia.'})
        return datos

    def create(self, datos):
        datos['usuario'] = self.context['request'].user
        return super().create(datos)


def _opciones_todas(campo):
    """Etiqueta de cada valor posible, también desactivados (para mostrar)."""
    from catalogos.equivalencias import etiqueta_personal, etiqueta_tipo, etiqueta_ubicacion
    from personal.models import Personal
    if campo == Equivalencia.TIPO_ARTICULO:
        return [{'valor': t.pk, 'etiqueta': etiqueta_tipo(t)}
                for t in TipoArticulo.objects.select_related('categoria')]
    if campo == Equivalencia.UBICACION:
        return [{'valor': u.pk, 'etiqueta': etiqueta_ubicacion(u)} for u in Ubicacion.objects.all()]
    if campo == Equivalencia.RESGUARDANTE:
        return [{'valor': str(p.pk), 'etiqueta': etiqueta_personal(p)} for p in Personal.objects.all()]
    return [{'valor': e.pk, 'etiqueta': e.nombre} for e in EstadoOperativo.objects.all()]
