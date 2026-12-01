# Arranca la API de InventaCore con waitress (DEC-027).
# Lo ejecuta el servicio "InventaCore-API" de NSSM; tambien se puede correr a mano para probar.
# La API solo escucha en 127.0.0.1: unicamente el cliente, en el mismo equipo, le habla.
param([string]$Raiz = 'C:\InventaCore')
$ErrorActionPreference = 'Stop'

. (Join-Path $Raiz 'config\api.env.ps1')
Set-Location (Join-Path $Raiz 'app\api')
& (Join-Path $Raiz 'venv\Scripts\python.exe') -m waitress --listen=127.0.0.1:8000 --threads=8 api.wsgi:application
exit $LASTEXITCODE
