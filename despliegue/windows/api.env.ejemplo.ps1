# Variables de la API para produccion (DEC-027).
# Copiar a C:\InventaCore\config\api.env.ps1 y llenar los valores.
# Ese archivo tiene secretos: no se sube a git ni se comparte.

$env:INVENTACORE_ENTORNO = 'produccion'

# Clave nueva y unica. Generarla con:
#   C:\InventaCore\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
$env:DJANGO_SECRET_KEY = 'PEGAR-AQUI-LA-CLAVE-DE-LA-API'

# Base de datos (usuario propio, nunca root).
$env:DB_NAME     = 'inventacore_db'
$env:DB_USER     = 'inventacore'
$env:DB_PASSWORD = 'PEGAR-AQUI-LA-CONTRASENA-DE-LA-BASE'
$env:DB_HOST     = '127.0.0.1'
$env:DB_PORT     = '3306'

# Nombre completo de quien firma los resguardos como responsable de seguimiento.
$env:CONTADORA_NOMBRE = 'Nombre completo de la Contadora'

# Carpeta de los PDF de resguardo (fuera del codigo; entra en el respaldo).
$env:INVENTACORE_RESGUARDOS_DIR = 'C:\InventaCore\datos\resguardos_pdf'
