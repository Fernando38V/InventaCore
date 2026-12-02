"""Paso "Equivalencias" de la carga masiva y pantalla para corregirlas (DEC-028).
La API se simula."""
from unittest.mock import patch

from client.api import ApiError
from equipos.tests_carga import BaseCarga, fila, previa

PENDIENTES = [
    {'campo': 'tipo_articulo', 'campo_nombre': 'Tipo de artículo', 'texto': 'SILLA TIPO TRINEO',
     'filas': 16, 'hojas': ['Enseres'], 'elegida': None, 'puede_crear': True,
     'sugerencias': [{'valor': 'TIP-001', 'etiqueta': 'Mobiliario › Silla', 'puntaje': 0.8}]},
    {'campo': 'ubicacion', 'campo_nombre': 'Ubicación', 'texto': 'BODEGA CANCHAS', 'filas': 6,
     'hojas': ['Activos', 'Enseres'], 'elegida': 'UBI-029', 'puede_crear': True,
     'sugerencias': [{'valor': 'UBI-029', 'etiqueta': 'UBI-029 · Bodega de canchas', 'puntaje': 0.9}]},
    {'campo': 'resguardante', 'campo_nombre': 'Resguardante', 'texto': 'MEZA DOMIGUEZ THANIA',
     'filas': 20, 'hojas': ['Enseres'], 'elegida': None, 'puede_crear': False,
     'sugerencias': [{'valor': '7', 'etiqueta': 'E007 · Thania Meza Domínguez', 'puntaje': 0.63}]},
]
OPCIONES = {
    'tipo_articulo': [{'valor': 'TIP-001', 'etiqueta': 'Mobiliario › Silla'},
                      {'valor': 'TIP-002', 'etiqueta': 'Mobiliario › Mesa'}],
    'ubicacion': [{'valor': 'UBI-029', 'etiqueta': 'UBI-029 · Bodega de canchas'},
                  {'valor': 'UBI-036', 'etiqueta': 'UBI-036 · Caja'}],
    'resguardante': [{'valor': '7', 'etiqueta': 'E007 · Thania Meza Domínguez'}],
    'categorias': [{'valor': 'CAT-002', 'etiqueta': 'Mobiliario'}],
}
ERROR_EQUIVALENCIA = 'No se reconoce la ubicación "BODEGA CANCHAS". Indique su equivalencia o elija un valor de la lista.'


def con_pendientes(**cambios):
    cambios.setdefault('pendientes', PENDIENTES)
    return previa(validas=0, con_error=2, opciones_equivalencias=OPCIONES,
                  filas=[fila(estado='error', errores={'ubicacion': ERROR_EQUIVALENCIA}),
                         fila(numero=3, estado='error', errores={'ubicacion': ERROR_EQUIVALENCIA,
                                                                 'resguardante': 'x'})],
                  **cambios)


class BaseEquivalencias(BaseCarga):
    def setUp(self):
        super().setUp()
        for destino in ('equipos.views_carga.llamar', 'catalogos.views_equivalencias.llamar'):
            parche = patch(destino, self.api)
            parche.start()
            self.addCleanup(parche.stop)
        self.entrar()

    def formulario(self, **elegidos):
        datos = {'total': str(len(PENDIENTES))}
        for i, p in enumerate(PENDIENTES):
            datos['campo_%d' % i] = p['campo']
            datos['texto_%d' % i] = p['texto']
            datos['valor_%d' % i] = ''
        datos.update(elegidos)
        return datos


class PasoEquivalenciasTests(BaseEquivalencias):
    def test_con_textos_sin_reconocer_primero_pregunta(self):
        self.enviar.return_value = con_pendientes()
        r = self.subir()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['paso'], 'equivalencias')
        self.assertEqual(r.context['total_pendientes'], 3)
        self.assertEqual(r.context['filas_pendientes'], 2)
        self.assertEqual([g['nombre'] for g in r.context['grupos']],
                         ['Tipo de artículo', 'Ubicación', 'Resguardante'])
        html = r.content.decode()
        self.assertIn('BODEGA CANCHAS', html)
        self.assertIn('<option value="UBI-029" selected>UBI-029 · Bodega de canchas</option>', html)
        self.assertIn('Crear ubicación nuevo', html.replace('ubicación nuevo…', 'ubicación nuevo'))
        self.assertIn('name="categoria_0"', html)      # tipo nuevo pide categoría
        self.assertNotIn('name="nombre_2"', html)      # el personal no se crea aquí
        self.assertIn('Decidir después', html)
        # Sin sugerencias: se explica que no existe y qué hacer.
        self.assertNotIn('No existe en el sistema', html)
        # La sugerencia no se repite en "Todos".
        self.assertEqual(html.count('value="UBI-029"'), 1)
        self.assertEqual(len(self.copias()), 1)        # el archivo se guardó para volver a revisarlo

    def test_texto_sin_parecido_explica_que_no_existe(self):
        sin = [dict(PENDIENTES[1], texto='FREIRE', sugerencias=[], elegida=None),
               dict(PENDIENTES[2], texto='NADIE', sugerencias=[], elegida=None)]
        self.enviar.return_value = con_pendientes(pendientes=sin)
        html = self.subir().content.decode()
        self.assertIn('No existe en el sistema: elige una ubicación de la lista o créala.', html)
        self.assertIn('o dalo de alta en Personal', html)

    def test_sin_pendientes_va_directo_a_la_vista_previa(self):
        self.enviar.return_value = previa(pendientes=[], opciones_equivalencias={})
        r = self.subir()
        self.assertEqual(r.context['paso'], 'previa')

    def test_guardar_manda_lo_elegido_y_vuelve_a_revisar(self):
        self.enviar.return_value = con_pendientes()
        self.subir()
        self.api.respuestas[('POST', 'carga-masiva/equivalencias/')] = {'guardadas': [
            {'campo': 'tipo_articulo', 'texto': 'SILLA TIPO TRINEO', 'valor': 'TIP-009', 'creado': True},
            {'campo': 'ubicacion', 'texto': 'BODEGA CANCHAS', 'valor': 'UBI-029', 'creado': False}]}
        self.enviar.return_value = previa(pendientes=[PENDIENTES[2]], opciones_equivalencias=OPCIONES)
        r = self.client.post('/articulos/carga-masiva/equivalencias/', self.formulario(
            valor_0='__nuevo__', nombre_0='Silla trineo', categoria_0='CAT-002', valor_1='UBI-029'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.api.escrituras(), [('POST', 'carga-masiva/equivalencias/', {'equivalencias': [
            {'campo': 'tipo_articulo', 'texto': 'SILLA TIPO TRINEO',
             'nuevo': {'nombre': 'Silla trineo', 'categoria': 'CAT-002'}},
            {'campo': 'ubicacion', 'texto': 'BODEGA CANCHAS', 'valor': 'UBI-029'}]})])
        # Se revisa otra vez el mismo archivo y se muestra la vista previa (lo omitido queda con error).
        self.assertEqual(self.enviar.call_args[0][1], 'carga-masiva/validar/')
        self.assertEqual(r.context['paso'], 'previa')
        self.assertEqual(r.context['total_pendientes'], 1)
        html = r.content.decode()
        self.assertIn('Se guardaron 2 equivalencias', html)
        self.assertIn('Se creó 1 registro nuevo', html)
        self.assertIn('Quedan 1 texto sin equivalencia', html)

    def test_crear_nuevo_sin_nombre_o_sin_categoria_no_llama_a_la_api(self):
        self.enviar.return_value = con_pendientes()
        self.subir()
        r = self.client.post('/articulos/carga-masiva/equivalencias/', self.formulario(
            valor_0='__nuevo__', nombre_0='Silla trineo', categoria_0='', valor_1='UBI-036'))
        self.assertEqual(self.api.escrituras(), [])
        self.assertEqual(r.context['paso'], 'equivalencias')
        html = r.content.decode()
        self.assertIn('elige la categoría', html)
        # Se conserva lo que había elegido.
        self.assertIn('<option value="UBI-036" selected>', html)
        self.assertIn('value="Silla trineo"', html)

    def test_error_de_la_api_se_muestra_y_no_se_pierde_lo_elegido(self):
        self.enviar.return_value = con_pendientes()
        self.subir()
        self.api.respuestas[('POST', 'carga-masiva/equivalencias/')] = ApiError(
            400, {'valor': 'El valor elegido para "BODEGA CANCHAS" no existe o está desactivado.'})
        r = self.client.post('/articulos/carga-masiva/equivalencias/', self.formulario(valor_1='UBI-036'))
        self.assertEqual(r.context['paso'], 'equivalencias')
        self.assertIn('no existe o está desactivado', r.content.decode())
        self.assertIn('<option value="UBI-036" selected>', r.content.decode())

    def test_omitir_muestra_la_vista_previa_con_aviso(self):
        self.enviar.return_value = con_pendientes()
        self.subir()
        r = self.client.get('/articulos/carga-masiva/revisar/?ver=previa')
        self.assertEqual(r.context['paso'], 'previa')
        self.assertIn('Indicar equivalencias', r.content.decode())
        r = self.client.get('/articulos/carga-masiva/revisar/')
        self.assertEqual(r.context['paso'], 'equivalencias')

    def test_nada_elegido_no_llama_a_la_api(self):
        self.enviar.return_value = con_pendientes()
        self.subir()
        r = self.client.post('/articulos/carga-masiva/equivalencias/', self.formulario())
        self.assertEqual(self.api.escrituras(), [])
        self.assertEqual(r.context['paso'], 'previa')

    def test_sin_archivo_guardado_pide_subirlo_otra_vez(self):
        r = self.client.post('/articulos/carga-masiva/equivalencias/', self.formulario(valor_1='UBI-029'))
        self.assertRedirects(r, '/articulos/carga-masiva/', fetch_redirect_response=False)
        r = self.client.get('/articulos/carga-masiva/revisar/')
        self.assertRedirects(r, '/articulos/carga-masiva/', fetch_redirect_response=False)

    def test_consulta_no_entra(self):
        self.entrar('CONSULTA')
        for metodo, url in (('post', '/articulos/carga-masiva/equivalencias/'),
                            ('get', '/articulos/carga-masiva/revisar/'),
                            ('get', '/catalogos/equivalencias/'),
                            ('get', '/catalogos/equivalencias/3/')):
            r = getattr(self.client, metodo)(url)
            self.assertEqual(r.status_code, 302, url)
        self.assertEqual(self.api.llamadas, [])


EQ = {'num': 3, 'campo': 'ubicacion', 'campo_nombre': 'Ubicación', 'texto': 'BODEGA CANCHAS',
      'valor': 'UBI-029', 'valor_etiqueta': 'UBI-029 · Bodega de canchas', 'activo': True,
      'fecha_registro': '2026-12-01T10:00:00-08:00', 'usuario_nombre': 'admin'}


class PantallaEquivalenciasTests(BaseEquivalencias):
    def test_listado_con_filtros(self):
        self.api.respuestas[('GET', 'equivalencias/')] = {'count': 1, 'results': [EQ]}
        r = self.client.get('/catalogos/equivalencias/?campo=ubicacion&q=bodega&activo=zzz')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.api.llamadas[0][1], 'equivalencias/?campo=ubicacion&q=bodega&page=1')
        html = r.content.decode()
        self.assertIn('BODEGA CANCHAS', html)
        self.assertIn('UBI-029 · Bodega de canchas', html)
        self.assertIn('/catalogos/equivalencias/3/', html)

    def test_la_pestana_aparece_en_catalogos_para_el_administrador(self):
        r = self.client.get('/catalogos/categorias/')
        self.assertIn('/catalogos/equivalencias/', r.content.decode())

    def test_corregir_pide_motivo_y_manda_solo_lo_que_cambio(self):
        self.api.respuestas[('GET', 'equivalencias/3/')] = EQ
        self.api.respuestas[('GET', 'equivalencias/opciones/')] = [
            {'valor': 'UBI-029', 'etiqueta': 'UBI-029 · Bodega de canchas'},
            {'valor': 'UBI-036', 'etiqueta': 'UBI-036 · Caja'}]
        r = self.client.post('/catalogos/equivalencias/3/', {'valor': 'UBI-036', 'activo': 'on'})
        self.assertEqual(r.status_code, 200)
        self.assertIn('Indica el motivo', r.content.decode())
        self.assertEqual(self.api.escrituras(), [])
        r = self.client.post('/catalogos/equivalencias/3/', {'valor': 'UBI-036', 'activo': 'on',
                                                              'motivo': 'Era la caja'})
        self.assertRedirects(r, '/catalogos/equivalencias/', fetch_redirect_response=False)
        self.assertEqual(self.api.escrituras(), [
            ('PATCH', 'equivalencias/3/', {'valor': 'UBI-036', 'motivo': 'Era la caja'})])

    def test_desactivar(self):
        self.api.respuestas[('GET', 'equivalencias/3/')] = EQ
        self.api.respuestas[('GET', 'equivalencias/opciones/')] = [
            {'valor': 'UBI-029', 'etiqueta': 'UBI-029 · Bodega de canchas'}]
        self.client.post('/catalogos/equivalencias/3/', {'valor': 'UBI-029', 'motivo': 'No aplica'})
        self.assertEqual(self.api.escrituras(), [
            ('PATCH', 'equivalencias/3/', {'activo': False, 'motivo': 'No aplica'})])

    def test_valor_desactivado_se_ofrece_para_no_cambiarlo_sin_querer(self):
        self.api.respuestas[('GET', 'equivalencias/3/')] = EQ
        self.api.respuestas[('GET', 'equivalencias/opciones/')] = [
            {'valor': 'UBI-036', 'etiqueta': 'UBI-036 · Caja'}]
        r = self.client.get('/catalogos/equivalencias/3/')
        self.assertIn('<option value="UBI-029" selected>UBI-029 · Bodega de canchas (desactivado)</option>',
                      r.content.decode())
