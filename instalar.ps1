param([string]$PythonExe, [string]$PaquetesLocal)
$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'

function Test-Python([string]$Executable) {
    try {
        & $Executable -c 'import sys, sqlite3, venv; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>$null
        return $LASTEXITCODE -eq 0
    } catch { return $false }
}

if (-not (Test-Path -LiteralPath $venvPython)) {
    $candidates = @()
    if ($PythonExe) {
        $candidates = @($PythonExe)
    } else {
        $launcher = Get-Command py -ErrorAction SilentlyContinue
        if ($launcher) {
            try {
                $resolvedPython = & $launcher.Source -3 -c 'import sys; print(sys.executable)' 2>$null
                if ($LASTEXITCODE -eq 0) { $candidates += $resolvedPython }
            } catch {}
        }
        foreach ($name in @('python', 'python3')) {
            $command = Get-Command $name -ErrorAction SilentlyContinue
            if ($command) { $candidates += $command.Source }
        }
        $candidates += 'C:\laragon\bin\python\python-3.13\python.exe'
    }
    $selectedPython = $null
    foreach ($candidate in $candidates) {
        if (Test-Python $candidate) { $selectedPython = $candidate; break }
    }
    if (-not $selectedPython) {
        throw 'No hay Python >= 3.10 utilizable con SQLite y venv. Indica -PythonExe con su ruta completa. No se ha instalado nada globalmente.'
    }
    & $selectedPython -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear .venv.' }
}
if (-not (Test-Python $venvPython)) { throw '.venv no contiene un Python compatible con SQLite.' }
$pipArgs = @('-m','pip','install','--no-index','--disable-pip-version-check','-r',(Join-Path $projectRoot 'requirements.txt'))
if ($PaquetesLocal) {
    $packagePath = (Resolve-Path -LiteralPath $PaquetesLocal -ErrorAction Stop).Path
    $pipArgs += @('--find-links', $packagePath)
}
& $venvPython @pipArgs
if ($LASTEXITCODE -ne 0) { throw 'Faltan dependencias fijadas. Facilita paquetes aprobados con -PaquetesLocal. No se descarga de la red.' }
& $venvPython -c 'import sys, sqlite3; print(sys.version); print(sys.executable); print(sqlite3.sqlite_version)'
if ($LASTEXITCODE -ne 0) { throw 'Fallo al comprobar el entorno.' }
Write-Host 'Listo. Ejecuta: .\.venv\Scripts\python.exe .\run_demo.py'
