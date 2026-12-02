$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'

Write-Host 'MusicRipper 0.61 - ONNX Runtime / Stem-Runtime-Pruefung' -ForegroundColor Cyan
Write-Host "Projekt: $ProjectRoot"

if (-not (Test-Path $Python)) {
    throw "Projekt-venv fehlt: $Python. Bitte zuerst im Projekt uv sync ausfuehren."
}
$Uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $Uv) {
    throw 'uv wurde nicht gefunden. uv muss installiert und im PATH verfuegbar sein.'
}

Set-Location $ProjectRoot
Write-Host 'Installiere/repariere die in pyproject.toml festgelegte DirectML-Runtime ...' -ForegroundColor Yellow
& uv sync --reinstall-package onnxruntime-directml
if ($LASTEXITCODE -ne 0) { throw "uv sync fehlgeschlagen (Exit $LASTEXITCODE)." }

Write-Host 'Pruefe Runtime-API und Provider ...' -ForegroundColor Yellow
& $Python -c "import onnxruntime as ort; required=('SessionOptions','InferenceSession','get_available_providers'); missing=[n for n in required if not hasattr(ort,n)]; print('Python:',__import__('sys').executable); print('Modul:',getattr(ort,'__file__','unbekannt')); print('Version:',getattr(ort,'__version__','unbekannt')); print('Fehlende API:',missing); print('Provider:',getattr(ort,'get_available_providers',lambda: 'API fehlt')()); assert not missing, 'ONNX Runtime API unvollstaendig'; ort.SessionOptions(); print('SessionOptions: OK')"
if ($LASTEXITCODE -ne 0) { throw "ONNX Runtime-Pruefung fehlgeschlagen (Exit $LASTEXITCODE)." }
Write-Host 'Runtime-Pruefung erfolgreich. Keine Modellgewichte oder Audiodateien wurden veraendert.' -ForegroundColor Green
