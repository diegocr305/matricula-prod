<#
  Ejecuta el exportador EDE y valida el resultado con el contenedor oficial edemineduc/etl.

  Pasos:
    1. Copia DockerEdeCode oficial a salida_ede/run_<rbd>_<anio><etiqueta>/DockerEdeCode (sin .git ni csv).
    2. Exporta los CSV (solo lectura sobre la BD) a <run>/DockerEdeCode/csv.
    3. Corre `parseCSVtoEDE.py insert` (que ejecuta el check) en el contenedor.
    4. Descomprime *_Data.zip y deja el *_LOG.txt en la carpeta del run.

  Los CSV/ZIP/LOG contienen datos personales: viven en salida_ede/ (ignorado por git). Nunca copiarlos al repo.
  La URL de la BD no se imprime: se entrega solo con -EnvFile.
#>
param(
    [Parameter(Mandatory = $true)][string]$Rbd,
    [Parameter(Mandatory = $true)][int]$Anio,
    [string]$EnvFile,
    [string]$DatosEstablecimiento,
    [switch]$RellenoValidador,
    [switch]$DiagnosticoSoloCompletos,
    [switch]$IncluirPrematricula,
    [switch]$IncluirSalud,
    # No descarga ni incrusta documentos de respaldo (corrida rapida)
    [switch]$SinDocumentos,
    # Punto abierto: probar el check sin OrganizationCalendar.csv
    [switch]$SinCalendario,
    # Sufijo de carpeta para corridas alternativas (ej. "_diag", "_sincal")
    [string]$Etiqueta = "",
    [string]$LibroDigital = "C:/github/matricula/csv pruebas/libro-digital"
)

$ErrorActionPreference = "Stop"
$backend = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$origen = Join-Path $LibroDigital "DockerEdeCode"
$run = Join-Path $LibroDigital "salida_ede/run_${Rbd}_${Anio}${Etiqueta}"
$trabajo = Join-Path $run "DockerEdeCode"
$csv = Join-Path $trabajo "csv"

# 1. Copia limpia del contenedor oficial (la carpeta oficial no se ensucia)
if (Test-Path $run) {
    Remove-Item -Recurse -Force $run -ErrorAction SilentlyContinue
    if (Test-Path $run) { cmd /c rd /s /q ($run -replace "/", "\") }   # reintento (archivos creados por el contenedor)
}
New-Item -ItemType Directory -Force -Path $run | Out-Null
robocopy $origen $trabajo /E /XD .git csv /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy fallo con codigo $LASTEXITCODE" }
New-Item -ItemType Directory -Force -Path $csv | Out-Null

# 2. Exportacion
$args_cli = @("-m", "ede_export", "--rbd", $Rbd, "--anio", $Anio, "--salida", $csv)
if ($EnvFile) { $args_cli += @("--env-file", $EnvFile) }
if ($DatosEstablecimiento) { $args_cli += @("--datos-establecimiento", $DatosEstablecimiento) }
if ($RellenoValidador) { $args_cli += "--relleno-validador" }
if ($DiagnosticoSoloCompletos) { $args_cli += "--diagnostico-solo-completos" }
if ($IncluirPrematricula) { $args_cli += "--incluir-prematricula" }
if ($IncluirSalud) { $args_cli += "--incluir-salud" }
if ($SinDocumentos) { $args_cli += "--sin-documentos" }
Push-Location $backend
try {
    python @args_cli
    if ($LASTEXITCODE -ne 0) { throw "El exportador termino con codigo $LASTEXITCODE" }
}
finally { Pop-Location }
if ($SinCalendario) { Remove-Item -Force (Join-Path $csv "OrganizationCalendar.csv") -ErrorAction SilentlyContinue }

# 3. Contenedor oficial (sin -it; ruta entre comillas por el espacio de "csv pruebas")
$ErrorActionPreference = "Continue"   # docker escribe avisos en stderr; se controla por codigo de salida
docker rm -f etl *> $null
docker run --rm --name etl -e PYTHONDONTWRITEBYTECODE=1 -v "${trabajo}:/usr/src/ede" -w /usr/src/ede edemineduc/etl python3 parseCSVtoEDE.py insert --time 900
if ($LASTEXITCODE -ne 0) { throw "El contenedor termino con codigo $LASTEXITCODE" }

# 4. Extraer el LOG del ultimo *_Data.zip
$zip = Get-ChildItem -Path $trabajo -Filter "*_Data.zip" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $zip) { throw "No se genero *_Data.zip en $trabajo" }
Expand-Archive -Path $zip.FullName -DestinationPath (Join-Path $run "data") -Force
Get-ChildItem -Path (Join-Path $run "data") -Filter "*_LOG.txt" | Copy-Item -Destination $run -Force

# 5. Resumen del check (solo conteos, sin datos personales)
$log = Get-ChildItem -Path $run -Filter "*_LOG.txt" | Select-Object -First 1
$fecha = Get-Date -Format "yyyyMMdd_HHmmss"
Push-Location $backend
try { python -m ede_export.resumen_check $log.FullName --salida (Join-Path $run "resumen_check_$fecha.json") | Select-Object -Last 1 }
finally { Pop-Location }
Write-Host "Run listo: $run"
