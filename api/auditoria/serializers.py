"""Salida de la bitácora (RF-21): una fila por acción registrada."""
import json

from rest_framework import serializers

from auditoria.legible import Traductor
from auditoria.models import Bitacora


def _como_json(texto):
    """Los valores se guardan como texto JSON; se devuelven ya convertidos.
    Si alguno no es JSON válido se devuelve tal cual, sin fallar."""
    if texto is None:
        return None
    try:
        return json.loads(texto)
    except ValueError:
        return texto


class BitacoraLista(serializers.ListSerializer):
    """Traduce los valores de toda la página de una vez (una consulta por tabla)."""

    def to_representation(self, data):
        filas = list(data.all() if hasattr(data, 'all') else data)
        self._context['traductor'] = Traductor(filas)
        return super().to_representation(filas)


class BitacoraSerializer(serializers.ModelSerializer):
    usuario = serializers.SerializerMethodField()
    accion_nombre = serializers.CharField(source='get_accion_display', read_only=True)
    valor_anterior = serializers.SerializerMethodField()
    valor_nuevo = serializers.SerializerMethodField()
    registro_texto = serializers.SerializerMethodField()
    valor_anterior_legible = serializers.SerializerMethodField()
    valor_nuevo_legible = serializers.SerializerMethodField()

    class Meta:
        model = Bitacora
        list_serializer_class = BitacoraLista
        fields = ['num', 'fecha_hora', 'usuario', 'modulo', 'accion', 'accion_nombre',
                  'tabla_afectada', 'registro_id', 'registro_texto', 'motivo',
                  'valor_anterior', 'valor_nuevo',
                  'valor_anterior_legible', 'valor_nuevo_legible']
        read_only_fields = fields

    def _traductor(self, b):
        # En una lista lo arma BitacoraLista; en el detalle de un solo registro, aquí.
        if 'traductor' not in self.context:
            self.context['traductor'] = Traductor([b])
        return self.context['traductor']

    def get_registro_texto(self, b):
        return self._traductor(b).registro(b)

    def get_valor_anterior_legible(self, b):
        return self._traductor(b).valores(b, b.valor_anterior)

    def get_valor_nuevo_legible(self, b):
        return self._traductor(b).valores(b, b.valor_nuevo)

    @staticmethod
    def optimizar(consulta):
        return consulta.select_related('usuario__personal')

    def get_usuario(self, b):
        u = b.usuario
        return {'num': u.pk, 'username': u.username, 'nombre': u.personal.nombre_completo}

    def get_valor_anterior(self, b):
        return _como_json(b.valor_anterior)

    def get_valor_nuevo(self, b):
        return _como_json(b.valor_nuevo)
