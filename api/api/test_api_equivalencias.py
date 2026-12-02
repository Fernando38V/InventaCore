"""Equivalencias de la carga masiva (DEC-028)."""
import json
from io import StringIO

from django.core.management import call_command

from api.test_api_carga_masiva import CargaBase, fila, libro
from articulos.models import Articulo
from auditoria.models import Bitacora
from catalogos.equivalencias import COLOR_SIN_ESPECIFICAR, normalizar
from catalogos.models import Categoria, Equivalencia, TipoArticulo, Ubicacion
from personal.models import Personal


class EquivalenciaBase(CargaBase):
    def setUp(self):
        super().setUp()
        Ubicacion.objects.create(codigo='UBI-029', nombre='Bodega de canchas')
        Ubicacion.objects.create(codigo='UBI-036', nombre='Caja')
        Categoria.objects.create(codigo='CAT-002', nombre='Mobiliario')
        TipoArticulo.objects.create(codigo='TIP-002', nombre='Silla', categoria_id='CAT-002')

    def guardar(self, *entradas, cliente=None):
        return (cliente or self.c).post('/api/carga-masiva/equivalencias/',
                                        {'equivalencias': list(entradas)}, format='json')

    def pendiente(self, datos, campo, texto):
        return next(p for p in datos['pendientes']
                    if p['campo'] == campo and normalizar(p['texto']) == normalizar(texto))


class PendientesTests(EquivalenciaBase):
    def test_los_textos_sin_reconocer_se_preguntan_una_vez_con_sugerencias(self):
        r = self.validar([
            fila(ubicacion='BODEGA CANCHAS'),
            fila(identificador='M-2', num_serie='S2', ubicacion='bodega  canchas', hoja='Enseres'),
            fila(identificador='M-3', num_serie='S3', ubicacion='EN SU CAJA'),
            fila(identificador='M-4', num_serie='S4', categoria=None, tipo_articulo='SILLA TIPO TRINEO'),
        ])
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['validas'], 0)
        self.assertEqual(len(r.data['pendientes']), 3)
        bodega = self.pendiente(r.data, 'ubicacion', 'BODEGA CANCHAS')
        self.assertEqual((bodega['filas'], bodega['hojas']), (2, ['Activos', 'Enseres']))
        self.assertEqual(bodega['campo_nombre'], 'Ubicación')
        # Muy parecida: ya va elegida. "EN SU CAJA" se parece a Caja, pero no se elige sola.
        self.assertEqual(bodega['elegida'], 'UBI-029')
        caja = self.pendiente(r.data, 'ubicacion', 'EN SU CAJA')
        self.assertIsNone(caja['elegida'])
        self.assertEqual(caja['sugerencias'][0]['valor'], 'UBI-036')
        silla = self.pendiente(r.data, 'tipo_articulo', 'SILLA TIPO TRINEO')
        self.assertEqual(silla['sugerencias'][0]['etiqueta'], 'Mobiliario › Silla')
        self.assertTrue(silla['puede_crear'])
        self.assertIn('Indique su equivalencia', r.data['filas'][0]['errores']['ubicacion'])
        opciones = r.data['opciones_equivalencias']
        self.assertIn({'valor': 'UBI-029', 'etiqueta': 'UBI-029 · Bodega de canchas'}, opciones['ubicacion'])
        self.assertIn({'valor': 'CAT-002', 'etiqueta': 'Mobiliario'}, opciones['categorias'])
        self.assertNotIn('resguardante', opciones)

    def test_sin_pendientes_no_hay_opciones(self):
        r = self.validar([fila()])
        self.assertEqual((r.data['pendientes'], r.data['opciones_equivalencias']), ([], {}))

    def test_resguardante_con_nombre_mal_escrito_se_sugiere(self):
        Personal.objects.create(numero_empleado='E777', nombre_pila='Thania', primer_apellido='Meza',
                                segundo_apellido='Domínguez', puesto='Docente', departamento_id='DEP-INF')
        r = self.validar([fila(resguardante='MEZA DOMIGUEZ THANIA')])
        p = self.pendiente(r.data, 'resguardante', 'MEZA DOMIGUEZ THANIA')
        self.assertEqual(p['sugerencias'][0]['etiqueta'], 'E777 · Thania Meza Domínguez')
        self.assertFalse(p['puede_crear'])   # el personal no se crea desde la carga

    def test_nombre_repetido_de_dos_empleados_no_se_adivina(self):
        for numero in ('E801', 'E802'):
            Personal.objects.create(numero_empleado=numero, nombre_pila='Luis', primer_apellido='Paz',
                                    puesto='Docente', departamento_id='DEP-INF')
        r = self.validar([fila(resguardante='PAZ LUIS')])
        self.assertIn('resguardante', r.data['filas'][0]['errores'])
        self.assertEqual(len(r.data['pendientes']), 1)


class ReconocimientoTests(EquivalenciaBase):
    def test_lo_guardado_se_reconoce_en_la_siguiente_carga(self):
        contenido = libro([fila(ubicacion='BODEGA CANCHAS', estado_operativo='Útil')])
        self.assertEqual(self.subir(contenido).data['validas'], 0)
        r = self.guardar({'campo': 'ubicacion', 'texto': 'BODEGA CANCHAS', 'valor': 'UBI-029'})
        self.assertEqual(r.status_code, 201, r.data)
        previa = self.subir(contenido).data
        self.assertEqual((previa['validas'], previa['pendientes']), (1, []))
        self.assertEqual(self.confirmar(contenido).status_code, 201)
        self.assertEqual(Articulo.objects.get().ubicacion_id, 'UBI-029')

    def test_aut_para_baja_es_obsoleto_desde_la_instalacion(self):
        self.assertTrue(Equivalencia.objects.filter(texto_normalizado='aut para baja', valor='OBS').exists())
        contenido = libro([fila(estado_operativo='AUT PARA BAJA')])
        self.assertEqual(self.subir(contenido).data['validas'], 1)
        self.confirmar(contenido)
        self.assertEqual(Articulo.objects.get().estado_operativo_id, 'OBS')

    def test_como_lo_pega_la_contadora_sin_tipo_ni_color_ni_descripcion(self):
        Equivalencia.objects.create(campo='tipo_articulo', texto='SILLA ESTUDIANTIL',
                                    texto_normalizado='silla estudiantil', valor='TIP-002')
        contenido = libro([
            # Su "NOMBRE DE LA CUENTA" en Categoría, su DESCRIPCIÓN en Tipo, sin color, descripción "-".
            fila(categoria='OTROS EQUIPOS MENORES DIVERSOS', tipo_articulo='SILLA ESTUDIANTIL',
                 color=None, descripcion='-', marca='S/M', num_serie='SS'),
            # Su DESCRIPCIÓN pegada en Descripción, con el tipo vacío.
            fila(identificador='M-2', num_serie='S2', categoria=None, tipo_articulo=None,
                 descripcion='SILLA ESTUDIANTIL', color='BLANCA'),
        ])
        previa = self.subir(contenido).data
        self.assertEqual(previa['validas'], 2, [f['errores'] for f in previa['filas']])
        avisos = previa['filas'][0]['avisos']
        self.assertIn(COLOR_SIN_ESPECIFICAR, avisos['color'])
        self.assertNotIn('categoria', avisos)       # la categoría sale del tipo sin avisar
        self.assertNotIn('descripcion', avisos)
        self.assertIn('"BLANCA" se guardó como "Blanco"', previa['filas'][1]['avisos']['color'])
        self.assertEqual(self.confirmar(contenido).status_code, 201)
        a1, a2 = Articulo.objects.order_by('num')
        self.assertEqual((a1.tipo_articulo_id, a1.color, a1.descripcion, a1.num_serie, a1.marca),
                         ('TIP-002', COLOR_SIN_ESPECIFICAR, 'SILLA ESTUDIANTIL', None, None))
        self.assertEqual((a2.tipo_articulo_id, a2.color, a2.descripcion), ('TIP-002', 'Blanco', 'SILLA ESTUDIANTIL'))

    def test_colores_compuestos_se_unifican_con_la_lista(self):
        r = self.validar([fila(color='NEGRO-BEIGE'), fila(identificador='M-2', num_serie='S2', color='BLANCO NEGRO'),
                          fila(identificador='M-3', num_serie='S3', color='CAFÉ Y BLANCO'),
                          fila(identificador='M-4', num_serie='S4', color='HEARTY GOLD')])
        self.assertEqual([f['estado'] for f in r.data['filas']], ['valida'] * 4)
        self.assertIn('"Negro / Beige"', r.data['filas'][0]['avisos']['color'])
        self.assertIn('"Blanco / Negro"', r.data['filas'][1]['avisos']['color'])
        self.assertIn('"Café / Blanco"', r.data['filas'][2]['avisos']['color'])
        self.assertNotIn('color', r.data['filas'][3]['avisos'])   # otro color: se guarda como viene

    def test_costo_con_mas_de_dos_decimales_se_redondea(self):
        contenido = libro([fila(costo_adquisicion=331.4394), fila(identificador='M-2', num_serie='S2',
                                                                   costo_adquisicion=884.0015999999999)])
        previa = self.subir(contenido).data
        self.assertEqual(previa['validas'], 2)
        self.assertIn('331.44', previa['filas'][0]['avisos']['costo_adquisicion'])
        self.confirmar(contenido)
        self.assertEqual(sorted(str(a.costo_adquisicion) for a in Articulo.objects.all()), ['331.44', '884.00'])

    def test_equivalencia_desactivada_o_destino_desactivado_se_vuelve_a_preguntar(self):
        eq = Equivalencia.objects.create(campo='ubicacion', texto='BODEGA CANCHAS',
                                         texto_normalizado='bodega canchas', valor='UBI-029')
        contenido = libro([fila(ubicacion='BODEGA CANCHAS')])
        self.assertEqual(self.subir(contenido).data['validas'], 1)
        Ubicacion.objects.filter(pk='UBI-029').update(activo=False)
        self.assertEqual(len(self.subir(contenido).data['pendientes']), 1)
        Ubicacion.objects.filter(pk='UBI-029').update(activo=True)
        eq.activo = False
        eq.save()
        self.assertEqual(len(self.subir(contenido).data['pendientes']), 1)

    def test_la_categoria_del_sistema_sigue_mandando(self):
        Equivalencia.objects.create(campo='tipo_articulo', texto='SILLA ESTUDIANTIL',
                                    texto_normalizado='silla estudiantil', valor='TIP-002')
        r = self.validar([fila(categoria='EQUIPO DE CÓMPUTO', tipo_articulo='SILLA ESTUDIANTIL')])
        self.assertEqual(r.data['filas'][0]['errores'],
                         {'tipo_articulo': 'El tipo "SILLA ESTUDIANTIL" no pertenece a la categoría "EQUIPO DE CÓMPUTO".'})


class GuardarTests(EquivalenciaBase):
    def test_guarda_con_bitacora(self):
        r = self.guardar({'campo': 'ubicacion', 'texto': ' BODEGA  CANCHAS ', 'valor': 'UBI-029'},
                         {'campo': 'resguardante', 'texto': 'RUIZ SOTO BETO X', 'valor': str(self.beto.num)},
                         {'campo': 'estado_operativo', 'texto': 'INSERVIBLE', 'valor': 'OBS'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual([g['creado'] for g in r.data['guardadas']], [False, False, False])
        eq = Equivalencia.objects.get(campo='ubicacion')
        self.assertEqual((eq.texto, eq.texto_normalizado, eq.valor, eq.usuario), (
            'BODEGA CANCHAS', 'bodega canchas', 'UBI-029', self.admin))
        b = Bitacora.objects.filter(modulo='equivalencias', accion='INSERT')
        self.assertEqual(b.count(), 3)
        self.assertEqual(json.loads(b.get(registro_id=str(eq.num)).valor_nuevo)['valor'], 'UBI-029')

    def test_crea_la_ubicacion_o_el_tipo_nuevo(self):
        r = self.guardar({'campo': 'ubicacion', 'texto': 'ESCOLARES-CAMARAS',
                          'nuevo': {'nombre': 'Cuarto de cámaras'}},
                         {'campo': 'tipo_articulo', 'texto': 'PODIUM',
                          'nuevo': {'nombre': 'Podio', 'categoria': 'CAT-002'}})
        self.assertEqual(r.status_code, 201, r.data)
        ubi = Ubicacion.objects.get(nombre='Cuarto de cámaras')
        tipo = TipoArticulo.objects.get(nombre='Podio')
        self.assertTrue(ubi.codigo.startswith('UBI-'))
        self.assertEqual(tipo.categoria_id, 'CAT-002')
        self.assertEqual(Equivalencia.objects.get(texto='PODIUM').valor, tipo.pk)
        self.assertTrue(r.data['guardadas'][0]['creado'])
        creado = Bitacora.objects.get(modulo='ubicaciones', accion='INSERT', registro_id=ubi.pk)
        self.assertEqual(creado.motivo, 'Creado desde la carga masiva')
        self.assertTrue(Bitacora.objects.filter(modulo='tipos_articulo', registro_id=tipo.pk).exists())
        # Con el mismo nombre de una que ya existe, no se duplica: se usa la existente.
        r = self.guardar({'campo': 'ubicacion', 'texto': 'CAJA*', 'nuevo': {'nombre': 'caja'}})
        self.assertEqual(r.data['guardadas'][0]['valor'], 'UBI-036')

    def test_todo_o_nada(self):
        r = self.guardar({'campo': 'ubicacion', 'texto': 'BODEGA CANCHAS', 'valor': 'UBI-029'},
                         {'campo': 'ubicacion', 'texto': 'OTRA', 'nuevo': {'nombre': 'Nueva sala'}},
                         {'campo': 'ubicacion', 'texto': 'MAL', 'valor': 'UBI-NO-EXISTE'})
        self.assertEqual(r.status_code, 400)
        self.assertIn('no existe', str(r.data['valor']))
        self.assertFalse(Equivalencia.objects.filter(campo='ubicacion').exists())
        self.assertFalse(Ubicacion.objects.filter(nombre='Nueva sala').exists())
        self.assertFalse(Bitacora.objects.filter(modulo__in=['equivalencias', 'ubicaciones']).exists())

    def test_validaciones(self):
        casos = [
            {'campo': 'color', 'texto': 'X', 'valor': 'Negro'},
            {'campo': 'ubicacion', 'texto': '', 'valor': 'UBI-029'},
            {'campo': 'estado_operativo', 'texto': 'PERDIDO', 'valor': 'NOLOC'},   # no localizado no
            {'campo': 'resguardante', 'texto': 'X', 'nuevo': {'nombre': 'Alguien'}},
            {'campo': 'tipo_articulo', 'texto': 'X', 'nuevo': {'nombre': 'Algo', 'categoria': 'CAT-999'}},
        ]
        for caso in casos:
            self.assertEqual(self.guardar(caso).status_code, 400, caso)
        self.assertEqual(self.c.post('/api/carga-masiva/equivalencias/', {}, format='json').status_code, 400)
        self.assertFalse(Equivalencia.objects.exclude(campo='estado_operativo').exists())

    def test_volver_a_guardar_el_mismo_texto_lo_actualiza(self):
        self.guardar({'campo': 'ubicacion', 'texto': 'CAJA CHICA', 'valor': 'UBI-036'})
        r = self.guardar({'campo': 'ubicacion', 'texto': 'caja chica', 'valor': 'UBI-029'})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Equivalencia.objects.get(texto_normalizado='caja chica').valor, 'UBI-029')
        self.assertTrue(Bitacora.objects.filter(modulo='equivalencias', accion='UPDATE').exists())

    def test_solo_el_administrador(self):
        r = self.guardar({'campo': 'ubicacion', 'texto': 'X', 'valor': 'UBI-029'}, cliente=self.cliente(self.obs))
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.cliente(self.obs).get('/api/equivalencias/').status_code, 403)


class ConsultaTests(EquivalenciaBase):
    def setUp(self):
        super().setUp()
        self.guardar({'campo': 'ubicacion', 'texto': 'BODEGA CANCHAS', 'valor': 'UBI-029'},
                     {'campo': 'tipo_articulo', 'texto': 'SILLA APILABLE', 'valor': 'TIP-002'})
        self.eq = Equivalencia.objects.get(texto='BODEGA CANCHAS')

    def test_lista_con_filtros_y_etiquetas(self):
        r = self.c.get('/api/equivalencias/', {'campo': 'ubicacion'})
        self.assertEqual(r.status_code, 200)
        filas = r.data['results'] if isinstance(r.data, dict) else r.data
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]['valor_etiqueta'], 'UBI-029 · Bodega de canchas')
        self.assertEqual((filas[0]['campo_nombre'], filas[0]['usuario_nombre']), ('Ubicación', 'admin'))
        r = self.c.get('/api/equivalencias/', {'q': 'apilable'})
        filas = r.data['results'] if isinstance(r.data, dict) else r.data
        self.assertEqual([f['valor_etiqueta'] for f in filas], ['Mobiliario › Silla'])

    def test_corregir_o_desactivar_pide_motivo(self):
        url = '/api/equivalencias/%d/' % self.eq.num
        self.assertEqual(self.c.patch(url, {'valor': 'UBI-036'}, format='json').status_code, 400)
        r = self.c.patch(url, {'valor': 'UBI-036', 'motivo': 'Era la caja'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        b = Bitacora.objects.get(modulo='equivalencias', accion='UPDATE')
        self.assertEqual((json.loads(b.valor_anterior), b.motivo), ({'valor': 'UBI-029'}, 'Era la caja'))
        r = self.c.patch(url, {'activo': False, 'motivo': 'Ya no aplica'}, format='json')
        self.assertFalse(r.data['activo'])
        self.assertEqual(self.c.patch(url, {'texto': 'OTRO', 'motivo': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.c.patch(url, {'valor': 'NADA', 'motivo': 'x'}, format='json').status_code, 400)
        self.assertEqual(self.c.delete(url).status_code, 405)

    def test_alta_directa_y_sin_repetidos(self):
        r = self.c.post('/api/equivalencias/', {'campo': 'ubicacion', 'texto': 'CAJA*', 'valor': 'UBI-036'},
                        format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Equivalencia.objects.get(num=r.data['num']).texto_normalizado, 'caja*')
        r = self.c.post('/api/equivalencias/', {'campo': 'ubicacion', 'texto': 'bodega canchas',
                                                'valor': 'UBI-036'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_opciones_por_campo(self):
        r = self.c.get('/api/equivalencias/opciones/', {'campo': 'estado_operativo'})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('NOLOC', [o['valor'] for o in r.data])
        self.assertIn({'valor': 'OBS', 'etiqueta': 'Obsoleto'}, r.data)
        self.assertEqual(self.c.get('/api/equivalencias/opciones/', {'campo': 'color'}).status_code, 400)

    def test_la_bitacora_la_muestra_legible(self):
        r = self.c.get('/api/bitacora/', {'tabla': 'equivalencia'})
        filas = r.data['results'] if isinstance(r.data, dict) else r.data
        self.assertIn('"BODEGA CANCHAS" (Ubicación)', [f['registro_texto'] for f in filas])


class CargaInicialTests(EquivalenciaBase):
    def test_el_comando_carga_las_equivalencias_iniciales_sin_duplicar(self):
        salida = StringIO()
        call_command('cargar_catalogos_iniciales', stdout=salida)
        texto = salida.getvalue()
        self.assertIn('Equivalencias:', texto)
        primera = Equivalencia.objects.count()
        self.assertGreater(primera, 300)
        lab = Equivalencia.objects.get(campo='ubicacion', texto_normalizado='laboratorio 1')
        self.assertEqual(Ubicacion.objects.get(pk=lab.valor).nombre, 'Laboratorio de Informática 1')
        silla = Equivalencia.objects.get(campo='tipo_articulo', texto_normalizado='silla estudiantil')
        self.assertEqual(TipoArticulo.objects.get(pk=silla.valor).nombre, 'Silla')
        call_command('cargar_catalogos_iniciales', stdout=StringIO())
        self.assertEqual(Equivalencia.objects.count(), primera)


class SeriesYMarcaTests(EquivalenciaBase):
    """DEC-029: serie repetida (lote) y marca igual a la serie."""

    def test_un_lote_con_la_misma_serie_se_carga_completo_con_aviso(self):
        contenido = libro([fila(hoja='Enseres', identificador=None, num_serie='56112101')
                           for _ in range(3)])
        previa = self.subir(contenido).data
        self.assertEqual(previa['validas'], 3)
        self.assertEqual({f['avisos']['num_serie'] for f in previa['filas']},
                         {'Esta serie se repite en 3 filas del archivo.'})
        self.assertEqual(self.confirmar(contenido).status_code, 201)
        self.assertEqual(Articulo.objects.filter(num_serie='56112101').count(), 3)
        # Otra carga con la misma serie: se avisa que ya existe en el sistema.
        previa = self.validar([fila(hoja='Enseres', identificador=None, num_serie='56112101',
                                    descripcion='Otra silla')]).data
        self.assertEqual(previa['filas'][0]['avisos']['num_serie'],
                         'Esta serie ya la tiene otro artículo del sistema.')

    def test_marca_igual_a_la_serie_se_deja_vacia(self):
        mac = '74:AC:B9:93:A5:72/74:AC:B9:93:A4:A8/74:AC:B9:93:A5:AB/74:AC:B9:93:A5:59/74:AC:B9:93:A5:79'
        contenido = libro([fila(marca='3VWZZZ1SM003351', num_serie='3vwzzz1sm003351'),
                           fila(identificador='M-2', marca=mac, num_serie=mac),
                           fila(identificador='M-3', num_serie='X1', marca='HP')])
        previa = self.subir(contenido).data
        self.assertEqual(previa['validas'], 3, [f['errores'] for f in previa['filas']])
        self.assertEqual(previa['filas'][0]['avisos']['marca'],
                         'La marca era igual al número de serie: se dejó vacía.')
        self.assertNotIn('marca', previa['filas'][2]['avisos'])
        self.confirmar(contenido)
        a1, a2, a3 = Articulo.objects.order_by('num')
        self.assertEqual((a1.marca, a1.num_serie), (None, '3vwzzz1sm003351'))
        self.assertEqual((a2.marca, a2.num_serie), (None, mac))      # serie de hasta 150 caracteres
        self.assertEqual(a3.marca, 'HP')

    def test_serie_de_mas_de_150_caracteres_es_error(self):
        r = self.validar([fila(num_serie='X' * 151)])
        self.assertIn('num_serie', r.data['filas'][0]['errores'])
