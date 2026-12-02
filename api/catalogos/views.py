from django.db.models import Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from api.permisos import SoloAdministrador

from auditoria.mixins import BitacoraMixin
from catalogos import serializers as s
from catalogos.models import (
    Categoria, Equivalencia, EstadoOperativo, EstadoRegistro, Origen, TipoArticulo,
    TipoMovimiento, Ubicacion)


def _filtro_activo(consulta, params):
    if params.get('activo') in ('true', 'false'):
        consulta = consulta.filter(activo=params['activo'] == 'true')
    return consulta


class CategoriaViewSet(BitacoraMixin, viewsets.ModelViewSet):
    modulo = 'categorias'
    serializer_class = s.CategoriaSerializer

    def get_queryset(self):
        return _filtro_activo(Categoria.objects.all(), self.request.query_params)


class TipoArticuloViewSet(BitacoraMixin, viewsets.ModelViewSet):
    modulo = 'tipos_articulo'
    serializer_class = s.TipoArticuloSerializer

    def get_queryset(self):
        consulta = TipoArticulo.objects.select_related('categoria')
        if self.request.query_params.get('categoria'):
            consulta = consulta.filter(categoria_id=self.request.query_params['categoria'])
        return _filtro_activo(consulta, self.request.query_params)


class UbicacionViewSet(BitacoraMixin, viewsets.ModelViewSet):
    modulo = 'ubicaciones'
    serializer_class = s.UbicacionSerializer

    def get_queryset(self):
        return _filtro_activo(
            Ubicacion.objects.select_related('responsable'), self.request.query_params)


class _SoloLectura(viewsets.ReadOnlyModelViewSet):
    pagination_class = None


class OrigenViewSet(_SoloLectura):
    queryset = Origen.objects.all()
    serializer_class = s.OrigenSerializer


class EstadoOperativoViewSet(_SoloLectura):
    queryset = EstadoOperativo.objects.all()
    serializer_class = s.EstadoOperativoSerializer


class EstadoRegistroViewSet(_SoloLectura):
    queryset = EstadoRegistro.objects.all()
    serializer_class = s.EstadoRegistroSerializer


class TipoMovimientoViewSet(_SoloLectura):
    queryset = TipoMovimiento.objects.all()
    serializer_class = s.TipoMovimientoSerializer


class EquivalenciaViewSet(BitacoraMixin, viewsets.ModelViewSet):
    """Equivalencias de la carga masiva (DEC-028). Solo el Administrador.
    Filtros: ?campo=ubicacion, ?q=texto, ?activo=true|false. Sin DELETE: se desactiva."""

    modulo = 'equivalencias'
    serializer_class = s.EquivalenciaSerializer
    permission_classes = [SoloAdministrador]

    def get_queryset(self):
        consulta = Equivalencia.objects.select_related('usuario')
        params = self.request.query_params
        if params.get('campo'):
            consulta = consulta.filter(campo=params['campo'])
        if params.get('q'):
            consulta = consulta.filter(Q(texto__icontains=params['q']) | Q(valor__icontains=params['q']))
        return _filtro_activo(consulta, params)

    @action(detail=False, methods=['get'])
    def opciones(self, request):
        """GET /equivalencias/opciones/?campo=ubicacion → valores activos que se pueden elegir."""
        from catalogos.equivalencias import Resolutor
        campo = request.query_params.get('campo')
        if campo not in dict(Equivalencia.CAMPOS):
            raise ValidationError({'campo': 'Campo no válido.'})
        return Response(Resolutor().opciones(campo))
