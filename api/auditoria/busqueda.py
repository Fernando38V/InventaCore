"""Búsqueda por nombre en la bitácora (DEC-025).

La bitácora guarda códigos e ids ("UBI-OFI", "resguardante": 1). Para que
buscar "Beto" o "Laboratorio" encuentre los registros, la palabra se traduce
primero a los códigos e ids que la contienen en su nombre y se buscan esos
valores dentro de lo guardado. Lo guardado no cambia.
"""


from django.db.models import Q

from articulos.models import Articulo
from catalogos.models import (Categoria, EstadoOperativo, EstadoRegistro, Origen,
                              TipoArticulo, TipoMovimiento, Ubicacion)
from personal.models import Departamento, Personal
from usuarios.models import Rol, Usuario

# Si una palabra es tan común que coincide con demasiados registros, no se
# traduce (la búsqueda normal sigue funcionando).
LIMITE = 100

CATALOGOS = (Categoria, TipoArticulo, Origen, EstadoOperativo, EstadoRegistro,
             TipoMovimiento, Ubicacion, Departamento, Rol)

# Campos guardados como número que apuntan a un empleado, usuario o artículo.
CAMPOS_PERSONAL = ('resguardante', 'resguardante_anterior', 'resguardante_nuevo',
                   'responsable', 'personal')
CAMPOS_USUARIO = ('usuario', 'usuario_emisor')
CAMPOS_ARTICULO = ('articulo',)


def _lista(consulta):
    valores = list(consulta.values_list('pk', flat=True)[:LIMITE + 1])
    return [] if len(valores) > LIMITE else valores


def _en_valores(campos, ids):
    """Q para `"campo": id` (o `"campo_id": id`) en los valores guardados."""
    if not ids:
        return Q(pk__in=[])
    patron = r'"(%s)(_id)?": (%s)[,}]' % ('|'.join(campos), '|'.join(str(int(i)) for i in ids))
    return Q(valor_anterior__regex=patron) | Q(valor_nuevo__regex=patron)


def _registro(tabla, ids):
    if not ids:
        return Q(pk__in=[])
    return Q(tabla_afectada=tabla, registro_id__in=[str(i) for i in ids])


def por_nombre(palabra):
    palabra = palabra.strip()
    if len(palabra) < 2:
        return Q(pk__in=[])
    q = Q(pk__in=[])

    for modelo in CATALOGOS:
        for codigo in _lista(modelo.objects.filter(nombre__icontains=palabra)):
            texto = '"%s"' % codigo
            q |= Q(valor_anterior__icontains=texto) | Q(valor_nuevo__icontains=texto)

    empleados = _lista(Personal.objects.filter(
        Q(nombre_pila__icontains=palabra) | Q(primer_apellido__icontains=palabra)
        | Q(segundo_apellido__icontains=palabra) | Q(numero_empleado__iexact=palabra)))
    q |= _en_valores(CAMPOS_PERSONAL, empleados) | _registro('personal', empleados)

    usuarios = _lista(Usuario.objects.filter(
        Q(username__icontains=palabra) | Q(personal__nombre_pila__icontains=palabra)
        | Q(personal__primer_apellido__icontains=palabra)
        | Q(personal__segundo_apellido__icontains=palabra)))
    q |= _en_valores(CAMPOS_USUARIO, usuarios) | _registro('usuario', usuarios)
    q |= Q(usuario_id__in=usuarios) if usuarios else Q(pk__in=[])

    articulos = _lista(Articulo.objects.filter(tipo_articulo__nombre__icontains=palabra))
    q |= _en_valores(CAMPOS_ARTICULO, articulos) | _registro('articulo', articulos)
    return q



