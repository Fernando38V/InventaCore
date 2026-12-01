"""Bitácora con valores legibles (códigos e ids traducidos solo al mostrar)."""
from django.db import connection
from django.test.utils import CaptureQueriesContext

from api.test_api_articulos_movimientos import Base
from api.test_api_bitacora import BitacoraBase
from auditoria.models import Bitacora


class LegibleTests(Base):
    def fila(self, **filtros):
        r = self.c.get('/api/bitacora/', filtros)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data['results']

    def test_alta_de_articulo_traduce_codigos_e_ids(self):
        a = self.alta()
        f = self.fila(tabla_afectada='articulo', registro_id=str(a['num']))[0]
        leg = f['valor_nuevo_legible']
        self.assertEqual(leg['tipo_articulo'], 'Laptop (TIP-001)')
        self.assertEqual(leg['ubicacion'], 'Oficina de Informática (UBI-OFI)')
        self.assertEqual(leg['resguardante'], 'Admin Prueba (E001)')
        self.assertEqual(leg['origen'], 'Activo (ACT)')
        self.assertEqual(leg['estado_operativo'], 'Útil (UTIL)')
        self.assertEqual(leg['marca'], 'Dell')                      # lo demás queda igual
        self.assertEqual(leg['costo_adquisicion'], '12500.00')

    def test_lo_guardado_no_cambia(self):
        a = self.alta()
        f = self.fila(tabla_afectada='articulo', registro_id=str(a['num']))[0]
        self.assertEqual(f['valor_nuevo']['tipo_articulo'], 'TIP-001')
        self.assertEqual(f['valor_nuevo']['resguardante'], self.ana.num)
        guardado = Bitacora.objects.get(num=f['num'])
        self.assertIn('"TIP-001"', guardado.valor_nuevo)
        self.assertNotIn('Laptop (TIP-001)', guardado.valor_nuevo)

    def test_registro_texto_nombra_el_articulo_y_el_movimiento(self):
        a = self.alta()
        art = self.fila(tabla_afectada='articulo', registro_id=str(a['num']))[0]
        self.assertEqual(art['registro_texto'], 'Laptop (02-520-00003)')
        mov = self.fila(tabla_afectada='movimiento')[0]
        self.assertEqual(mov['registro_texto'], 'MOV-0001')
        self.assertEqual(mov['valor_nuevo_legible']['articulo'], 'Laptop (02-520-00003)')
        self.assertEqual(mov['valor_nuevo_legible']['tipo_movimiento'], 'Alta de artículo (ALTA)')

    def test_cambio_de_ubicacion_muestra_antes_y_despues_con_nombres(self):
        a = self.alta()
        r = self.mov(tipo='REUB', articulo=a['num'], ubicacion='UBI-LAB1', motivo='Remodelación')
        self.assertEqual(r.status_code, 201, r.data)
        f = self.fila(tabla_afectada='articulo', registro_id=str(a['num']), accion='UPDATE')[0]
        self.assertEqual(f['valor_anterior_legible']['ubicacion'], 'Oficina de Informática (UBI-OFI)')
        self.assertEqual(f['valor_nuevo_legible']['ubicacion'], 'Laboratorio de Informática 1 (UBI-LAB1)')

    def test_usuario_y_rol_en_la_tabla_de_usuarios(self):
        b = Bitacora.objects.create(
            usuario=self.admin, modulo='usuarios', accion='INSERT', tabla_afectada='usuario',
            registro_id=str(self.obs.pk), valor_nuevo='{"personal": %d, "rol": "CONSULTA"}' % self.obs.personal.pk)
        r = self.c.get('/api/bitacora/%d/' % b.num)
        self.assertEqual(r.data['registro_texto'], 'Obs Prueba (obs)')
        self.assertEqual(r.data['valor_nuevo_legible']['personal'], 'Obs Prueba (E002)')
        self.assertEqual(r.data['valor_nuevo_legible']['rol'], 'Consulta (CONSULTA)')


class CasosBordeTests(BitacoraBase):
    def get(self, **datos):
        b = self.registro(**datos)
        return self.c.get('/api/bitacora/%d/' % b.num).data

    def test_codigo_inexistente_se_deja_como_esta(self):
        d = self.get(valor_nuevo='{"ubicacion": "UBI-ZZZ", "resguardante": 999}')
        self.assertEqual(d['valor_nuevo_legible'], {'ubicacion': 'UBI-ZZZ', 'resguardante': '999'})
        self.assertIsNone(d['registro_texto'])

    def test_valor_nulo_se_conserva_nulo(self):
        d = self.get(accion='UPDATE', valor_anterior='{"ubicacion": null}',
                     valor_nuevo='{"ubicacion": "UBI-OFI"}')
        self.assertIsNone(d['valor_anterior_legible']['ubicacion'])
        self.assertEqual(d['valor_nuevo_legible']['ubicacion'], 'Oficina de Informática (UBI-OFI)')

    def test_nombre_de_columna_con_sufijo_id(self):
        d = self.get(valor_nuevo='{"ubicacion_id": "UBI-OFI"}')
        self.assertEqual(d['valor_nuevo_legible']['ubicacion_id'], 'Oficina de Informática (UBI-OFI)')

    def test_valores_que_no_son_objeto_json(self):
        d = self.get(valor_anterior=None, valor_nuevo='texto viejo')
        self.assertIsNone(d['valor_anterior_legible'])
        self.assertIsNone(d['valor_nuevo_legible'])
        self.assertEqual(d['valor_nuevo'], 'texto viejo')

    def test_tabla_desconocida_no_falla(self):
        d = self.get(tabla_afectada='no_existe', registro_id='lote-abc', valor_nuevo='{"x": 1}')
        self.assertEqual(d['valor_nuevo_legible'], {'x': 1})
        self.assertIsNone(d['registro_texto'])

    def test_la_foto_no_muestra_la_huella_sola(self):
        d = self.get(accion='UPDATE', valor_anterior='{"foto": null}', valor_nuevo='{"foto": "4bae43837702"}')
        self.assertEqual(d['valor_anterior_legible']['foto'], 'Sin foto')
        self.assertEqual(d['valor_nuevo_legible']['foto'], 'Con foto (huella 4bae43837702)')

    def test_las_consultas_no_crecen_con_las_filas(self):
        self.registro(valor_nuevo='{"ubicacion": "UBI-OFI", "resguardante": %d}' % self.admin.personal.pk)
        with CaptureQueriesContext(connection) as una:
            self.c.get('/api/bitacora/')
        for i in range(9):
            self.registro(valor_nuevo='{"ubicacion": "UBI-OFI", "resguardante": %d}' % self.obs.personal.pk,
                          registro_id=str(i + 2))
        with CaptureQueriesContext(connection) as diez:
            r = self.c.get('/api/bitacora/')
        self.assertEqual(len(r.data['results']), 10)
        self.assertLessEqual(len(diez), len(una) + 1)      # +1: la tabla de personal entra una sola vez


class BusquedaPorNombreTests(Base):
    def buscar(self, q):
        r = self.c.get('/api/bitacora/', {'q': q})
        self.assertEqual(r.status_code, 200, r.data)
        return r.data['results']

    def test_por_nombre_del_resguardante(self):
        a = self.alta(resguardante=self.beto.num)
        filas = self.buscar('Beto')
        self.assertTrue(filas)
        self.assertIn(str(a['num']), [f['registro_id'] for f in filas if f['tabla_afectada'] == 'articulo'])

    def test_por_nombre_de_ubicacion_y_tipo(self):
        a = self.alta()
        self.mov(tipo='REUB', articulo=a['num'], ubicacion='UBI-LAB1', motivo='Remodelación')
        self.assertTrue(any(f['tabla_afectada'] == 'movimiento' for f in self.buscar('Laboratorio')))
        self.assertTrue(self.buscar('laptop'))                       # tipo de artículo, sin acentos ni mayúsculas

    def test_un_id_no_confunde_con_otros_numeros(self):
        # Beto no aparece en ningún registro: buscarlo no debe traer el alta de Ana
        # aunque su número coincida con algún otro valor numérico.
        self.alta()
        self.assertEqual(self.buscar('Beto'), [])

    def test_la_busqueda_por_texto_sigue_igual(self):
        self.alta()
        self.assertTrue(self.buscar('UBI-OFI'))
        self.assertTrue(self.buscar('Latitude'))
        self.assertEqual(self.buscar('zzzz-no-existe'), [])

    def test_por_nombre_del_usuario_que_hizo_el_cambio(self):
        self.alta()
        self.assertTrue(self.buscar('Admin'))
