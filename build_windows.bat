@echo off
setlocal
cd /d "%~dp0"
echo ==============================================
echo MusicRipper - Windows Build 0.61
echo ==============================================
where uv >nul 2>nul
if errorlevel 1 (
  echo FEHLER: uv wurde nicht gefunden. Installiere uv zuerst.
  pause
  exit /b 1
)

echo [1/7] Quellcode auf versehentlich enthaltene Modellgewichte pruefen ...
uv run --no-sync python tools\model_asset_guard.py . --source
if errorlevel 1 goto :error

echo [2/7] Projektabhaengigkeiten synchronisieren ...
uv sync --group dev
if errorlevel 1 goto :error

echo [3/7] Alte bzw. doppelte ONNX-Runtime-Pakete entfernen ...
uv pip uninstall --python ".venv\Scripts\python.exe" onnxruntime onnxruntime-directml
if errorlevel 1 goto :error

echo [4/7] Genau die vorgesehene DirectML-Runtime neu installieren ...
uv sync --group dev --reinstall-package onnxruntime-directml
if errorlevel 1 goto :error

echo [5/7] Native ONNX-API pruefen (SessionOptions / InferenceSession) ...
uv run python -m core.onnx_runtime
if errorlevel 1 goto :error

echo [6/7] Windows-Anwendung bauen ...
uv run python -m PyInstaller --noconfirm --clean MusicRipper.spec
if errorlevel 1 goto :error

echo [7/7] Fertige PyInstaller-Ausgabe auf Modellgewichte pruefen ...
uv run python tools\model_asset_guard.py dist\MusicRipper
if errorlevel 1 goto :error

echo.
echo Build fertig. Anwendung liegt in dist\MusicRipper\MusicRipper.exe
echo Modellgewichte wurden im Quellcode und in dist\MusicRipper nicht gefunden.
echo Den gesamten Ordner dist\MusicRipper als portable ZIP verteilen.
if not defined CI pause
exit /b 0
:error
echo.
echo BUILD ABGEBROCHEN. Oberhalb steht die genaue ONNX-, Modellgewichte- oder Build-Fehlermeldung.
echo Die EXE wird bei einer fehlerhaften ONNX-Runtime bewusst nicht erstellt.
if not defined CI pause
exit /b 1
