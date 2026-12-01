# Arranca el cliente web de InventaCore con waitress (DEC-027).
# Lo ejecuta el servicio "InventaCore-Cliente" de NSSM; tambien se puede correr a mano para probar.
# Es la unica parte que se abre a la red (puerto 8001).
param([string]$Raiz = 'C:\InventaCore')
$ErrorActionPreference = 'Stop'

. (Join-Path $Raiz 'config\client.env.ps1')
Set-Location (Join-Path $Raiz 'app\client')
& (Join-Path $Raiz 'venv\Scripts\python.exe') -m waitress --listen=0.0.0.0:8001 --threads=8 client.wsgi:application
exit $LASTEXITCODE
