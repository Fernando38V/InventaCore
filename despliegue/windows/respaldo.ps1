# Respaldo de InventaCore (DEC-027): base de datos (incluye las fotos) y PDF de resguardo.
# Lo ejecuta el Programador de tareas todos los dias; tambien se puede correr a mano.
# Deja un .zip por dia en el destino y conserva los ultimos $Conservar.
param(
    [string]$Raiz = 'C:\InventaCore',
    [string]$Destino = 'D:\Respaldos\InventaCore',
    [int]$Conservar = 30
)
$ErrorActionPreference = 'Stop'

$logs = Join-Path $Raiz 'logs'
New-Item -ItemType Directory -Force -Path $logs, $Destino | Out-Null
$registro = Join-Path $logs 'respaldo.log'

try {
    $fecha = Get-Date -Format 'yyyy-MM-dd_HHmm'
    $carpeta = Join-Path $Destino "inventacore_$fecha"
    New-Item -ItemType Directory -Force -Path $carpeta | Out-Null

    $dump = Get-ChildItem 'C:\Program Files\MariaDB*\bin\mariadb-dump.exe' -ErrorAction SilentlyContinue |
            Select-Object -First 1
    if (-not $dump) { throw 'No se encontro mariadb-dump.exe en C:\Program Files\MariaDB*\bin' }

    $sql = Join-Path $carpeta 'inventacore_db.sql'
    & $dump.FullName "--defaults-extra-file=$(Join-Path $Raiz 'config\respaldo.cnf')" `
        --single-transaction --routines --hex-blob --default-character-set=utf8mb4 `
        "--result-file=$sql" inventacore_db
    if ($LASTEXITCODE -ne 0) { throw "mariadb-dump termino con error $LASTEXITCODE" }

    $pdfs = Join-Path $Raiz 'datos\resguardos_pdf'
    if (Test-Path $pdfs) { Copy-Item $pdfs (Join-Path $carpeta 'resguardos_pdf') -Recurse -Force }

    Compress-Archive -Path (Join-Path $carpeta '*') -DestinationPath "$carpeta.zip" -Force
    Remove-Item $carpeta -Recurse -Force

    Get-ChildItem $Destino -Filter 'inventacore_*.zip' | Sort-Object Name -Descending |
        Select-Object -Skip $Conservar | Remove-Item -Force

    "$(Get-Date -Format s)  OK     $carpeta.zip" | Out-File -Append -Encoding utf8 $registro
}
catch {
    "$(Get-Date -Format s)  ERROR  $($_.Exception.Message)" | Out-File -Append -Encoding utf8 $registro
    exit 1
}
