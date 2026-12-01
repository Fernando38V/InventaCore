# Variables del cliente para produccion (DEC-027).
# Copiar a C:\InventaCore\config\client.env.ps1 y llenar los valores.
# Ese archivo tiene secretos: no se sube a git ni se comparte.

$env:INVENTACORE_ENTORNO = 'produccion'

# Clave nueva y DISTINTA a la de la API (generarla igual que la otra).
$env:DJANGO_SECRET_KEY = 'PEGAR-AQUI-LA-CLAVE-DEL-CLIENTE'

# Como se entra al sistema desde la red: IP fija del servidor y, si tiene, su nombre.
# Separados por comas, sin espacios ni http://. Ejemplo: '192.168.1.50,localhost,127.0.0.1'
$env:DJANGO_ALLOWED_HOSTS = 'IP-DEL-SERVIDOR,localhost,127.0.0.1'

# Donde escucha la API (no cambiar si esta en el mismo equipo).
$env:INVENTACORE_API_URL = 'http://127.0.0.1:8000/api/'
