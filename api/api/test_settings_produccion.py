"""El modo producción de settings.py (DEC-027): se carga en un proceso aparte
con variables de entorno, sin tocar la configuración de las demás pruebas."""
import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

API = Path(__file__).resolve().parent.parent

CODIGO = """
import json, django
from django.conf import settings
django.setup()
print(json.dumps({
    'debug': settings.DEBUG, 'hosts': settings.ALLOWED_HOSTS,
    'usuario': settings.DATABASES['default']['USER'],
    'contadora': settings.CONTADORA_NOMBRE,
    'renderers': settings.REST_FRAMEWORK.get('DEFAULT_RENDERER_CLASSES'),
    'resguardos': str(settings.RESGUARDOS_DIR),
}))
"""

COMPLETAS = {
    'INVENTACORE_ENTORNO': 'produccion', 'DJANGO_SECRET_KEY': 'x' * 50,
    'DB_NAME': 'inventacore_db', 'DB_USER': 'inventacore', 'DB_PASSWORD': 'secreta',
    'CONTADORA_NOMBRE': 'Nombre de Prueba', 'INVENTACORE_RESGUARDOS_DIR': '/datos/resguardos',
}


def cargar(**variables):
    entorno = {k: v for k, v in os.environ.items()
               if not k.startswith(('DJANGO_', 'DB_', 'INVENTACORE_', 'CONTADORA_'))}
    entorno.update(variables, DJANGO_SETTINGS_MODULE='api.settings')
    return subprocess.run([sys.executable, '-c', CODIGO], cwd=API, env=entorno,
                          capture_output=True, text=True, timeout=60)


class ProduccionTests(SimpleTestCase):
    def test_con_todas_las_variables(self):
        r = cargar(**COMPLETAS)
        self.assertEqual(r.returncode, 0, r.stderr)
        import json
        d = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertFalse(d['debug'])
        self.assertEqual(d['hosts'], ['127.0.0.1', 'localhost'])
        self.assertEqual(d['usuario'], 'inventacore')
        self.assertEqual(d['contadora'], 'Nombre de Prueba')
        self.assertEqual(d['renderers'], ['rest_framework.renderers.JSONRenderer'])
        self.assertEqual(Path(d['resguardos']), Path('/datos/resguardos'))

    def test_falta_una_variable(self):
        for falta in ('DJANGO_SECRET_KEY', 'DB_PASSWORD', 'CONTADORA_NOMBRE'):
            variables = dict(COMPLETAS)
            del variables[falta]
            r = cargar(**variables)
            self.assertNotEqual(r.returncode, 0, falta)
            self.assertIn(falta, r.stderr)

    def test_no_acepta_root_ni_debug(self):
        self.assertIn('root', cargar(**dict(COMPLETAS, DB_USER='root')).stderr)
        self.assertIn('DJANGO_DEBUG', cargar(**dict(COMPLETAS, DJANGO_DEBUG='True')).stderr)

    def test_sin_variables_sigue_en_desarrollo(self):
        r = cargar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('"debug": true', r.stdout)
        self.assertIn('"renderers": null', r.stdout)
